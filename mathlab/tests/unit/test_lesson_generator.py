"""课堂生成器（P0-3）回归测试。

覆盖两阶段大纲/场景生成、四类场景载荷校验、坏 JSON 自动修复一次、
教学质量门重试与记录、取消流程、后台 Worker 信号，以及 AI 面板入口
（结果经 ``lesson_generated`` 交给主窗口写入当前工程）。
"""

import json
import threading
import types

import pytest
from PySide6.QtCore import Qt

from mathlab.core.lesson_generator import (
    LessonGenerationCancelled,
    LessonGenerationError,
    LessonGenerator,
    LessonOutline,
    validate_lesson,
    validate_outline,
    validate_scene,
)
from mathlab.data.project_schema import normalize_lesson
from mathlab.utils.i18n_manager import t

GOOD_MARKDOWN = (
    "首先回顾函数 $f(x)=x^2$ 在 $x=1$ 处的割线。因为割线斜率的极限刻画切线斜率，"
    "所以取极限后得到导数。步骤一：计算差商；步骤二：令 $h$ 趋近 0。"
    "最后得到 $f'(1)=2$。我们可以在画板上画图观察这一过程。"
    "为什么差商的极限恰好等于切线斜率？"
)


class _FakeAI:
    """按顺序返回预设响应的 Mock AIManager。"""

    def __init__(self, responses):
        self._responses = [
            response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)
            for response in responses
        ]
        self.calls = []

    def complete(self, messages, temperature=0.3, slot=None):
        self.calls.append({"messages": messages, "temperature": temperature, "slot": slot})
        if not self._responses:
            raise AssertionError("mock LLM 响应已用尽")
        return self._responses.pop(0)


def _plan(scene_type, title, objective, level="理解", knowledge_point="导数"):
    return {
        "type": scene_type,
        "title": title,
        "objective": objective,
        "estimatedSeconds": 180,
        "cognitiveLevel": level,
        "knowledgePoint": knowledge_point,
    }


def _outline_payload(scenes=None):
    return {
        "title": "导数的几何意义",
        "language": "zh-CN",
        "goals": ["理解导数即切线斜率", "会用差商求简单函数的导数"],
        "scenes": (
            scenes
            if scenes is not None
            else [
                _plan("explain", "从割线到切线", "理解导数即切线斜率", "理解"),
                _plan("canvas", "观察割线逼近", "在画板上观察割线逼近切线", "应用"),
                _plan("notebook", "数值计算差商", "用代码计算差商并取极限", "应用"),
                _plan("quiz", "随堂检测", "检测对导数定义的理解", "分析"),
            ]
        ),
    }


def _explain_payload(title="从割线到切线", objective="理解导数即切线斜率", markdown=None):
    return {
        "type": "explain",
        "title": title,
        "objective": objective,
        "content": {"markdown": GOOD_MARKDOWN if markdown is None else markdown, "latex": ["f'(1)=2"]},
    }


def _canvas_payload():
    return {
        "type": "canvas",
        "title": "观察割线逼近",
        "objective": "在画板上观察割线逼近切线",
        "content": {
            "markdown": GOOD_MARKDOWN,
            "commands": [
                {"cmd": "add_point", "x": 1, "y": 1, "name": "A"},
                {"cmd": "add_point", "x": 2, "y": 4, "name": "B"},
                {"cmd": "add_segment", "p1": "A", "p2": "B"},
            ],
        },
    }


def _notebook_payload():
    code = (
        "def diff_quotient(f, x, h):\n"
        "    print('步骤 h=', h)\n"
        "    return (f(x + h) - f(x)) / h\n"
        "for h in [0.1, 0.01]:\n"
        "    print(diff_quotient(lambda t: t * t, 1, h))\n"
    )
    return {
        "type": "notebook",
        "title": "数值计算差商",
        "objective": "用代码计算差商并取极限",
        "content": {"cells": [{"type": "markdown", "content": GOOD_MARKDOWN}, {"type": "code", "content": code}]},
    }


