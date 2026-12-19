"""测验引擎：统一题目 schema、确定性判分、AI 判分与学生画像回写。

题型
----
``single``（单选）/ ``multiple``（多选）/ ``fill_blank``（填空：数值容差与公式等价）/
``short_answer``（简答：交给 AI 判分）。旧工具 ``generate_math_quiz`` 的
``multiple_choice`` / ``fill_in_blank`` 等写法由 ``normalize_question`` 自动映射。

判分约定
--------
* 选择题与填空题先走确定性判分（选项集合比较、文本规范化、数值容差、
  SymPy 公式等价）；公式一律经 ``expression_guard.safe_sympify`` 解析。
* 简答题在 ``grade()`` 中返回 ``needs_ai``，由调用方在后台线程调用
  ``grade_with_ai()``，结果为正确 / 部分正确 / 错误 加错因与提示。
* 所有判分结果都是普通字典，可经 ``record_result()`` 写回 ``StudentModel``。
"""

import json
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set

from mathlab.core.expression_guard import default_transformations, safe_parse_expr
from mathlab.core.structured_output import extract_json_object
from mathlab.utils.i18n_manager import t
from mathlab.utils.logger import get_logger

logger = get_logger(__name__)

QUESTION_TYPES = ("single", "multiple", "fill_blank", "short_answer")
CHOICE_TYPES = ("single", "multiple")
DEFAULT_TOLERANCE = 1e-6
_MAX_FORMULA_CHARS = 200
_MAX_OPTIONS = 8

# 旧工具与常见题型写法，统一映射到标准题型
TYPE_ALIASES = {
    "multiple_choice": "single",
    "single": "single",
    "single_choice": "single",
    "choice": "single",
    "multiple": "multiple",
    "multiple_select": "multiple",
    "multi_choice": "multiple",
    "multi_select": "multiple",
    "fill_in_blank": "fill_blank",
    "fill_blank": "fill_blank",
    "blank": "fill_blank",
    "short_answer": "short_answer",
    "short-answer": "short_answer",
    "essay": "short_answer",
}

_LETTER_RE = re.compile(r"^([A-Za-z])\s*[.、．)）:：]?\s*(.*)$")
_NUMBER_PREFIX_RE = re.compile(r"^(\d+)\s*[.、．)）:：]\s*(.*)$")
_MULTI_SPLIT_RE = re.compile(r"[,，;；、\s]+")
_MATH_CLEANUP_RE = re.compile(r"[\$]|\\left|\\right|\\displaystyle")
_ANSWER_TRANSFORMATIONS: Optional[tuple] = None


# ======================================================================
# 题目 schema
# ======================================================================
def normalize_question(raw: Any, index: int = 0) -> Optional[Dict[str, Any]]:
    """把工具参数、课堂场景或工程文件里的题目统一成标准形状。

    Args:
        raw: 原始题目数据。
        index: 题目序号，用于在缺少 ``id`` 时生成 ``q{index+1}``。

    Returns:
        标准题目字典；题型未知或缺少题干时返回 ``None``。
    """
    if not isinstance(raw, dict):
        return None

    raw_type = str(raw.get("type") or raw.get("question_type") or "").strip().lower()
    question_type = TYPE_ALIASES.get(raw_type)
    stem = raw.get("question") or raw.get("question_text")
    if question_type is None or not isinstance(stem, str) or not stem.strip():
        return None

    question_id = raw.get("id")
    raw_options = raw.get("options")
    options = (
        [str(option).strip() for option in raw_options if str(option).strip()] if isinstance(raw_options, list) else []
    )
    answer = raw.get("answer", raw.get("correct_answer", ""))
    # 未显式给出时为 None，由 QuizEngine 的容差兜底
    tolerance = raw.get("tolerance")

    return {
        "id": question_id if isinstance(question_id, str) and question_id else f"q{index + 1}",
        "type": question_type,
        "knowledge_point": str(raw.get("knowledge_point") or ""),
        "question": stem.strip(),
        "options": options,
        "answer": answer,
        "explanation": str(raw.get("explanation") or ""),
        "cognitive_level": str(raw.get("cognitive_level") or "理解"),
        "tolerance": tolerance if isinstance(tolerance, (int, float)) and not isinstance(tolerance, bool) else None,
    }


