"""AI 流式引擎线程（从 ``ai_manager.py`` 拆出）。

本模块同时承担两件事：

1. **Qt / OpenAI 兼容层的单一真源** —— ``ai_manager.py`` 与插件都要用 ``QObject`` /
   ``Signal`` 和 openai 的异常类，兼容导入只在这里写一遍，别处一律从本模块取。
2. **Function Calling 流式工作线程** —— ``AIEngineWorker`` 负责发请求、攒流式分片、
   聚合 tool_calls 并通过信号回传，不掺任何业务判断。

拆出动机：原 ``ai_manager.py`` 单文件 1664 行，``AIEngineWorker.run()`` 内联在
``AIManager`` 与三个 Agent 之间，改动任何一处都要在千行文件里定位。
"""

from __future__ import annotations

import importlib
import json
import uuid
from enum import Enum
from typing import TYPE_CHECKING, Any

from mathlab.utils.logger import get_logger

logger = get_logger(__name__)

if TYPE_CHECKING:
    # 以下符号由 _ensure_openai() 在第一次访问时懒加载并写入模块全局。
    # 仅在类型检查期声明，运行时不创建属性，保持 PEP 562 __getattr__ 的惰性导入行为。
    OPENAI_AVAILABLE: bool
    OpenAI: Any
    APIConnectionError: Any
    APIStatusError: Any
    APITimeoutError: Any
    AuthenticationError: Any
    RateLimitError: Any

# --- Qt / OpenAI 兼容层（全仓唯一一处，别处请从本模块 import） ----------------
# 项目 GUI 绑定是 PySide6，必须优先加载：若同机装有 PyQt5 而本模块先选了它，
# QObject / Signal 会与 UI 层的 PySide6 信号跨绑定失配（connect 静默失效）。
#
# 这里用 importlib 动态取模块，而不是 try/except 嵌套 import：mypy 对嵌套
# try 里的同名 import 会报 no-redef，对末尾 `= object` 兜底又报 Cannot assign
# to a type；而 mypy.ini 开了 warn_unused_ignores，补 type: ignore 会在不报错的
# 版本上变成 unused-ignore（本地 2.4.1 与 CI 判定不一致）。因此把三个符号显式
# 声明为 Any，只在下面统一赋值一次，两个方向的问题同时消失。
QObject: Any = None
QThread: Any = None
Signal: Any = None
QT_AVAILABLE = False

for _module_name in ("PySide6.QtCore", "PyQt5.QtCore"):
    try:
        _qt_core = importlib.import_module(_module_name)
    except Exception:  # noqa: BLE001 - 任一绑定缺失都只是降级，不抛
        continue
    _signal = getattr(_qt_core, "Signal", None) or getattr(_qt_core, "pyqtSignal", None)
    if _signal is None:
        continue
    QObject = _qt_core.QObject
    QThread = _qt_core.QThread
    Signal = _signal
    QT_AVAILABLE = True
    break

if not QT_AVAILABLE:
    # Qt 绑定未打桩时兜底成 object；三个符号已声明为 Any，赋值不会触发类型冲突。
    QObject = QThread = Signal = object

# openai SDK 仅在真正配置 AI 客户端 / 处理 SDK 异常时才需要；导入耗时约 1.7s，
# 放在模块导入期会直接拖慢冷启动。这里按访问懒加载，同时保持兼容符号不变。
_OPENAI_SYMBOLS = (
    "APIConnectionError",
    "APIStatusError",
    "APITimeoutError",
    "AuthenticationError",
    "OpenAI",
    "RateLimitError",
)
_openai_loaded = False


def _ensure_openai() -> None:
    """按需导入 openai SDK，并回填兼容层全局符号（只执行一次）。"""
    global _openai_loaded, OPENAI_AVAILABLE, OpenAI
    global APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError, RateLimitError
    if _openai_loaded:
        return
    _openai_loaded = True
    try:
        from openai import (
            APIConnectionError,
            APIStatusError,
            APITimeoutError,
            AuthenticationError,
            OpenAI,
            RateLimitError,
        )

        OPENAI_AVAILABLE = True
    except ImportError:
        OPENAI_AVAILABLE = False
        OpenAI = object
        AuthenticationError = APIConnectionError = Exception
        APIStatusError = APITimeoutError = RateLimitError = Exception


def __getattr__(name: str) -> Any:
    if name == "OPENAI_AVAILABLE" or name in _OPENAI_SYMBOLS:
        _ensure_openai()
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def describe_api_error(exc: Exception) -> str:
    """把 SDK/网络异常翻译成面向用户的简短提示。

    自建网关的 base_url、上游返回体、请求 id 一律不得进 UI（既泄露部署细节，
    对用户也没有可读性）。完整异常仍然写日志，只是不再进 UI。

    Args:
        exc: openai SDK 抛出的异常（缺失 SDK 时退化为普通 ``Exception``）。

    Returns:
        可直接展示给用户的中文短句。
    """
    _ensure_openai()
    # 异常类由 _ensure_openai() 懒加载回填到模块全局（TYPE_CHECKING 下已声明）；
    # pyflakes 看不到运行期赋值，故对这几处名字加 noqa: F821。
    if isinstance(exc, AuthenticationError):  # noqa: F821
        return "API Key 无效或已过期，请在“偏好设置”里重新填写。"
    if isinstance(exc, RateLimitError):  # noqa: F821
        return "请求过于频繁或额度已用尽，请稍后再试。"
    if isinstance(exc, APITimeoutError):  # noqa: F821
        return "请求超时：模型服务器没有及时响应。"
    if isinstance(exc, APIConnectionError):  # noqa: F821
        return "无法连接到 AI 服务，请检查网络或 Base URL 是否正确。"
    if isinstance(exc, APIStatusError):  # noqa: F821
        status = getattr(exc, "status_code", None)
        if status in (404, 410):
            return f"接口或模型不存在（HTTP {status}），请检查模型名称。"
        if status and status >= 500:
            return f"AI 服务暂时不可用（HTTP {status}），请稍后再试。"
        return f"AI 服务返回错误（HTTP {status}）。" if status else "AI 服务返回错误。"
    return "AI 请求失败，详见日志。"