def _quiz_payload():
    return {
        "type": "quiz",
        "title": "随堂检测",
        "objective": "检测对导数定义的理解",
        "content": {
            "questions": [
                {
                    "id": "q1",
                    "type": "single",
                    "knowledge_point": "导数",
                    "question": "函数 $f(x)=x^2$ 在 $x=1$ 处的导数是？",
                    "options": ["1", "2", "3"],
                    "answer": "B",
                    "explanation": "因为导数是切线斜率，所以用差商取极限，步骤一求极限得 2。",
                }
            ]
        },
    }


def _four_scene_responses():
    return [_outline_payload(), _explain_payload(), _canvas_payload(), _notebook_payload(), _quiz_payload()]


def _single_scene_responses(scene_payloads=None):
    scenes = [_plan("explain", "从割线到切线", "理解导数即切线斜率", "理解")]
    responses = [_outline_payload(scenes)]
    for payload in scene_payloads or [_explain_payload()]:
        responses.append(payload)
    return responses


# ======================================================================
# schema 校验
# ======================================================================
class TestValidation:
    @pytest.mark.unit
    def test_outline_valid_and_error_cases(self):
        assert validate_outline(_outline_payload()) == []
        assert validate_outline("not a dict")
        assert validate_outline({"title": "", "goals": [], "scenes": []})

        bad = _outline_payload([_plan("hologram", "x", "y")])
        assert any("type" in error for error in validate_outline(bad))

        bad_level = _outline_payload([_plan("explain", "x", "y", level="天才")])
        assert any("cognitiveLevel" in error for error in validate_outline(bad_level))

        bad_seconds = _outline_payload([{**_plan("explain", "x", "y"), "estimatedSeconds": 0}])
        assert any("estimatedSeconds" in error for error in validate_outline(bad_seconds))

        too_many = _outline_payload([_plan("explain", f"t{i}", "o") for i in range(9)])
        assert any("超限" in error for error in validate_outline(too_many))

    @pytest.mark.unit
    def test_all_four_scene_types_pass_validation(self):
        for payload in (_explain_payload(), _canvas_payload(), _notebook_payload(), _quiz_payload()):
            assert validate_scene(payload) == [], payload["type"]
            assert validate_lesson({"title": "课堂", "scenes": [payload]}) == []

    @pytest.mark.unit
    def test_scene_error_cases(self):
        assert validate_scene("junk")
        assert validate_scene({"type": "hologram"})
        assert validate_scene({"type": "explain", "title": "", "content": {"markdown": "x"}})

        empty_explain = _explain_payload(markdown="")
        assert any("markdown" in error for error in validate_scene(empty_explain))

        bad_canvas = _canvas_payload()
        bad_canvas["content"]["commands"] = [{"cmd": "add_point", "x": "a", "y": 1}]
        assert any("execute_geometry_draw" in error for error in validate_scene(bad_canvas))

        no_code = _notebook_payload()
        no_code["content"]["cells"] = [{"type": "markdown", "content": "说明"}]
        assert any("code" in error for error in validate_scene(no_code))

        bad_quiz = _quiz_payload()
        bad_quiz["content"]["questions"][0]["answer"] = "D"
        assert any("标准答案" in error for error in validate_scene(bad_quiz))

        unknown_quiz = _quiz_payload()
        unknown_quiz["content"]["questions"].append({"type": "hologram", "question": "?"})
        assert any("无法识别" in error for error in validate_scene(unknown_quiz))

        bad_actions = _explain_payload()
        bad_actions["actions"] = "not a list"
        assert any("actions" in error for error in validate_scene(bad_actions))

    @pytest.mark.unit
    def test_validate_lesson_reports_scene_prefix(self):
        errors = validate_lesson({"title": "课堂", "scenes": [_explain_payload(), {"type": "explain"}]})
        assert len(errors) == 2
        assert all(error.startswith("第 2 个场景") for error in errors)


