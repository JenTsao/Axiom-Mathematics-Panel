"""课堂生成器的 JSON schema 校验（P0-3）。

校验对象是大纲（``validate_outline``）、单个场景（``validate_scene``）与整份
课堂（``validate_lesson``）。校验器只返回可读的错误列表（空列表表示通过），
由 ``core/lesson_generator.py`` 在解析模型输出与最终收尾时调用；场景载荷的
校验规则直接复用 ``ai_tools`` 的几何绘图校验与 ``quiz_engine`` 的题目 schema。
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from mathlab.core.quiz_engine import normalize_quiz, validate_question

# P0-3 先支持的四类场景；interactive / pbl / summary 留给后续任务
SUPPORTED_SCENE_TYPES = ("explain", "canvas", "notebook", "quiz")
COGNITIVE_LEVELS = ("记忆", "理解", "应用", "分析", "评价", "创造")
DEFAULT_COGNITIVE_LEVEL = "理解"
MAX_SCENES = 8


def _validate_scene_plan(plan: Any, index: int) -> List[str]:
    """校验大纲里的单个场景计划。"""
    prefix = f"第 {index + 1} 个场景"
    if not isinstance(plan, dict):
        return [f"{prefix}必须是对象"]
    errors: List[str] = []
    if plan.get("type") not in SUPPORTED_SCENE_TYPES:
        errors.append(f"{prefix}的 type 无效：{plan.get('type')}（允许：{', '.join(SUPPORTED_SCENE_TYPES)}）")
    for field_name in ("title", "objective"):
        value = plan.get(field_name)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{prefix}缺少 {field_name}")
    seconds = plan.get("estimatedSeconds")
    if seconds is not None and (not isinstance(seconds, int) or isinstance(seconds, bool) or seconds <= 0):
        errors.append(f"{prefix}的 estimatedSeconds 必须是正整数")
    level = plan.get("cognitiveLevel")
    if level is not None and level not in COGNITIVE_LEVELS:
        errors.append(f"{prefix}的 cognitiveLevel 必须是：{'/'.join(COGNITIVE_LEVELS)}")
    return errors


def validate_outline(data: Any) -> List[str]:
    """校验课堂大纲，返回错误列表（空列表表示通过）。"""
    if not isinstance(data, dict):
        return ["课堂大纲必须是 JSON 对象"]
    errors: List[str] = []
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("大纲缺少 title")
    language = data.get("language")
    if language is not None and (not isinstance(language, str) or not language.strip()):
        errors.append("language 必须是非空字符串")
    goals = data.get("goals")
    if not isinstance(goals, list) or not goals or any(not isinstance(g, str) or not g.strip() for g in goals):
        errors.append("goals 必须是非空的字符串数组")
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("scenes 必须是非空数组")
        return errors
    if len(scenes) > MAX_SCENES:
        errors.append(f"场景数量超限（{len(scenes)} > {MAX_SCENES}）")
    for index, plan in enumerate(scenes):
        errors.extend(_validate_scene_plan(plan, index))
    return errors


def _validate_explain_content(content: Dict[str, Any]) -> List[str]:
    """校验 explain 场景的 content。"""
    errors: List[str] = []
    markdown = content.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        errors.append("explain 场景需要非空 content.markdown")
    latex = content.get("latex")
    if latex is not None and (not isinstance(latex, list) or any(not isinstance(item, str) for item in latex)):
        errors.append("content.latex 必须是字符串数组")
    return errors


def _validate_canvas_content(content: Dict[str, Any]) -> List[str]:
    """校验 canvas 场景的 content：命令必须通过几何绘图工具的同款校验。"""
    commands = content.get("commands")
    if not isinstance(commands, list) or not commands:
        return ["canvas 场景需要非空 content.commands"]
    from mathlab.core.ai_tools import validate_tool_call

    ok, error = validate_tool_call("execute_geometry_draw", {"commands": commands})
    return [] if ok else [str(error)]


def _validate_notebook_content(content: Dict[str, Any]) -> List[str]:
    """校验 notebook 场景的 content：必须有合法的 markdown / code 单元。"""
    cells = content.get("cells")
    if not isinstance(cells, list) or not cells:
        return ["notebook 场景需要非空 content.cells"]
    errors: List[str] = []
    has_code = False
    for index, cell in enumerate(cells):
        if not isinstance(cell, dict):
            errors.append(f"第 {index + 1} 个笔记本单元必须是对象")
            continue
        cell_type = cell.get("type")
        if cell_type not in ("markdown", "code"):
            errors.append(f"第 {index + 1} 个笔记本单元的 type 必须是 markdown 或 code")
        elif cell_type == "code":
            has_code = True
        text = cell.get("content")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"第 {index + 1} 个笔记本单元缺少 content 文本")
    if not errors and not has_code:
        errors.append("notebook 场景至少需要一个可执行的 code 单元")
    return errors


def _validate_quiz_content(content: Dict[str, Any]) -> List[str]:
    """校验 quiz 场景的 content：题目走 ``quiz_engine`` 的统一 schema。"""
    questions = content.get("questions")
    if not isinstance(questions, list) or not questions:
        return ["quiz 场景需要非空 content.questions"]
    normalized = normalize_quiz({"questions": questions})["questions"]
    if len(normalized) != len(questions):
        missing = len(questions) - len(normalized)
        return [f"quiz 场景有 {missing} 道题目无法识别（题型或题干缺失）"]
    errors: List[str] = []
    for index, question in enumerate(normalized):
        for error in validate_question(question):
            errors.append(f"第 {index + 1} 题：{error}")
    return errors


_CONTENT_VALIDATORS: Dict[str, Callable[[Dict[str, Any]], List[str]]] = {
    "explain": _validate_explain_content,
    "canvas": _validate_canvas_content,
    "notebook": _validate_notebook_content,
    "quiz": _validate_quiz_content,
}


def validate_scene(scene: Any) -> List[str]:
    """校验单个场景（type / title / content / actions），返回错误列表。"""
    if not isinstance(scene, dict):
        return ["场景必须是对象"]
    scene_type = scene.get("type")
    if scene_type not in SUPPORTED_SCENE_TYPES:
        return [f"不支持的场景类型：{scene_type}（允许：{', '.join(SUPPORTED_SCENE_TYPES)}）"]
    errors: List[str] = []
    title = scene.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("场景缺少标题 title")
    content = scene.get("content")
    if not isinstance(content, dict):
        errors.append("场景缺少 content 对象")
        return errors
    actions = scene.get("actions")
    if actions is not None and (not isinstance(actions, list) or any(not isinstance(a, dict) for a in actions)):
        errors.append("actions 必须是对象数组")
    errors.extend(_CONTENT_VALIDATORS[scene_type](content))
    return errors


def validate_lesson(lesson: Any) -> List[str]:
    """校验整份课堂字典（生成器最终产物），返回错误列表。"""
    if not isinstance(lesson, dict):
        return ["课堂必须是 JSON 对象"]
    errors: List[str] = []
    title = lesson.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("课堂缺少标题 title")
    scenes = lesson.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("课堂至少需要一个场景")
        return errors
    for index, scene in enumerate(scenes):
        for error in validate_scene(scene):
            errors.append(f"第 {index + 1} 个场景：{error}")
    return errors
