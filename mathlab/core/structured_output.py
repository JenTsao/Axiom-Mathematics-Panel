"""结构化（JSON）模型输出的提取与修复。

LLM 被要求“只输出 JSON”时仍可能带上 Markdown 围栏、前后寒暄、尾随逗号或
智能引号。本模块把这些常见偏差统一修掉，供课堂生成器与测验判分共用。

注意：这里只做**文本层面**的修复，绝不使用 ``eval`` / ``literal_eval``。
"""

import json
import re
from typing import Any, Dict, Optional

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")
_SMART_QUOTE_RE = re.compile(r"[“”]")
_SMART_SINGLE_QUOTE_RE = re.compile(r"[‘’]")
_JS_COMMENT_RE = re.compile(r"^\s*//.*$", re.MULTILINE)


def repair_json_text(text: str) -> str:
    """对 JSON 文本做安全的文本修复（围栏、注释、智能引号、尾随逗号）。

    Args:
        text: 模型原始输出。

    Returns:
        修复后的文本；输入不是字符串时返回空字符串。
    """
    if not isinstance(text, str):
        return ""
    candidate = text.strip()

    fenced = _FENCE_RE.findall(candidate)
    if fenced:
        candidate = fenced[0].strip()

    candidate = _JS_COMMENT_RE.sub("", candidate)
    candidate = _SMART_QUOTE_RE.sub('"', candidate)
    candidate = _SMART_SINGLE_QUOTE_RE.sub("'", candidate)
    candidate = _TRAILING_COMMA_RE.sub(r"\1", candidate)
    return candidate.strip()


def extract_json_object(text: str) -> Dict[str, Any]:
    """从模型输出中提取第一个可解析的 JSON 对象。

    依次尝试：整体解析、围栏内容、从每个 ``{`` 起用 ``raw_decode`` 解析；
    以上都失败时先做文本修复再重复一遍。

    Args:
        text: 模型原始输出。

    Returns:
        解析出的字典。

    Raises:
        ValueError: 找不到可解析的 JSON 对象，或解析结果不是对象。
    """
    for candidate in (text if isinstance(text, str) else "", repair_json_text(text)):
        if not candidate:
            continue
        parsed = _try_loads(candidate)
        if parsed is not None:
            return parsed
        parsed = _try_raw_decode(candidate)
        if parsed is not None:
            return parsed
    raise ValueError("no JSON object found in model output")


def _try_loads(candidate: str) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(candidate)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _try_raw_decode(candidate: str) -> Optional[Dict[str, Any]]:
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", candidate):
        try:
            data, _end = decoder.raw_decode(candidate, match.start())
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict) and data:
            return data
    return None