# ======================================================================
# 大纲生成与修复
# ======================================================================
class TestOutlineGeneration:
    @pytest.mark.unit
    def test_outline_prompt_injects_pedagogy_and_student_context(self):
        from mathlab.core.student_model import StudentModel

        ai = _FakeAI([_outline_payload()])
        generator = LessonGenerator(ai_manager=ai, student_model=StudentModel())

        outline = generator.generate_outline("导数", materials=["人教版 §5.1"])

        assert isinstance(outline, LessonOutline)
        assert outline.title == "导数的几何意义"
        assert outline.goals == ["理解导数即切线斜率", "会用差商求简单函数的导数"]
        assert [scene["type"] for scene in outline.scenes] == ["explain", "canvas", "notebook", "quiz"]
        assert outline.scenes[0]["cognitiveLevel"] == "理解"

        call = ai.calls[0]
        assert call["slot"] == "course.outline"
        system_text = call["messages"][0]["content"]
        user_text = call["messages"][1]["content"]
        assert "课堂大纲" in system_text
        assert "导数" in user_text and "人教版 §5.1" in user_text
        assert "Bloom" in user_text and "UDL" in user_text
        assert "最近发展区" in user_text
        assert "学情画像" in user_text

    @pytest.mark.unit
    def test_outline_without_student_still_injects_bloom_and_udl(self):
        ai = _FakeAI([_outline_payload()])
        generator = LessonGenerator(ai_manager=ai)

        generator.generate_outline("导数")

        user_text = ai.calls[0]["messages"][1]["content"]
        assert "Bloom" in user_text and "UDL" in user_text
        assert "Vygotsky 最近发展区" not in user_text

    @pytest.mark.unit
    def test_generate_with_repair_recovers_bad_json_once(self):
        ai = _FakeAI(["抱歉，下面不是合法 JSON", _outline_payload()])
        generator = LessonGenerator(ai_manager=ai)

        outline = generator.generate_outline("导数")

        assert outline.title == "导数的几何意义"
        assert len(ai.calls) == 2
        repair_messages = ai.calls[1]["messages"]
        assert repair_messages[-2] == {"role": "assistant", "content": "抱歉，下面不是合法 JSON"}
        assert repair_messages[-1]["role"] == "user"
        assert "错误列表" in repair_messages[-1]["content"]
        assert "JSON" in repair_messages[-1]["content"]

    @pytest.mark.unit
    def test_generate_with_repair_gives_up_after_one_retry(self):
        ai = _FakeAI(["不是 JSON", "仍然不是 JSON"])
        generator = LessonGenerator(ai_manager=ai)

        with pytest.raises(LessonGenerationError):
            generator.generate_outline("导数")
        assert len(ai.calls) == 2

    @pytest.mark.unit
    def test_schema_invalid_outline_is_repaired_with_errors(self):
        broken = _outline_payload([_plan("hologram", "x", "y")])
        ai = _FakeAI([broken, _outline_payload()])
        generator = LessonGenerator(ai_manager=ai)

        outline = generator.generate_outline("导数")

        assert [scene["type"] for scene in outline.scenes][0] == "explain"
        assert "hologram" in ai.calls[1]["messages"][-1]["content"]