class AIState(Enum):
    IDLE = "空闲"
    THINKING = "思考中..."  # 已发请求，等待首字节 (TTFB)
    GENERATING = "生成中..."  # 正在打字输出
    EXECUTING_TOOL = "执行工具中..."  # 正在调用画笔等本地函数
    FINISHED = "完成"
    ERROR = "出错了"


class AIEngineWorker(QThread):
    """统一、纯净的流式 AI 核心线程。

    全面废弃野路子正则，严格使用 Function Calling，支持 Token 统计。
    """

    state_changed = Signal(AIState)
    chunk_received = Signal(str)
    # (工具名, 参数字典, tool_call_id)：id 供上层回填 tool 消息时配对
    tool_call_received = Signal(str, object, str)
    usage_reported = Signal(int, int)
    finished_text = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, client: OpenAI, model: str, messages: list, tools: list = None):
        super().__init__()
        self.client = client
        self.model = model
        self.messages = messages
        self.tools = tools
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def stop(self):
        self.cancel()

    def run(self):
        self.state_changed.emit(AIState.THINKING)
        try:
            response = self._create_stream()
            full_text, tool_calls_buffer = self._consume_stream(response)

            if tool_calls_buffer:
                self._emit_tool_calls(tool_calls_buffer)

            if not self._is_cancelled:
                self.state_changed.emit(AIState.FINISHED)
                self.finished_text.emit(full_text)
            else:
                self.state_changed.emit(AIState.IDLE)

        except Exception as e:
            self.state_changed.emit(AIState.ERROR)
            # 不把 str(e) 原样发给 UI（会带出 base_url / 上游响应体），完整异常只写日志
            self.error_occurred.emit(describe_api_error(e))
            logger.error("AI Worker Error: %s", e, exc_info=True)

    # ------------------------------------------------------------------
    # 内部步骤（拆开只为让 run() 保持线性可读）
    # ------------------------------------------------------------------
    def _create_stream(self):
        """发起带 Function Calling 的流式请求。"""
        kwargs = {
            "model": self.model,
            "messages": self.messages,
            "stream": True,
            "temperature": 0.3,
            "stream_options": {"include_usage": True},
        }
        if self.tools:
            kwargs["tools"] = self.tools
            kwargs["tool_choice"] = "auto"
        return self.client.chat.completions.create(**kwargs)

    def _consume_stream(self, response):
        """遍历流式分片，返回 (纯文本, tool_calls 缓冲)。

        tool_calls 按 index 聚合，因为 SDK 会把函数名与参数切成多个分片下发。
        """
        full_text = ""
        tool_calls_buffer = {}
        has_started_typing = False

        for chunk in response:
            if self._is_cancelled:
                break

            if chunk.usage is not None:
                self.usage_reported.emit(chunk.usage.prompt_tokens, chunk.usage.completion_tokens)
                continue

            if not chunk.choices:
                continue

            delta = chunk.choices[0].delta
            content = getattr(delta, "content", None)
            delta_tool_calls = getattr(delta, "tool_calls", None)

            if not has_started_typing and (content or delta_tool_calls):
                has_started_typing = True
                self.state_changed.emit(AIState.GENERATING)

            if content:
                full_text += content
                self.chunk_received.emit(content)

            if delta_tool_calls:
                for tc in delta_tool_calls:
                    self._accumulate_tool_call(tool_calls_buffer, tc)

        return full_text, tool_calls_buffer

    @staticmethod
    def _accumulate_tool_call(buffer: dict, tc) -> None:
        """把一个 tool_call 分片并入缓冲区。"""
        idx = tc.index
        if idx not in buffer:
            name = (tc.function.name or "") if tc.function else ""
            buffer[idx] = {"name": name, "arguments": ""}
        elif tc.function and tc.function.name:
            buffer[idx]["name"] = tc.function.name

        # tool_call_id 通常只在首个分片出现；缺失时由 _emit_tool_calls 兜底生成
        call_id = getattr(tc, "id", None)
        if call_id:
            buffer[idx]["id"] = call_id

        if tc.function and tc.function.arguments:
            buffer[idx]["arguments"] += tc.function.arguments

    def _emit_tool_calls(self, tool_calls_buffer: dict) -> list:
        """把攒好的 tool_calls 逐个解析成参数字典并发出。

        Returns:
            本轮发出的工具调用记录列表，每项含 ``id`` / ``name`` / ``args``。
        """
        self.state_changed.emit(AIState.EXECUTING_TOOL)
        emitted = []
        for idx in sorted(tool_calls_buffer):
            tc = tool_calls_buffer[idx]
            try:
                args = json.loads(tc["arguments"]) if tc["arguments"] else {}
            except (json.JSONDecodeError, TypeError):
                args = {}
            call_id = tc.get("id") or f"call_{uuid.uuid4().hex[:16]}"
            self.tool_call_received.emit(tc["name"], args, call_id)
            emitted.append({"id": call_id, "name": tc["name"], "args": args})
        return emitted
