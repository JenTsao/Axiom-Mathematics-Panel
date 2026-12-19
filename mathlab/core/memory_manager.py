import json
from typing import Any, Dict, List, Optional

from mathlab.utils.logger import get_logger

logger = get_logger(__name__)


class ChatMemoryManager:
    """
    滑动窗口记忆管理器：防止多轮对话撑爆 Token 限制并节省 API 费用

    [修复] 改进裁剪策略：保留 system 消息和最近的重要上下文。
    工具调用以「assistant(tool_calls) + 若干 tool 结果」为一组整体保留，
    裁剪时不会把一组拆开（拆开后 OpenAI 兼容接口会拒绝孤立的消息）。
    """

    # 需要优先保留的消息角色
    _PRESERVE_ROLES = {"system", "tool"}

    def __init__(self, max_history_turns=10, max_chars=8000):
        self.max_history_turns = max_history_turns
        self.max_chars = max_chars
        self.history: List[Dict[str, Any]] = []

    def add_message(self, role: str, content: str, **extra):
        """添加一条消息并自动修剪记忆"""
        if not content and not extra:
            return
        self.history.append({"role": role, "content": content, **extra})
        self._prune_memory()

    def add_assistant_tool_calls(self, tool_calls: List[Dict[str, Any]], content: str = ""):
        """记录一条带 tool_calls 的 assistant 消息（Function Calling 回合的起点）。

        Args:
            tool_calls: OpenAI 格式的工具调用列表，每项含 ``id`` / ``type`` / ``function``。
            content: 模型在发起工具调用时附带的文本（可为空）。
        """
        if not tool_calls:
            return
        self.history.append({"role": "assistant", "content": content or "", "tool_calls": list(tool_calls)})
        self._prune_memory()

    def add_tool_message(self, tool_call_id: str, name: str, content: str):
        """专门记录工具调用的结果，保持上下文一致性"""
        self.history.append(
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "name": name,
                "content": content,
            }
        )
        self._prune_memory()

    # ------------------------------------------------------------------
    # 裁剪
    # ------------------------------------------------------------------
    @staticmethod
    def _is_tool_message(message: Dict[str, Any]) -> bool:
        return message.get("role") == "tool" or bool(message.get("tool_calls"))

    def _group_history(self) -> List[List[Dict[str, Any]]]:
        """把历史切成不可拆分的消息组。

        规则：``tool`` 结果消息并入它前面那条带 ``tool_calls`` 的 assistant 消息；
        其余消息各自成组。system 消息独立成组并始终保留。
        """
        groups: List[List[Dict[str, Any]]] = []
        for message in self.history:
            previous = groups[-1] if groups else None
            if (
                message.get("role") == "tool"
                and previous
                and previous[-1].get("role") == "assistant"
                and previous[-1].get("tool_calls")
            ):
                previous.append(message)
            else:
                groups.append([message])
        return groups

    def _prune_memory(self):
        """核心裁剪策略

        [修复] 改进策略：
        1. 始终保留所有 system 消息
        2. 按轮数裁剪非 system 消息（以消息组为单位，不拆散工具调用组）
        3. 按字符数裁剪时优先删除最老的非 system、非工具组消息
        """
        groups = self._group_history()

        # 1. 按轮数裁剪（保留最新的 N 轮，system 消息不计入轮数）
        max_messages = self.max_history_turns * 2
        kept: List[List[Dict[str, Any]]] = []
        kept_size = 0
        for group in reversed(groups):
            if group[0].get("role") == "system":
                continue
            if kept and kept_size + len(group) > max_messages:
                break
            kept.append(group)
            kept_size += len(group)
        kept.reverse()
        groups = [g for g in groups if g[0].get("role") == "system"] + kept

        # 2. 按字符数裁剪（优先删除最老的普通消息，保留 system 和工具组）
        while self._total_chars(groups) > self.max_chars and sum(len(g) for g in groups) > 2:
            deleted = False
            for i, group in enumerate(groups):
                if group[0].get("role") == "system" or self._is_tool_message(group[0]):
                    continue
                groups.pop(i)
                deleted = True
                break

            if not deleted:
                # 如果只剩 system 和工具组，删除最老的整组工具调用
                for i, group in enumerate(groups):
                    if self._is_tool_message(group[0]):
                        groups.pop(i)
                        deleted = True
                        break

            if not deleted:
                # 没有可删除的消息了
                break

        self.history = [message for group in groups for message in group]

    @staticmethod
    def _total_chars(groups: List[List[Dict[str, Any]]]) -> int:
        return sum(len(str(message.get("content", ""))) for group in groups for message in group)

    # ------------------------------------------------------------------
    # 读取
    # ------------------------------------------------------------------
    def get_context(self) -> list:
        """返回当前的完整上下文（可直接发给 OpenAI 兼容接口）"""
        context = []
        for message in self.history:
            if message.get("role") == "tool":
                # OpenAI 兼容接口的 tool 消息只需要 tool_call_id 与 content
                context.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.get("tool_call_id", ""),
                        "content": message.get("content", ""),
                    }
                )
            else:
                context.append(dict(message))
        return context

    def clear(self):
        self.history.clear()
        logger.info("对话记忆已清空")


def make_tool_call_record(call_id: str, name: str, args: Optional[dict]) -> Dict[str, Any]:
    """构造 OpenAI 格式的 tool_calls 条目。

    Args:
        call_id: 工具调用 id，需与对应 tool 结果消息的 ``tool_call_id`` 一致。
        name: 工具名。
        args: 解析后的参数字典；会被重新序列化为 JSON 字符串。

    Returns:
        形如 ``{"id": ..., "type": "function", "function": {"name": ..., "arguments": ...}}`` 的字典。
    """
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args or {}, ensure_ascii=False)},
    }