# ======================================================================
# 完整生成流程
# ======================================================================
class TestFullGeneration:
    @pytest.mark.unit
    def test_generate_produces_schema_valid_lesson_with_progress(self):
        from mathlab.core.ai_tools import validate_tool_call

        ai = _FakeAI(_four_scene_responses())
        generator = LessonGenerator(ai_manager=ai)
        progress = []

        lesson = generator.generate("导数的几何意义", ["人教版 §5.1"], on_progress=progress.append)

        assert validate_lesson(lesson) == []
        assert normalize_lesson(lesson) == lesson
        assert lesson["title"] == "导数的几何意义"
        assert lesson["language"] == "zh-CN"
        assert lesson["studentProfileRef"] == "default"
        assert lesson["skills"] == []
        assert lesson["id"].startswith("lesson_")
        assert [scene["type"] for scene in lesson["scenes"]] == ["explain", "canvas", "notebook", "quiz"]
        assert [scene["id"] for scene in lesson["scenes"]] == ["scene_1", "scene_2", "scene_3", "scene_4"]
        assert [scene["cognitiveLevel"] for scene in lesson["scenes"]] == ["理解", "应用", "应用", "分析"]
        assert all(
            scene["qualityGate"] == {"passed": True, "score": 1.0, "attempts": 1, "issues": []}
            for scene in lesson["scenes"]
        )

        canvas = lesson["scenes"][1]
        assert validate_tool_call("execute_geometry_draw", {"commands": canvas["content"]["commands"]})[0]
        notebook = lesson["scenes"][2]
        assert [cell["type"] for cell in notebook["content"]["cells"]] == ["markdown", "code"]
        quiz = lesson["scenes"][3]
        assert quiz["content"]["questions"][0]["type"] == "single"
        assert quiz["content"]["questions"][0]["answer"] == "B"

        stages = [event["stage"] for event in progress]
        assert stages == ["outline", "scene", "scene", "scene", "scene", "validate", "complete"]
        percents = [event["percent"] for event in progress]
        assert percents == sorted(percents) and percents[0] == 5 and percents[-1] == 100
        assert progress[1]["current"] == 1 and progress[1]["total"] == 4

        assert ai.calls[0]["slot"] == "course.outline"
        assert all(call["slot"] == "course.content" for call in ai.calls[1:])

    @pytest.mark.unit
    def test_generate_collects_source_refs_and_materials(self):
        materials = [
            {"materialId": "mat_1", "chunkId": "c_1", "title": "教材 §5.1"},
            "补充讲义",
        ]
        ai = _FakeAI(_single_scene_responses())
        lesson = LessonGenerator(ai_manager=ai).generate("导数", materials)

        assert lesson["sourceRefs"] == [{"materialId": "mat_1", "chunkId": "c_1", "title": "教材 §5.1"}]
        outline_prompt = ai.calls[0]["messages"][1]["content"]
        assert "教材 §5.1" in outline_prompt and "补充讲义" in outline_prompt

    @pytest.mark.unit
    def test_generate_uses_injected_llm_callback(self):
        responses = [json.dumps(item, ensure_ascii=False) for item in _single_scene_responses()]
        seen_slots = []

        def fake_llm(messages, temperature=0.3, slot=None):
            seen_slots.append(slot)
            return responses.pop(0)

        lesson = LessonGenerator(llm=fake_llm).generate("导数")

        assert lesson["scenes"][0]["type"] == "explain"
        assert seen_slots == ["course.outline", "course.content"]

    @pytest.mark.unit
    def test_empty_topic_and_missing_ai_raise_readable_errors(self):
        with pytest.raises(LessonGenerationError) as exc_info:
            LessonGenerator().generate("   ")
        assert str(exc_info.value) == t("lesson.error.empty_topic")

        with pytest.raises(LessonGenerationError) as exc_info:
            LessonGenerator(ai_manager=None).generate("导数")
        assert str(exc_info.value) == t("lesson.error.no_ai")

    @pytest.mark.unit
    def test_llm_exception_and_empty_response_are_wrapped(self):
        class _BrokenAI:
            def complete(self, messages, temperature=0.3, slot=None):
                raise RuntimeError("network down")

        with pytest.raises(LessonGenerationError) as exc_info:
            LessonGenerator(ai_manager=_BrokenAI()).generate("导数")
        assert "network down" in str(exc_info.value)

        with pytest.raises(LessonGenerationError) as exc_info:
            LessonGenerator(ai_manager=_FakeAI([""])).generate("导数")
        assert str(exc_info.value) == t("lesson.error.empty_response")

    @pytest.mark.unit
    def test_scene_type_mismatch_is_repaired(self):
        wrong_type = _canvas_payload()
        ai = _FakeAI([_outline_payload(_single_scene_responses()[0]["scenes"]), wrong_type, _explain_payload()])
        lesson = LessonGenerator(ai_manager=ai).generate("导数")

        assert lesson["scenes"][0]["type"] == "explain"
        repair_text = ai.calls[2]["messages"][-1]["content"]
        assert "场景类型应为 explain" in repair_text