def validate_question(question: Dict[str, Any]) -> List[str]:
    """校验题目是否完整，返回错误列表（空列表表示通过）。"""
    errors: List[str] = []
    question_type = question.get("type")
    if question_type not in QUESTION_TYPES:
        errors.append(f"未知题型：{question_type}")
        return errors
    if not str(question.get("question") or "").strip():
        errors.append("缺少题干")

    options = question.get("options") or []
    answer = question.get("answer")
    if question_type in CHOICE_TYPES:
        if not 2 <= len(options) <= _MAX_OPTIONS:
            errors.append(f"选择题需要 2 到 {_MAX_OPTIONS} 个选项，当前 {len(options)} 个")
        resolved = _resolve_option_set(answer, options)
        if not resolved:
            errors.append("标准答案无法对应到选项")
        if question_type == "single" and resolved and len(resolved) != 1:
            errors.append("单选题的标准答案只能有一个选项")
    elif question_type == "fill_blank" and isinstance(answer, (list, tuple)):
        if not answer or any(not str(item or "").strip() for item in answer):
            errors.append("缺少标准答案")
    elif isinstance(answer, (list, tuple)) or not str(answer or "").strip():
        errors.append("缺少标准答案")
    return errors


def normalize_quiz(raw: Any) -> Dict[str, Any]:
    """把任意测验数据统一成 ``{"questions": [...]}``。

    接受三种输入：单题字典（如 ``generate_math_quiz`` 的参数）、题目列表、
    含 ``questions`` 的字典（课堂 ``quiz`` 场景的 ``content``）。无效题目被跳过。

    Args:
        raw: 原始测验数据。

    Returns:
        含 ``questions`` 列表的字典；无效题目已被丢弃。
    """
    if isinstance(raw, dict) and isinstance(raw.get("questions"), list):
        items: List[Any] = raw["questions"]
    elif isinstance(raw, dict):
        items = [raw]
    elif isinstance(raw, list):
        items = raw
    else:
        items = []
    questions = [q for q in (normalize_question(item, i) for i, item in enumerate(items)) if q]
    return {"questions": questions}


# ======================================================================
# 答案解析与比较
# ======================================================================
def _normalize_text(value: Any) -> str:
    """NFKC 规范化（全角转半角）、去空白、转小写。"""
    text = unicodedata.normalize("NFKC", str(value)).strip().lower()
    return re.sub(r"\s+", "", text)


def _strip_option_prefix(text: str) -> str:
    """去掉选项文本自带的 ``A.`` / ``1)`` 前缀。"""
    stripped = text.strip()
    letter = _LETTER_RE.match(stripped)
    if letter and letter.group(2).strip():
        return letter.group(2).strip()
    number = _NUMBER_PREFIX_RE.match(stripped)
    if number and number.group(2).strip():
        return number.group(2).strip()
    return stripped


def _resolve_option(answer: Any, options: List[str]) -> Optional[int]:
    """把答案（序号 / 字母 / 选项文本）解析成选项下标；无法确定返回 ``None``。"""
    if isinstance(answer, bool):
        return None
    if isinstance(answer, int):
        return answer if 0 <= answer < len(options) else None
    if not isinstance(answer, str) or not answer.strip():
        return None

    text = unicodedata.normalize("NFKC", answer.strip())
    if len(text) == 1 and text.isascii() and text.isalpha():
        index = ord(text.upper()) - ord("A")
        return index if 0 <= index < len(options) else None

    normalized = _normalize_text(text)
    normalized_body = _normalize_text(_strip_option_prefix(text))
    for index, option in enumerate(options):
        candidates = {_normalize_text(option), _normalize_text(_strip_option_prefix(option))}
        if normalized in candidates or normalized_body in candidates:
            return index
    return None


def _resolve_option_set(answer: Any, options: List[str]) -> Optional[Set[int]]:
    """把答案解析成选项下标集合；任一项无法解析时返回 ``None``。

    字符串可以是 ``"A,C"``、``"A;C"``、``"AC"``，也可以是逗号分隔的选项文本。
    """
    if isinstance(answer, (list, tuple, set)):
        resolved = {_resolve_option(item, options) for item in answer}
    elif isinstance(answer, str):
        text = unicodedata.normalize("NFKC", answer.strip())
        if not text:
            return set()
        parts = [part for part in _MULTI_SPLIT_RE.split(text) if part]
        if len(parts) == 1 and len(parts[0]) > 1 and parts[0].isascii() and parts[0].isalpha():
            # 形如 "AC" 的连写字母：拆成单个选项字母
            parts = list(parts[0].upper())
        resolved = {_resolve_option(part, options) for part in parts}
    else:
        return None
    if None in resolved:
        return None
    return resolved


