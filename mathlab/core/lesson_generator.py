"""两阶段课堂生成器（P0-3）：大纲 → 场景，带 JSON 校验修复与教学质量门。

流程
----
1. ``generate_outline``：按主题、参考资料与学生画像生成 ``LessonOutline``，
   提示词注入 Bloom / ZPD / UDL 教学法约束（``PedagogicalPromptBuilder``）。
2. ``generate_scenes``：按大纲逐个生成场景内容，目前支持 ``explain`` /
   ``canvas`` / ``notebook`` / ``quiz`` 四类。每个场景先做 JSON schema 校验
   （失败自动修复一次），再过 ``TeachingQualityEvaluator`` 质量门（不通过时
   带反馈重试一次；结果记入场景的 ``qualityGate`` 字段，未通过也保留记录）。
3. ``generate``：串起两阶段，输出符合 ``data/project_schema.py`` 课堂段
   形状的字典（``normalize_lesson`` 归一化后不变）。

本模块不依赖 Qt（后台 Worker 在 ``core/async_workers.py``），模型调用通过
``AIManager.complete()`` 或注入的 ``llm`` 回调完成，便于单测使用 Mock。
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from mathlab.core.lesson_validators import (
    COGNITIVE_LEVELS,
    DEFAULT_COGNITIVE_LEVEL,
    MAX_SCENES,
    SUPPORTED_SCENE_TYPES,
    validate_lesson,
    validate_outline,
    validate_scene,
)
from mathlab.core.pedagogical_engine import (
    PedagogicalPromptBuilder,
    TeachingQualityEvaluator,
)
from mathlab.core.quiz_engine import normalize_quiz
from mathlab.core.structured_output import extract_json_object
from mathlab.utils.i18n_manager import t
from mathlab.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "COGNITIVE_LEVELS",
    "DEFAULT_LANGUAGE",
    "MAX_SCENES",
    "SUPPORTED_SCENE_TYPES",
    "LessonGenerationCancelled",
    "LessonGenerationError",
    "LessonGenerator",
    "LessonOutline",
    "scene_to_text",
    "validate_lesson",
    "validate_outline",
    "validate_scene",
]

DEFAULT_LANGUAGE = "zh-CN"

# 与 P0-6 的槽位名保持一致；未配置槽位时 AIManager 回退默认对话模型
OUTLINE_SLOT = "course.outline"
SCENE_SLOT = "course.content"

_FALLBACK_SYSTEMS = {
    "lesson_outline": (
        "你是数学教研员。只输出 JSON 对象，包含 title、language、goals，以及 scenes 数组"
        "（每项含 type / title / objective / estimatedSeconds / cognitiveLevel / knowledgePoint），"
        "type 只能是 explain、canvas、notebook、quiz。"
    ),
    "lesson_scene": "你是数学课堂内容设计师。只输出包含 type、title、objective、content 的 JSON 对象。",
    "lesson_repair": "你是 JSON 校验修复助手。只输出修正后的 JSON 对象。",
}


class LessonGenerationError(Exception):
    """课堂生成失败；字符串消息可直接展示给用户。"""


class LessonGenerationCancelled(Exception):
    """课堂生成被取消（由 ``cancel_event`` 触发）。"""


# ======================================================================
# 数据模型
# ======================================================================
@dataclass
class LessonOutline:
    """课堂大纲：标题、语言、目标与场景计划列表。"""

    title: str
    language: str = DEFAULT_LANGUAGE
    goals: List[str] = field(default_factory=list)
    scenes: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """导出为 JSON 友好的字典。"""
        return {
            "title": self.title,
            "language": self.language,
            "goals": list(self.goals),
            "scenes": [dict(plan) for plan in self.scenes],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LessonOutline":
        """从已通过 ``validate_outline`` 校验的字典构建大纲。"""
        scenes: List[Dict[str, Any]] = []
        for item in data.get("scenes", []):
            if not isinstance(item, dict):
                continue
            scenes.append(
                {
                    "type": item.get("type"),
                    "title": str(item.get("title") or "").strip(),
                    "objective": str(item.get("objective") or "").strip(),
                    "estimatedSeconds": _as_positive_int(item.get("estimatedSeconds"), 0),
                    "cognitiveLevel": _normalize_cognitive_level(item.get("cognitiveLevel")),
                    "knowledgePoint": str(item.get("knowledgePoint") or "").strip(),
                }
            )
        goals = [goal.strip() for goal in data.get("goals", []) if isinstance(goal, str) and goal.strip()]
        language = data.get("language")
        return cls(
            title=str(data.get("title") or "").strip(),
            language=language.strip() if isinstance(language, str) and language.strip() else DEFAULT_LANGUAGE,
            goals=goals,
            scenes=scenes,
        )


def _as_positive_int(value: Any, default: int = 0) -> int:
    """接受正整数（排除 bool），其余回落为 ``default``。"""
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return default


_ENGLISH_COGNITIVE_LEVELS = {
    "remember": "记忆",
    "understand": "理解",
    "apply": "应用",
    "analyze": "分析",
    "evaluate": "评价",
    "create": "创造",
}


def _normalize_cognitive_level(value: Any) -> str:
    """把认知层级归一化为 Bloom 六级中文名；未知值回落为“理解”。"""
    if isinstance(value, str):
        text = value.strip()
        if text in COGNITIVE_LEVELS:
            return text
        mapped = _ENGLISH_COGNITIVE_LEVELS.get(text.lower())
        if mapped:
            return mapped
    return DEFAULT_COGNITIVE_LEVEL


# ======================================================================
# 场景内容工具
# ======================================================================
def scene_to_text(scene: Dict[str, Any]) -> str:
    """把场景内容转成纯文本，供 ``TeachingQualityEvaluator`` 评估与提示词复用。"""
    content = scene.get("content") if isinstance(scene.get("content"), dict) else {}
    parts = [str(scene.get("title") or ""), str(scene.get("objective") or "")]
    scene_type = scene.get("type")
    if scene_type == "explain":
        parts.append(str(content.get("markdown") or ""))
        parts.extend(str(item) for item in content.get("latex") or [])
    elif scene_type == "canvas":
        parts.append(str(content.get("markdown") or ""))
        commands = json.dumps(content.get("commands") or [], ensure_ascii=False)
        parts.append("画板几何作图命令：" + commands)
    elif scene_type == "notebook":
        for cell in content.get("cells") or []:
            if isinstance(cell, dict):
                parts.append(str(cell.get("content") or ""))
    elif scene_type == "quiz":
        for question in content.get("questions") or []:
            if not isinstance(question, dict):
                continue
            parts.append(str(question.get("question") or ""))
            parts.extend(str(option) for option in question.get("options") or [])
            parts.append(str(question.get("explanation") or ""))
    return "\n".join(part for part in parts if part)


def _normalize_content(scene_type: str, content: Any) -> Dict[str, Any]:
    """把模型输出的 content 收窄成各类场景的规范载荷。"""
    if not isinstance(content, dict):
        return {}
    if scene_type == "explain":
        latex = [item for item in content.get("latex") or [] if isinstance(item, str)]
        return {"markdown": str(content.get("markdown") or "").strip(), "latex": latex}
    if scene_type == "canvas":
        commands = [dict(cmd) for cmd in content.get("commands") or [] if isinstance(cmd, dict)]
        return {"markdown": str(content.get("markdown") or "").strip(), "commands": commands}
    if scene_type == "notebook":
        cells = [
            {"type": cell.get("type"), "content": str(cell.get("content") or "").strip()}
            for cell in content.get("cells") or []
            if isinstance(cell, dict)
        ]
        return {"cells": cells}
    if scene_type == "quiz":
        return {"questions": normalize_quiz({"questions": content.get("questions") or []})["questions"]}
    return dict(content)


def _format_materials(materials: Any, max_chars: int = 6000) -> str:
    """把参考资料（字符串 / 字符串列表 / 带 title 的字典列表）整理成提示词片段。"""
    if not materials:
        return "（无）"
    if isinstance(materials, str):
        text = materials.strip()
    elif isinstance(materials, (list, tuple)):
        parts: List[str] = []
        for item in materials:
            if isinstance(item, str):
                parts.append(item.strip())
            elif isinstance(item, dict):
                title = str(item.get("title") or item.get("materialId") or item.get("id") or "").strip()
                body = str(item.get("text") or item.get("content") or "").strip()
                parts.append(f"{title}：{body}" if title and body else title or body)
        text = "\n".join(part for part in parts if part)
    else:
        text = str(materials).strip()
    if not text:
        return "（无）"
    return text if len(text) <= max_chars else text[:max_chars] + "…"


def _collect_source_refs(materials: Any) -> List[Dict[str, str]]:
    """从参考资料中的字典项提取 ``sourceRefs``（字符串资料不产生引用）。"""
    refs: List[Dict[str, str]] = []
    if not isinstance(materials, list):
        return refs
    for index, item in enumerate(materials):
        if not isinstance(item, dict):
            continue
        material_id = str(item.get("materialId") or item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not material_id and not title:
            continue
        refs.append(
            {
                "materialId": material_id or f"material_{index + 1}",
                "chunkId": str(item.get("chunkId") or "").strip(),
                "title": title,
            }
        )
    return refs


def _describe_student(student: Any) -> str:
    """把学生画像摘要压成提示词片段；没有学生模型时给出通用学情说明。"""
    if student is None:
        return "暂无学情画像：按通用中学学情设计，认知层级由理解逐步过渡到应用。"
    try:
        summary = student.get_profile_summary()
        return json.dumps(summary, ensure_ascii=False, default=str)[:1500]
    except Exception:  # noqa: BLE001 - 画像摘要只是提示词加分项，失败不阻断生成
        return "已提供学生模型，但画像摘要不可用。"


# ======================================================================
# 生成器
# ======================================================================
class LessonGenerator:
    """两阶段课堂生成器：先出大纲，再逐场景生成内容并过质量门。"""

    def __init__(
        self,
        ai_manager: Any = None,
        student_model: Any = None,
        evaluator: Any = None,
        *,
        llm: Optional[Callable[..., str]] = None,
        language: str = DEFAULT_LANGUAGE,
        skills: Optional[List[str]] = None,
        student_profile_ref: str = "default",
    ):
        """初始化生成器。

        Args:
            ai_manager: 提供 ``complete(messages, temperature=..., slot=...)`` 的对象。
            student_model: 可选 ``StudentModel``，用于注入 ZPD / UDL 个性化约束。
            evaluator: 可选 ``TeachingQualityEvaluator``；缺省按学生模型新建。
            llm: 可选回调 ``llm(messages, temperature=..., slot=...) -> str``，优先于 ``ai_manager``。
            language: 课堂默认语言。
            skills: 写入课堂 ``skills`` 字段的技能标识。
            student_profile_ref: 写入课堂 ``studentProfileRef`` 的画像引用。
        """
        self.ai_manager = ai_manager
        self.student_model = student_model
        self.evaluator = evaluator
        self.llm = llm
        self.language = language or DEFAULT_LANGUAGE
        self.skills = list(skills) if skills else []
        self.student_profile_ref = student_profile_ref or "default"

    # ------------------------------------------------------------------
    # 公共入口
    # ------------------------------------------------------------------
    def generate_with_repair(
        self,
        messages: List[Dict[str, str]],
        validator: Callable[[Any], List[str]],
        *,
        slot: str = OUTLINE_SLOT,
        temperature: float = 0.4,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        """调用模型并解析 JSON；解析或校验失败时带错误反馈自动修复一次。

        Args:
            messages: OpenAI 格式的消息列表。
            validator: 校验函数，返回错误列表（空列表表示通过）。
            slot: 模型槽位名。
            temperature: 采样温度。
            cancel_event: 可选的取消标志。

        Returns:
            通过校验的 JSON 对象。

        Raises:
            LessonGenerationError: 一次修复后仍无法通过校验。
            LessonGenerationCancelled: 取消标志已置位。
        """
        raw_text = self._call_llm(messages, temperature=temperature, slot=slot, cancel_event=cancel_event)
        data, errors = self._parse_and_validate(raw_text, validator)
        if not errors:
            return data

        repair_user = self._build_repair_user(errors, raw_text)
        repair_messages = list(messages) + [
            {"role": "assistant", "content": raw_text},
            {"role": "user", "content": repair_user},
        ]
        repaired_text = self._call_llm(repair_messages, temperature=0.2, slot=slot, cancel_event=cancel_event)
        data, errors = self._parse_and_validate(repaired_text, validator)
        if errors:
            raise LessonGenerationError(t("lesson.error.repair_failed", errors="；".join(errors[:5])))
        return data

    def generate_outline(
        self,
        topic: str,
        materials: Any = None,
        student_model: Any = None,
        *,
        cancel_event: Optional[threading.Event] = None,
    ) -> LessonOutline:
        """生成课堂大纲，并注入 Bloom / ZPD / UDL 教学法约束。

        Args:
            topic: 课堂主题。
            materials: 参考资料（字符串 / 列表 / 带 title 的字典列表）。
            student_model: 可选学生模型；缺省用构造时传入的那个。
            cancel_event: 可选的取消标志。

        Returns:
            ``LessonOutline``。

        Raises:
            LessonGenerationError: 主题为空、模型不可用或输出两次校验均失败。
        """
        topic_text = (topic or "").strip()
        if not topic_text:
            raise LessonGenerationError(t("lesson.error.empty_topic"))
        student = student_model if student_model is not None else self.student_model
        constraints = PedagogicalPromptBuilder(student).build_lesson_constraint()
        messages = [
            {"role": "system", "content": self._get_system("lesson_outline")},
            {
                "role": "user",
                "content": self._build_user(
                    "lesson_outline",
                    topic=topic_text,
                    materials=_format_materials(materials),
                    student_context=_describe_student(student),
                    pedagogical_constraints=constraints,
                    language=self.language,
                ),
            },
        ]
        data = self.generate_with_repair(
            messages,
            validate_outline,
            slot=OUTLINE_SLOT,
            temperature=0.4,
            cancel_event=cancel_event,
        )
        return LessonOutline.from_dict(data)

    def generate_scenes(
        self,
        outline: LessonOutline,
        materials: Any = None,
        *,
        on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[Dict[str, Any]]:
        """按大纲逐个生成场景内容并过质量门。

        Args:
            outline: 已通过校验的课堂大纲。
            materials: 参考资料。
            on_progress: 进度回调，参数为进度字典。
            cancel_event: 可选的取消标志。

        Returns:
            规范化的场景字典列表。
        """
        total = len(outline.scenes)
        outline_summary = "；".join(
            f"{index + 1}. [{plan.get('type')}] {plan.get('title', '')}" for index, plan in enumerate(outline.scenes)
        )
        materials_text = _format_materials(materials)
        scenes: List[Dict[str, Any]] = []
        for index, plan in enumerate(outline.scenes):
            self._check_cancel(cancel_event)
            percent = 10 + int(75 * index / max(1, total))
            self._emit_progress(
                on_progress,
                "scene",
                index + 1,
                total,
                percent,
                t("lesson.progress.scene", current=index + 1, total=total),
            )
            scenes.append(self._generate_scene(plan, outline, outline_summary, materials_text, index, cancel_event))
        return scenes

    def generate(
        self,
        topic: str,
        materials: Any = None,
        on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        """执行两阶段生成，返回符合课堂段 schema 的 lesson 字典。

        Args:
            topic: 课堂主题。
            materials: 参考资料。
            on_progress: 进度回调（大纲、场景 i/n、校验、完成）。
            cancel_event: 可选的取消标志。

        Returns:
            lesson 字典（含 id / title / language / goals / studentProfileRef /
            sourceRefs / skills / scenes）。

        Raises:
            LessonGenerationError: 输入无效、模型不可用或最终校验失败。
            LessonGenerationCancelled: 生成被取消。
        """
        topic_text = (topic or "").strip()
        if not topic_text:
            raise LessonGenerationError(t("lesson.error.empty_topic"))
        if self.ai_manager is None and self.llm is None:
            raise LessonGenerationError(t("lesson.error.no_ai"))
        self._check_cancel(cancel_event)

        self._emit_progress(on_progress, "outline", 0, 0, 5, t("lesson.progress.outline"))
        outline = self.generate_outline(topic_text, materials, self.student_model, cancel_event=cancel_event)
        self._check_cancel(cancel_event)

        scenes = self.generate_scenes(outline, materials, on_progress=on_progress, cancel_event=cancel_event)
        self._check_cancel(cancel_event)
        self._emit_progress(on_progress, "validate", len(scenes), len(scenes), 92, t("lesson.progress.validate"))

        lesson: Dict[str, Any] = {
            "id": f"lesson_{uuid.uuid4().hex[:8]}",
            "title": outline.title or topic_text,
            "language": outline.language or self.language,
            "goals": list(outline.goals),
            "studentProfileRef": self.student_profile_ref,
            "sourceRefs": _collect_source_refs(materials),
            "skills": list(self.skills),
            "scenes": scenes,
        }
        errors = validate_lesson(lesson)
        if errors:
            raise LessonGenerationError(t("lesson.error.invalid_lesson", errors="；".join(errors[:5])))
        self._emit_progress(on_progress, "complete", len(scenes), len(scenes), 100, t("lesson.progress.complete"))
        return lesson

    # ------------------------------------------------------------------
    # 场景内部流程
    # ------------------------------------------------------------------
    def _generate_scene(
        self,
        plan: Dict[str, Any],
        outline: LessonOutline,
        outline_summary: str,
        materials_text: str,
        index: int,
        cancel_event: Optional[threading.Event],
    ) -> Dict[str, Any]:
        """生成单个场景：模型调用（可修复一次）→ 质量门（可反馈重试一次）。"""
        plan_payload = {
            "type": plan.get("type", "explain"),
            "title": plan.get("title", ""),
            "objective": plan.get("objective", ""),
            "estimatedSeconds": plan.get("estimatedSeconds", 0),
            "cognitiveLevel": _normalize_cognitive_level(plan.get("cognitiveLevel")),
            "knowledgePoint": plan.get("knowledgePoint", ""),
        }
        messages = [
            {"role": "system", "content": self._get_system("lesson_scene")},
            {
                "role": "user",
                "content": self._build_user(
                    "lesson_scene",
                    lesson_title=outline.title,
                    goals="；".join(outline.goals),
                    outline_summary=outline_summary,
                    scene_plan=json.dumps(plan_payload, ensure_ascii=False),
                    materials=materials_text,
                    language=outline.language or self.language,
                ),
            },
        ]
        expected_type = plan_payload["type"]

        def validator(raw: Any) -> List[str]:
            errors = validate_scene(raw)
            if not errors and isinstance(raw, dict) and raw.get("type") != expected_type:
                errors.append(f"场景类型应为 {expected_type}，实际为 {raw.get('type')}")
            return errors

        generated = self.generate_with_repair(
            messages,
            validator,
            slot=SCENE_SLOT,
            temperature=0.5,
            cancel_event=cancel_event,
        )
        scene = self._build_scene(plan_payload, generated, index)
        return self._apply_quality_gate(scene, messages, outline, cancel_event, plan_payload, index)

    @staticmethod
    def _build_scene(plan: Dict[str, Any], generated: Dict[str, Any], index: int) -> Dict[str, Any]:
        """把模型输出收窄成规范场景字典。"""
        scene_type = plan.get("type", "explain")
        content = _normalize_content(scene_type, generated.get("content") or {})
        raw_actions = generated.get("actions")
        actions = (
            [action for action in raw_actions if isinstance(action, dict)] if isinstance(raw_actions, list) else []
        )
        seconds = _as_positive_int(
            generated.get("estimatedSeconds"),
            _as_positive_int(plan.get("estimatedSeconds"), 0),
        )
        return {
            "id": f"scene_{index + 1}",
            "type": scene_type,
            "title": str(generated.get("title") or plan.get("title") or "").strip(),
            "objective": str(generated.get("objective") or plan.get("objective") or "").strip(),
            "estimatedSeconds": seconds,
            "cognitiveLevel": _normalize_cognitive_level(plan.get("cognitiveLevel")),
            "knowledgePoint": str(plan.get("knowledgePoint") or ""),
            "content": content,
            "actions": actions,
        }

    def _evaluate_scene(
        self,
        scene: Dict[str, Any],
        outline: LessonOutline,
        evaluator: TeachingQualityEvaluator,
    ) -> Dict[str, Any]:
        """用 ``TeachingQualityEvaluator`` 评估场景并汇总结果。"""
        steps = [
            {"cognitive_level": _normalize_cognitive_level(plan.get("cognitiveLevel")), "title": plan.get("title", "")}
            for plan in outline.scenes
        ]
        reports = evaluator.evaluate(scene_to_text(scene), outline.title, plan={"steps": steps})
        overall = float(evaluator.get_overall_score(reports))
        # 以评估器各维度的 passed（score >= pass_threshold）同时达标为通过；
        # 只看加权总分会让“内容理解几乎为零、其余维度满分”的场景蒙混过关。
        passed = all(bool(report.passed) for report in reports.values())
        issues = [issue for report in reports.values() for issue in report.issues]
        return {
            "score": round(overall, 2),
            "passed": passed,
            "issues": issues,
            "feedback": evaluator.build_improvement_feedback(reports),
        }

    def _apply_quality_gate(
        self,
        scene: Dict[str, Any],
        messages: List[Dict[str, str]],
        outline: LessonOutline,
        cancel_event: Optional[threading.Event],
        plan: Dict[str, Any],
        index: int,
    ) -> Dict[str, Any]:
        """质量门：不通过时带评估反馈重试一次，并把结果记到 ``qualityGate``。"""
        evaluator = self.evaluator if self.evaluator is not None else TeachingQualityEvaluator(self.student_model)
        evaluation = self._evaluate_scene(scene, outline, evaluator)
        if evaluation["passed"]:
            scene["qualityGate"] = {"passed": True, "score": evaluation["score"], "attempts": 1, "issues": []}
            return scene

        self._check_cancel(cancel_event)
        previous = json.dumps(
            {
                "type": scene["type"],
                "title": scene["title"],
                "objective": scene["objective"],
                "content": scene["content"],
            },
            ensure_ascii=False,
        )
        repair_user = self._build_repair_user(evaluation["feedback"] or evaluation["issues"], previous)
        retry_messages = list(messages) + [
            {"role": "assistant", "content": previous},
            {"role": "user", "content": repair_user},
        ]
        repaired_text = self._call_llm(retry_messages, temperature=0.4, slot=SCENE_SLOT, cancel_event=cancel_event)
        candidate, errors = self._parse_and_validate(repaired_text, validate_scene)
        if errors or not isinstance(candidate, dict) or candidate.get("type") != scene["type"]:
            issues = list(evaluation["issues"]) + ["质量门重试输出未通过校验，保留第一次生成的场景"]
            scene["qualityGate"] = {"passed": False, "score": evaluation["score"], "attempts": 2, "issues": issues}
            return scene

        retried = self._build_scene(plan, candidate, index)
        retry_evaluation = self._evaluate_scene(retried, outline, evaluator)
        retried["qualityGate"] = {
            "passed": retry_evaluation["passed"],
            "score": retry_evaluation["score"],
            "attempts": 2,
            "issues": [] if retry_evaluation["passed"] else retry_evaluation["issues"],
        }
        return retried

    # ------------------------------------------------------------------
    # 模型调用与提示词
    # ------------------------------------------------------------------
    def _call_llm(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float,
        slot: str,
        cancel_event: Optional[threading.Event] = None,
    ) -> str:
        """调用模型并返回原始文本；异常统一转成可读的 ``LessonGenerationError``。"""
        self._check_cancel(cancel_event)
        if self.llm is not None:
            text = self.llm(messages, temperature=temperature, slot=slot)
        else:
            complete = getattr(self.ai_manager, "complete", None)
            if not callable(complete):
                raise LessonGenerationError(t("lesson.error.no_ai"))
            try:
                text = complete(messages, temperature=temperature, slot=slot)
            except LessonGenerationError:
                raise
            except Exception as exc:  # noqa: BLE001 - 统一转成可读错误交给 UI
                logger.error("课堂生成调用模型失败: %s", exc, exc_info=True)
                raise LessonGenerationError(t("lesson.error.llm_failed", error=str(exc))) from exc
        self._check_cancel(cancel_event)
        if not isinstance(text, str) or not text.strip():
            raise LessonGenerationError(t("lesson.error.empty_response"))
        return text

    @staticmethod
    def _parse_and_validate(text: str, validator: Callable[[Any], List[str]]) -> Tuple[Dict[str, Any], List[str]]:
        """解析 JSON 并执行校验，返回 ``(data, errors)``。"""
        try:
            data = extract_json_object(text)
        except ValueError:
            return {}, [f"输出不是合法的 JSON 对象：{str(text)[:120]}"]
        return data, validator(data)

    @staticmethod
    def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
        """取消标志已置位时抛出 ``LessonGenerationCancelled``。"""
        if cancel_event is not None and cancel_event.is_set():
            raise LessonGenerationCancelled(t("lesson.error.cancelled"))

    @staticmethod
    def _emit_progress(
        on_progress: Optional[Callable[[Dict[str, Any]], None]],
        stage: str,
        current: int,
        total: int,
        percent: int,
        message: str,
    ) -> None:
        """向调用方报告阶段进度；回调异常不影响生成。"""
        if on_progress is None:
            return
        payload = {
            "stage": stage,
            "current": current,
            "total": total,
            "percent": max(0, min(100, int(percent))),
            "message": message,
        }
        try:
            on_progress(payload)
        except Exception:  # noqa: BLE001 - 进度回调失败不应打断生成
            logger.debug("课堂生成进度回调异常", exc_info=True)

    @staticmethod
    def _get_system(scenario: str) -> str:
        """读取场景系统提示词；配置缺失时退回内置兜底。"""
        try:
            from mathlab.core.prompt_manager import prompt_manager

            system = prompt_manager.get_system(scenario)
        except Exception:  # noqa: BLE001 - 提示词配置异常不阻断生成
            system = ""
        return system or _FALLBACK_SYSTEMS.get(scenario, "")

    @staticmethod
    def _build_user(scenario: str, **kwargs: Any) -> str:
        """渲染场景用户提示词；模板缺失时用键值对兜底。"""
        try:
            from mathlab.core.prompt_manager import prompt_manager

            text = prompt_manager.build_user(scenario, **kwargs)
        except Exception:  # noqa: BLE001 - 提示词配置异常不阻断生成
            text = ""
        if text:
            return text
        return "\n".join(f"{key}: {value}" for key, value in kwargs.items())

    def _build_repair_user(self, errors: Any, previous: str) -> str:
        """构造修复提示词：错误列表 + 上一次输出。"""
        if isinstance(errors, (list, tuple)):
            errors_text = "\n".join(f"- {item}" for item in list(errors)[:10])
        else:
            errors_text = str(errors)
        return self._build_user("lesson_repair", errors=errors_text, previous=str(previous)[:2000])