# ======================================================================
# 质量门
# ======================================================================
class TestQualityGate:
    @pytest.mark.unit
    def test_quality_failure_retries_once_with_feedback_and_records_success(self):
        bad = _explain_payload(markdown="太短了")
        good = _explain_payload()
        ai = _FakeAI([_outline_payload(_single_scene_responses()[0]["scenes"]), bad, good])

        lesson = LessonGenerator(ai_manager=ai).generate("导数")

        scene = lesson["scenes"][0]
        assert scene["qualityGate"]["passed"] is True
        assert scene["qualityGate"]["attempts"] == 2
        assert scene["qualityGate"]["issues"] == []
        assert scene["qualityGate"]["score"] >= 0.6
        assert len(ai.calls) == 3
        retry_prompt = ai.calls[2]["messages"][-1]["content"]
        assert "内容理解" in retry_prompt
        assert "缺少数学公式" in retry_prompt
        assert "改进反馈" in retry_prompt

    @pytest.mark.unit
    def test_quality_failure_after_retry_is_recorded_not_raised(self):
        bad = _explain_payload(markdown="太短了")
        ai = _FakeAI([_outline_payload(_single_scene_responses()[0]["scenes"]), bad, bad])

        lesson = LessonGenerator(ai_manager=ai).generate("导数")

        scene = lesson["scenes"][0]
        assert scene["qualityGate"]["passed"] is False
        assert scene["qualityGate"]["attempts"] == 2
        assert scene["qualityGate"]["issues"]
        assert any("缺少数学公式" in issue for issue in scene["qualityGate"]["issues"])
        assert validate_lesson(lesson) == []
        assert len(ai.calls) == 3

    @pytest.mark.unit
    def test_quality_retry_invalid_output_keeps_first_scene_and_records(self):
        bad = _explain_payload(markdown="太短了")
        ai = _FakeAI([_outline_payload(_single_scene_responses()[0]["scenes"]), bad, "not json"])

        lesson = LessonGenerator(ai_manager=ai).generate("导数")

        scene = lesson["scenes"][0]
        assert scene["content"]["markdown"] == "太短了"
        assert scene["qualityGate"]["passed"] is False
        assert scene["qualityGate"]["attempts"] == 2
        assert any("重试输出未通过校验" in issue for issue in scene["qualityGate"]["issues"])


# ======================================================================
# 取消
# ======================================================================
class TestCancellation:
    @pytest.mark.unit
    def test_cancel_before_start_skips_llm(self):
        event = threading.Event()
        event.set()
        ai = _FakeAI([])
        with pytest.raises(LessonGenerationCancelled):
            LessonGenerator(ai_manager=ai).generate("导数", cancel_event=event)
        assert ai.calls == []

    @pytest.mark.unit
    def test_cancel_between_outline_and_scenes(self):
        event = threading.Event()
        ai = _FakeAI([_outline_payload(_single_scene_responses()[0]["scenes"])])

        def on_progress(payload):
            if payload["stage"] == "scene":
                event.set()

        with pytest.raises(LessonGenerationCancelled):
            LessonGenerator(ai_manager=ai).generate("导数", on_progress=on_progress, cancel_event=event)
        assert len(ai.calls) == 1


