"""Function Calling 闭环回归测试。

覆盖 ``AIManager.ask`` 的工具循环：tool_call_id 回填、工具结果写回上下文、
续跑、轮数上限、取消，以及 ``ChatMemoryManager`` 对工具调用组的成对裁剪。

设计原则：全部打桩，不发网络请求、不启动真实 QThread。
"""

import json
from typing import Any

import pytest

from mathlab.core import ai_manager as ai_mod
from mathlab.core.ai_engine_worker import AIState
from mathlab.core.memory_manager import ChatMemoryManager, make_tool_call_record


class _FakeSignal:
    """最小信号替身：同步调用所有已连接的槽。"""

    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def disconnect(self):
        self._slots.clear()

    def emit(self, *args):
        for slot in list(self._slots):
            slot(*args)


class _ScriptedWorker:
    """按脚本同步回放模型响应的工作线程替身。"""

    created: list["_ScriptedWorker"] = []
    script: list[dict[str, Any]] = []

    def __init__(self, client, model, messages, tools=None):
        self.messages = messages
        self.tools = tools
        self._is_cancelled = False
        self.state_changed = _FakeSignal()
        self.chunk_received = _FakeSignal()
        self.tool_call_received = _FakeSignal()
        self.usage_reported = _FakeSignal()
        self.finished_text = _FakeSignal()
        self.error_occurred = _FakeSignal()
        type(self).created.append(self)

    def isRunning(self):
        return False

    def cancel(self):
        self._is_cancelled = True

    def start(self):
        step = type(self).script.pop(0)
        if step.get("error"):
            self.state_changed.emit(AIState.ERROR)
            self.error_occurred.emit(step["error"])
            return
        self.state_changed.emit(AIState.THINKING)
        if step.get("text"):
            self.state_changed.emit(AIState.GENERATING)
            self.chunk_received.emit(step["text"])
        for name, args, call_id in step.get("tool_calls", []):
            self.state_changed.emit(AIState.EXECUTING_TOOL)
            self.tool_call_received.emit(name, args, call_id)
        self.state_changed.emit(AIState.FINISHED)
        self.finished_text.emit(step.get("text", ""))


def _tool_step(name="highlight_geometry_elements", call_id="call_1", text=""):
    return {"text": text, "tool_calls": [(name, {"element_names": ["A"]}, call_id)]}


def _final_step(text="已完成。"):
    return {"text": text}


@pytest.fixture
def scripted(monkeypatch):
    _ScriptedWorker.created = []
    _ScriptedWorker.script = []
    monkeypatch.setattr(ai_mod, "AIEngineWorker", _ScriptedWorker)
    return _ScriptedWorker


@pytest.fixture
def loop_manager(ai_manager):
    """已“配置”客户端、记忆为空的 AIManager（不发真实请求）。"""
    ai_manager.client = object()
    ai_manager.memory = ChatMemoryManager()
    return ai_manager