def _answer_transformations() -> tuple:
    """解析学生答案所用的变换链：在安全闸门默认链上追加隐式乘法（``2x`` 这类写法）。"""
    global _ANSWER_TRANSFORMATIONS
    if _ANSWER_TRANSFORMATIONS is None:
        from sympy.parsing.sympy_parser import implicit_multiplication_application

        _ANSWER_TRANSFORMATIONS = tuple(default_transformations()) + (implicit_multiplication_application,)
    return _ANSWER_TRANSFORMATIONS


def _to_sympy(value: Any) -> Optional[Any]:
    """把答案文本安全地解析成 SymPy 对象；不是公式或被安全闸门拒绝时返回 ``None``。

    解析一律经 ``expression_guard.safe_parse_expr``（字符串闸门 + 受限命名空间 +
    结果类型校验），只是额外允许 ``2x`` 这种数学书写。
    """
    if isinstance(value, bool) or value is None:
        return None
    raw = str(value).strip()
    if not raw or len(raw) > _MAX_FORMULA_CHARS:
        return None
    cleaned = _MATH_CLEANUP_RE.sub("", raw).replace("×", "*").replace("÷", "/").replace("π", "pi")
    if not cleaned:
        return None
    try:
        return safe_parse_expr(cleaned, local_dict={}, transformations=_answer_transformations())
    except (ValueError, SyntaxError, TypeError, RecursionError):
        return None


def _numbers_equal(left: Any, right: Any, tolerance: float) -> bool:
    """按相对容差比较两个数；无法求数值时视为不相等。"""
    try:
        import sympy as sp

        left_value, right_value = float(sp.N(left)), float(sp.N(right))
    except (TypeError, ValueError, OverflowError):
        return False
    scale = max(1.0, abs(left_value), abs(right_value))
    return abs(left_value - right_value) <= tolerance * scale


def _formulas_equivalent(left: Any, right: Any) -> bool:
    """判断两个 SymPy 表达式是否等价：先化简差值，再退回 ``equals``。"""
    try:
        import sympy as sp

        if sp.simplify(left - right) == 0:
            return True
        return bool(left.equals(right))
    except (TypeError, ValueError, RecursionError, NotImplementedError):
        return False


def _compare_fill_blank(expected: Any, actual: Any, tolerance: float) -> bool:
    """填空题比较：文本规范化、数值容差、公式等价，依次尝试。"""
    if _normalize_text(expected) == _normalize_text(actual):
        return True
    left, right = _to_sympy(expected), _to_sympy(actual)
    if left is None or right is None:
        return False
    if getattr(left, "is_number", False) and getattr(right, "is_number", False):
        return _numbers_equal(left, right, tolerance)
    return _formulas_equivalent(left, right)


# ======================================================================
# 判分结果
# ======================================================================
def _result(
    correct: Optional[bool],
    reason_key: str,
    method: str,
    hint: str = "",
    partial: bool = False,
) -> Dict[str, Any]:
    """构造统一的判分结果字典。"""
    if correct is True:
        score = 1.0
    elif partial:
        score = 0.5
    else:
        score = 0.0
    return {
        "correct": correct,
        "partial": partial,
        "score": score,
        "method": method,
        "reason": t(f"quiz.{reason_key}"),
        "hint": hint,
    }


def _expected_text(question: Dict[str, Any]) -> str:
    """标准答案的可读形式；选择题展开成 ``B. 选项文本``。"""
    answer = question.get("answer")
    options = question.get("options") or []
    if question.get("type") in CHOICE_TYPES and options:
        indices = _resolve_option_set(answer, options) or set()
        return "、".join(f"{chr(65 + index)}. {options[index]}" for index in sorted(indices))
    if isinstance(answer, (list, tuple, set)):
        return "、".join(str(item) for item in answer)
    return str(answer or "")