# ======================================================================
# Worker 与面板入口（Qt）
# ======================================================================
class _FakeGenerator:
    def __init__(self, behaviour):
        self.behaviour = behaviour

    def generate(self, topic, materials=None, on_progress=None, cancel_event=None, **options):
        return self.behaviour(topic, materials, on_progress, cancel_event, options)


class TestLessonWorker:
    @pytest.mark.qt
    def test_worker_emits_progress_and_finished(self, qtbot):
        from mathlab.core.async_workers import LessonGenerationWorker

        def behaviour(topic, materials, on_progress, cancel_event, options):
            on_progress({"stage": "outline", "current": 0, "total": 0, "percent": 5, "message": "outline"})
            return {"title": topic, "scenes": []}

        worker = LessonGenerationWorker(_FakeGenerator(behaviour), "导数", ["材料"])
        finished, progress, errors, cancelled = [], [], [], []
        worker.signals.finished.connect(finished.append)
        worker.signals.progress.connect(progress.append)
        worker.signals.error.connect(errors.append)
        worker.signals.cancelled.connect(lambda: cancelled.append(True))

        from PySide6.QtCore import QThreadPool

        QThreadPool.globalInstance().start(worker)
        qtbot.waitUntil(lambda: bool(finished), timeout=5000)

        assert finished[0] == {"title": "导数", "scenes": []}
        assert progress[0]["stage"] == "outline"
        assert errors == [] and cancelled == []

    @pytest.mark.qt
    def test_worker_emits_cancelled_when_cancel_requested(self, qtbot):
        from mathlab.core.async_workers import LessonGenerationWorker

        def behaviour(topic, materials, on_progress, cancel_event, options):
            if cancel_event.is_set():
                raise LessonGenerationCancelled("cancelled")
            return {"title": topic, "scenes": []}

        worker = LessonGenerationWorker(_FakeGenerator(behaviour), "导数")
        worker.cancel()
        finished, cancelled = [], []
        worker.signals.finished.connect(finished.append)
        worker.signals.cancelled.connect(lambda: cancelled.append(True))

        from PySide6.QtCore import QThreadPool

        QThreadPool.globalInstance().start(worker)
        qtbot.waitUntil(lambda: bool(cancelled), timeout=5000)

        assert finished == []

    @pytest.mark.qt
    def test_worker_emits_readable_error(self, qtbot):
        from mathlab.core.async_workers import LessonGenerationWorker

        def behaviour(topic, materials, on_progress, cancel_event, options):
            raise LessonGenerationError("模型不可用")

        worker = LessonGenerationWorker(_FakeGenerator(behaviour), "导数")
        errors = []
        worker.signals.error.connect(errors.append)

        from PySide6.QtCore import QThreadPool

        QThreadPool.globalInstance().start(worker)
        qtbot.waitUntil(lambda: bool(errors), timeout=5000)

        assert errors == ["模型不可用"]