class TestToolLoop:
    @pytest.mark.unit
    def test_tool_result_is_fed_back_and_model_continues(self, loop_manager, scripted):
        scripted.script = [_tool_step(text="我先高亮。"), _final_step()]
        seen = []

        loop_manager.ask(
            user_prompt="高亮点 A", tools=[{"type": "function"}], on_tool=lambda n, a: seen.append(n) or {"ok": True}
        )

        assert seen == ["highlight_geometry_elements"]
        # 第二轮请求 = 历史 + assistant(tool_calls) + tool 结果
        second_round = scripted.created[1].messages
        tool_call_msg = second_round[-2]
        tool_msg = second_round[-1]
        assert tool_call_msg["role"] == "assistant"
        assert tool_call_msg["content"] == "我先高亮。"
        assert tool_call_msg["tool_calls"][0]["id"] == "call_1"
        assert json.loads(tool_call_msg["tool_calls"][0]["function"]["arguments"]) == {"element_names": ["A"]}
        assert tool_msg == {"role": "tool", "tool_call_id": "call_1", "content": '{"ok": true}'}
        assert scripted.created[1].tools == [{"type": "function"}]
        # 最终回答进入记忆
        assert loop_manager.memory.history[-1]["content"] == "已完成。"

    @pytest.mark.unit
    def test_legacy_handler_returning_none_does_not_continue(self, loop_manager, scripted):
        scripted.script = [_tool_step()]
        finishes = []

        loop_manager.ask(
            user_prompt="画个圆",
            tools=[{"type": "function"}],
            on_tool=lambda n, a: None,
            on_finish=lambda: finishes.append(1),
        )

        assert len(scripted.created) == 1
        assert finishes == [1]
        assert all(m["role"] != "tool" for m in loop_manager.memory.history)

    @pytest.mark.unit
    def test_validation_failure_is_returned_to_model(self, loop_manager, scripted):
        scripted.script = [_tool_step(call_id="call_x"), _final_step()]

        loop_manager.ask(
            user_prompt="画图",
            tools=[{"type": "function"}],
            on_tool=lambda n, a: {"ok": False, "error": "参数无效"},
        )

        tool_msg = scripted.created[1].messages[-1]
        assert tool_msg["tool_call_id"] == "call_x"
        assert json.loads(tool_msg["content"]) == {"ok": False, "error": "参数无效"}

    @pytest.mark.unit
    def test_handler_exception_becomes_error_result(self, loop_manager, scripted):
        scripted.script = [_tool_step(), _final_step()]

        def boom(name, args):
            raise RuntimeError("disk on fire")

        loop_manager.ask(user_prompt="触发异常", tools=[{"type": "function"}], on_tool=boom)

        payload = json.loads(scripted.created[1].messages[-1]["content"])
        assert payload["ok"] is False
        assert "RuntimeError" in payload["error"]
        # 异常细节不回传给模型
        assert "disk on fire" not in payload["error"]

    @pytest.mark.unit
    def test_round_limit_stops_loop_and_notifies(self, loop_manager, scripted):
        rounds = ai_mod.AI_MAX_TOOL_ROUNDS
        scripted.script = [_tool_step(call_id=f"call_{i}") for i in range(rounds)] + [_final_step()]
        limit_signals = []
        finishes = []
        loop_manager.tool_round_limit_reached.connect(limit_signals.append)

        loop_manager.ask(
            user_prompt="无限循环",
            tools=[{"type": "function"}],
            on_tool=lambda n, a: {"ok": True},
            on_finish=lambda: finishes.append(1),
        )

        assert len(scripted.created) == rounds
        assert limit_signals == [rounds]
        assert finishes == [1]
        # 剩余脚本未被消费：上限之后不再请求模型
        assert len(scripted.script) == 1

    @pytest.mark.unit
    def test_finish_state_is_emitted_once_per_request(self, loop_manager, scripted):
        scripted.script = [_tool_step(), _tool_step(call_id="call_2"), _final_step()]
        states = []

        loop_manager.ask(
            user_prompt="两次工具",
            tools=[{"type": "function"}],
            on_tool=lambda n, a: {"ok": True},
            on_state_change=states.append,
        )

        assert states.count(AIState.FINISHED) == 1
        assert states[0] == AIState.THINKING
        assert states[-1] == AIState.FINISHED

    @pytest.mark.unit
    def test_cancel_between_rounds_stops_loop(self, loop_manager, scripted):
        scripted.script = [_tool_step(), _final_step()]

        def cancel_after_tool(name, args):
            loop_manager.cancel_current_task()
            return {"ok": True}

        finishes = []
        loop_manager.ask(
            user_prompt="取消",
            tools=[{"type": "function"}],
            on_tool=cancel_after_tool,
            on_finish=lambda: finishes.append(1),
        )

        assert len(scripted.created) == 1
        assert finishes == []
        assert loop_manager._active_request is None

    @pytest.mark.unit
    def test_new_ask_supersedes_previous_request(self, loop_manager, scripted):
        scripted.script = [_tool_step(), _final_step("旧请求"), _final_step("新请求")]

        def start_new_ask(name, args):
            loop_manager.ask(user_prompt="新问题")
            return {"ok": True}

        loop_manager.ask(user_prompt="旧问题", tools=[{"type": "function"}], on_tool=start_new_ask)

        # 旧请求被新请求取代后不再续跑；新请求完成
        assert [w.messages[-1]["content"] for w in scripted.created[1:]] == ["新问题"]
        assert len(scripted.created) == 2

    @pytest.mark.unit
    def test_round_end_callback_fires_between_rounds(self, loop_manager, scripted):
        scripted.script = [_tool_step(), _final_step()]
        rounds = []

        loop_manager.ask(
            user_prompt="切分消息",
            tools=[{"type": "function"}],
            on_tool=lambda n, a: {"ok": True},
            on_round_end=lambda: rounds.append(1),
        )

        assert rounds == [1]

    @pytest.mark.unit
    def test_error_in_round_reports_once(self, loop_manager, scripted):
        scripted.script = [{"error": "AI 请求失败"}]
        errors = []

        loop_manager.ask(user_prompt="出错", on_error=errors.append)

        assert errors == ["AI 请求失败"]
        assert loop_manager._active_request is None


class TestMemoryToolGroups:
    @pytest.mark.unit
    def test_tool_group_is_never_split_by_turn_limit(self):
        memory = ChatMemoryManager(max_history_turns=1, max_chars=100000)
        for i in range(5):
            memory.add_message("user", f"问题 {i}")
            memory.add_assistant_tool_calls([make_tool_call_record(f"call_{i}", "tool", {"a": 1})])
            memory.add_tool_message(f"call_{i}", "tool", "结果")

        roles = [m["role"] for m in memory.history]
        # 裁剪后不得出现后面没有紧跟 tool 结果的 tool_calls 消息
        for index, message in enumerate(memory.history):
            if message.get("tool_calls"):
                assert index + 1 < len(memory.history)
                assert memory.history[index + 1]["role"] == "tool"
                assert memory.history[index + 1]["tool_call_id"] == message["tool_calls"][0]["id"]
        assert roles.count("tool") == sum(1 for m in memory.history if m.get("tool_calls"))

    @pytest.mark.unit
    def test_char_limit_drops_plain_messages_before_tool_groups(self):
        memory = ChatMemoryManager(max_history_turns=50, max_chars=200)
        memory.add_message("user", "早" * 100)
        memory.add_assistant_tool_calls([make_tool_call_record("call_1", "tool", {})], content="")
        memory.add_tool_message("call_1", "tool", "结果")
        memory.add_message("user", "晚" * 100)

        roles = [m["role"] for m in memory.history]
        assert roles == ["assistant", "tool", "user"]

    @pytest.mark.unit
    def test_context_strips_internal_name_field(self):
        memory = ChatMemoryManager()
        memory.add_tool_message("call_1", "calculator", "42")

        assert memory.get_context() == [{"role": "tool", "tool_call_id": "call_1", "content": "42"}]
        assert memory.history[0]["name"] == "calculator"