_FALLBACK_GRADING_SYSTEM = (
    "你是严谨的数学阅卷老师。请判断学生答案是否正确，只输出 JSON 对象："
    '{"verdict": "correct|partial|wrong", "reason": "错因或判分依据", "hint": "给学生的下一步提示"}。'
)


class QuizEngine:
    """测验判分引擎：确定性判分、AI 判分与学生画像回写。"""

    GRADING_SLOT = "grading"

    def __init__(self, ai_manager=None, student_model=None, tolerance: float = DEFAULT_TOLERANCE):
        self.ai_manager = ai_manager
        self.student_model = student_model
        self.tolerance = tolerance if isinstance(tolerance, (int, float)) and tolerance >= 0 else DEFAULT_TOLERANCE

    # ------------------------------------------------------------------
    # 判分
    # ------------------------------------------------------------------
    def grade(self, question: Dict[str, Any], user_answer: Any) -> Dict[str, Any]:
        """对一道题做确定性判分。

        Args:
            question: ``normalize_question`` 产出的标准题目。
            user_answer: 学生作答；选择题可传字母、选项文本或其列表，填空题传字符串。

        Returns:
            判分结果字典。简答题返回 ``method="needs_ai"`` 且 ``correct=None``，
            需要调用方在后台线程执行 ``grade_with_ai()``。
        """
        errors = validate_question(question)
        if errors:
            return {
                "correct": None,
                "partial": False,
                "score": 0.0,
                "method": "invalid",
                "reason": t("quiz.invalid_question") + "：" + "；".join(errors),
                "hint": "",
            }

        question_type = question["type"]
        options = question.get("options") or []
        if question_type == "single":
            return self._grade_single(question, user_answer, options)
        if question_type == "multiple":
            return self._grade_multiple(question, user_answer, options)
        if question_type == "fill_blank":
            return self._grade_fill_blank(question, user_answer)
        return _result(None, "needs_ai_grading", "needs_ai")

    def _grade_single(self, question: Dict[str, Any], user_answer: Any, options: List[str]) -> Dict[str, Any]:
        expected = _resolve_option(question.get("answer"), options)
        actual = _resolve_option(user_answer, options)
        if actual is None:
            return _result(
                False,
                "answer_unrecognized",
                "deterministic",
                t("quiz.correct_answer_is", answer=_expected_text(question)),
            )
        if expected is not None and actual == expected:
            return _result(True, "answer_correct", "deterministic")
        return _result(False, "answer_wrong", "deterministic", question.get("explanation", ""))

    def _grade_multiple(self, question: Dict[str, Any], user_answer: Any, options: List[str]) -> Dict[str, Any]:
        expected = _resolve_option_set(question.get("answer"), options)
        actual = _resolve_option_set(user_answer, options)
        if expected is None:
            return _result(False, "invalid_question", "deterministic")
        if actual is None:
            return _result(
                False,
                "answer_unrecognized",
                "deterministic",
                t("quiz.correct_answer_is", answer=_expected_text(question)),
            )
        if actual == expected:
            return _result(True, "answer_correct", "deterministic")
        if actual and actual < expected:
            return _result(False, "partial_correct", "deterministic", question.get("explanation", ""), partial=True)
        return _result(False, "answer_wrong", "deterministic", question.get("explanation", ""))

    def _grade_fill_blank(self, question: Dict[str, Any], user_answer: Any) -> Dict[str, Any]:
        expected = question.get("answer")
        candidates = [expected] if not isinstance(expected, (list, tuple)) else list(expected)
        tolerance = question.get("tolerance")
        tolerance = self.tolerance if tolerance is None else tolerance
        if any(_compare_fill_blank(candidate, user_answer, tolerance) for candidate in candidates):
            return _result(True, "answer_correct", "deterministic")
        return _result(False, "answer_wrong", "deterministic", question.get("explanation", ""))

    # ------------------------------------------------------------------
    # AI 判分
    # ------------------------------------------------------------------
    def grade_with_ai(self, question: Dict[str, Any], user_answer: Any) -> Dict[str, Any]:
        """用 ``grading`` 槽位的模型给简答题判分（同步调用，须在后台线程执行）。

        Returns:
            判分结果字典；AI 不可用或输出无法解析时 ``correct=None`` 且 ``method="ai_unavailable"``。
        """
        from mathlab.core.prompt_manager import prompt_manager

        if self.ai_manager is None or not getattr(self.ai_manager, "client", None):
            return _result(None, "ai_unavailable", "ai_unavailable")

        system_prompt = prompt_manager.get_system("quiz_grading") or _FALLBACK_GRADING_SYSTEM
        payload = {
            "knowledge_point": question.get("knowledge_point", ""),
            "question": question.get("question", ""),
            "reference_answer": _expected_text(question),
            "student_answer": (
                user_answer if isinstance(user_answer, str) else json.dumps(user_answer, ensure_ascii=False)
            ),
        }
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ]
        try:
            text = self.ai_manager.complete(messages, temperature=0.0, slot=self.GRADING_SLOT)
            data = extract_json_object(text)
        except Exception as exc:  # noqa: BLE001 - 判分失败要降级为“无法判定”，不能让答题流程崩溃
            logger.error("AI 判分失败: %s", exc, exc_info=True)
            return _result(None, "ai_unavailable", "ai_unavailable")

        verdict = str(data.get("verdict") or "").strip().lower()
        hint = str(data.get("hint") or "")
        reason = str(data.get("reason") or "")
        if verdict in ("correct", "正确"):
            return {
                "correct": True,
                "partial": False,
                "score": 1.0,
                "method": "ai",
                "reason": reason or t("quiz.ai_correct"),
                "hint": hint,
            }
        if verdict in ("partial", "部分正确"):
            return {
                "correct": False,
                "partial": True,
                "score": 0.5,
                "method": "ai",
                "reason": reason or t("quiz.ai_partial"),
                "hint": hint,
            }
        if verdict in ("wrong", "错误"):
            return {
                "correct": False,
                "partial": False,
                "score": 0.0,
                "method": "ai",
                "reason": reason or t("quiz.ai_wrong"),
                "hint": hint,
            }
        logger.warning("AI 判分结果无法识别: verdict=%r", verdict)
        return _result(None, "ai_unavailable", "ai_unavailable")

    # ------------------------------------------------------------------
    # 学生画像回写
    # ------------------------------------------------------------------
    def record_result(self, question: Dict[str, Any], grade_result: Dict[str, Any], student_model=None) -> bool:
        """把判分结果写入 ``StudentModel``（掌握度、认知层级、参与度）。

        Returns:
            是否已写入；题目无法判定（``correct=None``）或没有学生模型时返回 ``False``。
        """
        student = student_model if student_model is not None else self.student_model
        correct = grade_result.get("correct")
        if student is None or correct is None:
            return False

        from mathlab.core.student_model import CognitiveLevel, InteractionType

        interaction_type = InteractionType.ANSWER_CORRECT if correct else InteractionType.ANSWER_WRONG
        demand = CognitiveLevel.from_string(str(question.get("cognitive_level") or "理解"))
        try:
            student.record_interaction(
                interaction_type=interaction_type,
                knowledge_point=question.get("knowledge_point", ""),
                prompt_text=question.get("question", ""),
                success=bool(correct),
                cognitive_demand=demand,
            )
        except Exception as exc:  # noqa: BLE001 - 画像写入失败不影响的答题流程
            logger.error("写入学生画像失败: %s", exc, exc_info=True)
            return False
        return True

    @staticmethod
    def recent_success_rate(student_model, window: int = 5) -> Optional[float]:
        """统计最近 ``window`` 次答题的正确率；没有答题记录时返回 ``None``。"""
        if student_model is None:
            return None
        from mathlab.core.student_model import InteractionType

        quiz_types = {InteractionType.ANSWER_CORRECT.value, InteractionType.ANSWER_WRONG.value}
        records = [
            entry for entry in getattr(student_model, "interaction_history", []) if entry.get("type") in quiz_types
        ]
        if not records:
            return None
        recent = records[-window:]
        return sum(1 for entry in recent if entry.get("success")) / len(recent)

    def next_difficulty_hint(self, student_model=None) -> str:
        """根据近期答题正确率给出下一题的难度调整建议。"""
        student = student_model if student_model is not None else self.student_model
        success_rate = self.recent_success_rate(student)
        if success_rate is None:
            return t("quiz.difficulty_unknown")
        from mathlab.core.student_model import AdaptiveEngine

        return AdaptiveEngine(student).suggest_difficulty_adjustment(success_rate)