class TestLessonPanelEntry:
    @pytest.mark.qt
    def test_empty_topic_shows_hint_and_does_not_start(self, qtbot, monkeypatch):
        from mathlab.ui import ai_tools_panel

        panel = ai_tools_panel.AIToolsPanel()
        qtbot.addWidget(panel)
        started = []
        monkeypatch.setattr(panel, "_set_lesson_running", lambda running: started.append(running))

        qtbot.mouseClick(panel.lesson_generate_btn, Qt.MouseButton.LeftButton)

        assert panel.lesson_status_label.text() == t("lesson.error.empty_topic")
        assert started == []
        assert panel.lesson_running is False

    @pytest.mark.qt
    def test_generate_button_produces_lesson_and_emits_signal(self, qtbot):
        from mathlab.ui import ai_tools_panel

        panel = ai_tools_panel.AIToolsPanel()
        qtbot.addWidget(panel)
        panel.ai_manager = _FakeAI(_single_scene_responses())
        generated = []
        panel.lesson_generated.connect(generated.append)

        panel.lesson_topic_input.setText("导数的几何意义")
        panel.lesson_materials_input.setPlainText("人教版 §5.1\n补充讲义")
        qtbot.mouseClick(panel.lesson_generate_btn, Qt.MouseButton.LeftButton)

        qtbot.waitUntil(lambda: bool(generated), timeout=5000)
        lesson = generated[0]
        assert validate_lesson(lesson) == []
        assert lesson["title"] == "导数的几何意义"
        assert panel.lesson_running is False
        assert panel.lesson_generate_btn.isEnabled()
        assert not panel.lesson_cancel_btn.isEnabled()
        assert panel.lesson_progress.value() == 100
        assert panel.last_lesson == lesson
        assert panel.lesson_status_label.text() == t(
            "lesson.result.summary", title=lesson["title"], count=len(lesson["scenes"])
        )

    @pytest.mark.qt
    def test_cancel_restores_panel_state(self, qtbot, monkeypatch):
        from mathlab.ui import ai_tools_panel

        class _SlowGenerator:
            def __init__(self, ai_manager=None, student_model=None):
                self.ai_manager = ai_manager
                self.student_model = student_model

            def generate(self, topic, materials=None, on_progress=None, cancel_event=None, **options):
                if on_progress:
                    on_progress({"stage": "outline", "current": 0, "total": 0, "percent": 5, "message": "outline"})
                cancel_event.wait(5)
                raise LessonGenerationCancelled("cancelled")

        monkeypatch.setattr(ai_tools_panel, "LessonGenerator", _SlowGenerator)
        panel = ai_tools_panel.AIToolsPanel()
        qtbot.addWidget(panel)
        panel.ai_manager = _FakeAI([])
        generated = []
        panel.lesson_generated.connect(generated.append)

        panel.lesson_topic_input.setText("导数")
        qtbot.mouseClick(panel.lesson_generate_btn, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: panel.lesson_progress.value() == 5, timeout=5000)
        assert panel.lesson_running is True
        assert panel.lesson_cancel_btn.isEnabled()

        qtbot.mouseClick(panel.lesson_cancel_btn, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: not panel.lesson_running, timeout=5000)

        assert generated == []
        assert panel.lesson_status_label.text() == t("lesson.status.cancelled")
        assert panel.lesson_progress.value() == 0
        assert panel.lesson_generate_btn.isEnabled()
        assert not panel.lesson_cancel_btn.isEnabled()
        assert panel.lesson_worker is None

    @pytest.mark.qt
    def test_error_restores_panel_state(self, qtbot):
        from mathlab.ui import ai_tools_panel

        class _BrokenAI:
            def complete(self, messages, temperature=0.3, slot=None):
                raise RuntimeError("no network")

        panel = ai_tools_panel.AIToolsPanel()
        qtbot.addWidget(panel)
        panel.ai_manager = _BrokenAI()
        generated = []
        panel.lesson_generated.connect(generated.append)

        panel.lesson_topic_input.setText("导数")
        qtbot.mouseClick(panel.lesson_generate_btn, Qt.MouseButton.LeftButton)
        qtbot.waitUntil(lambda: not panel.lesson_running and panel.lesson_worker is None, timeout=5000)

        assert generated == []
        assert "no network" in panel.lesson_status_label.text()
        assert panel.lesson_generate_btn.isEnabled()
        assert not panel.lesson_cancel_btn.isEnabled()

    @pytest.mark.unit
    def test_main_window_slot_writes_current_lesson(self):
        from mathlab.ui._mixin_ai import AIMixin

        class _Host(AIMixin):
            def __init__(self):
                self.current_lesson = {}
                self.project_manager = types.SimpleNamespace(lesson={})

        host = _Host()
        lesson = {"title": "导数", "scenes": []}

        AIMixin._on_lesson_generated(host, lesson)

        assert host.current_lesson == lesson
        assert host.project_manager.lesson == lesson
