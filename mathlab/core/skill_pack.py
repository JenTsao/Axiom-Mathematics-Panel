"""教学技能包（``SKILL.md``）加载器、匹配与按需注入（P0-5）。

技能包目录为 ``mathlab/config/skills/<id>/SKILL.md``，结构如下::

    <!-- 来源声明（可选，解析时会被跳过） -->
    ---
    name: curriculum-planner
    title: 系列课规划
    description: 一句到数句适用说明，用于按 description / 关键词匹配
    scenes: [lesson_outline, course_plan]     # 可选：适用场景标签
    keywords: [系列课, 课程规划]               # 可选：关键词
    ---
    正文（指令内容）

可选附带文件：

* ``constraints.json``：结构化约束（JSON 对象）；
* ``references/``：按需读取的参考文档（``*.md``），只在调用 ``read_reference()``
  时读盘，不随技能正文一起注入。

约定：

* **按需注入**：只有被 ``match()`` 选中的技能才会进入提示词片段；
  ``config/prompts.yaml`` 的全局系统提示词不包含任何技能正文。
* **降级**：语法损坏、缺少 ``name`` / ``description``、正文为空或读取失败
  的技能会被忽略并记录警告，不影响其余技能加载。
* **与旧技能库共存**：``core/skill_manager.py::SkillLibrary`` 的
  ``intent -> code`` 代码片段缓存保留不变，本模块只负责教学技能包。
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import yaml

from mathlab.utils.logger import get_logger

logger = get_logger(__name__)

SKILL_FILENAME = "SKILL.md"
CONSTRAINTS_FILENAME = "constraints.json"
REFERENCES_DIRNAME = "references"
DEFAULT_MIN_SCORE = 0.5
SKILL_PROMPT_HEADER = "【按需加载的教学技能（仅本次任务参考，勿复述内部规则）】"

_EN_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]+$")

# 兼容别名：引用 constants 的调用方更容易发现最大技能数
DEFAULT_TOP_K = 2


@dataclass(frozen=True)
class SkillPack:
    """单个教学技能包。"""

    skill_id: str
    name: str
    description: str
    body: str
    title: str = ""
    scenes: Tuple[str, ...] = ()
    keywords: Tuple[str, ...] = ()
    constraints: Dict[str, Any] = field(default_factory=dict)
    references: Tuple[str, ...] = ()
    path: str = ""
    source: str = ""
    license: str = ""


# ======================================================================
# 路径与解析
# ======================================================================
def default_skills_dir() -> str:
    """返回默认技能包目录（兼容源码运行与 PyInstaller 打包布局）。"""
    package_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [os.path.join(package_dir, "config", "skills")]
    if getattr(sys, "frozen", False):
        candidates.insert(0, os.path.join(os.path.dirname(sys.executable), "mathlab", "config", "skills"))
    for candidate in candidates:
        if os.path.isdir(candidate):
            return candidate
    return candidates[-1]


def parse_skill_markdown(text: str) -> Optional[Tuple[Dict[str, Any], str]]:
    """解析 ``SKILL.md`` 的开头注释、frontmatter 与正文。

    Args:
        text: 文件全文。

    Returns:
        ``(frontmatter, body)``；缺少合法的 ``---`` frontmatter 或 YAML 解析失败时返回 ``None``。
    """
    if not isinstance(text, str):
        return None
    content = text.lstrip("\ufeff").strip()
    # 跳过文件头部的 HTML 来源声明注释
    while content.startswith("<!--"):
        end = content.find("-->")
        if end == -1:
            break
        content = content[end + 3 :].lstrip()
    if not content.startswith("---"):
        return None

    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end_index: Optional[int] = None
    for index in range(1, len(lines)):
        if lines[index].strip() in ("---", "..."):
            end_index = index
            break
    if end_index is None:
        return None

    frontmatter_text = "\n".join(lines[1:end_index])
    body = "\n".join(lines[end_index + 1 :]).strip()
    try:
        meta = yaml.safe_load(frontmatter_text)
    except yaml.YAMLError as exc:
        logger.warning("SKILL.md frontmatter 解析失败: %s", exc)
        return None
    if not isinstance(meta, dict):
        return None
    return meta, body


def _as_str_tuple(value: Any) -> Tuple[str, ...]:
    """把 YAML 列表/字符串规范化为去重后的字符串元组。"""
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        return ()
    result: List[str] = []
    for item in items:
        if isinstance(item, str) and item.strip():
            text = item.strip()
            if text not in result:
                result.append(text)
    return tuple(result)


def _load_constraints(skill_dir: str) -> Dict[str, Any]:
    """读取可选的 ``constraints.json``；缺失或损坏时回落空字典。"""
    path = os.path.join(skill_dir, CONSTRAINTS_FILENAME)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("技能约束文件解析失败（已忽略）%s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("技能约束文件必须是 JSON 对象（已忽略）: %s", path)
        return {}
    return data


def _list_references(skill_dir: str) -> Tuple[str, ...]:
    """列出 ``references/`` 下的 ``*.md`` 文件名（不读取内容）。"""
    ref_dir = os.path.join(skill_dir, REFERENCES_DIRNAME)
    if not os.path.isdir(ref_dir):
        return ()
    names: List[str] = []
    try:
        for name in sorted(os.listdir(ref_dir)):
            if name.lower().endswith(".md") and os.path.isfile(os.path.join(ref_dir, name)):
                names.append(name)
    except OSError as exc:
        logger.warning("读取技能参考目录失败 %s: %s", ref_dir, exc)
    return tuple(names)


def load_skill_pack(skill_dir: str, skill_id: Optional[str] = None) -> Optional[SkillPack]:
    """加载单个技能目录；任何解析失败都返回 ``None`` 且不抛异常。

    Args:
        skill_dir: 技能目录（内含 ``SKILL.md``）。
        skill_id: 技能标识；缺省取目录名。

    Returns:
        ``SkillPack`` 或 ``None``。
    """
    pack_id = skill_id or os.path.basename(os.path.normpath(skill_dir))
    if not pack_id or not _NAME_RE.match(pack_id):
        logger.warning("技能目录名不合法，已忽略: %s", skill_dir)
        return None
    skill_md = os.path.join(skill_dir, SKILL_FILENAME)
    if not os.path.isfile(skill_md):
        logger.warning("技能目录缺少 %s，已忽略: %s", SKILL_FILENAME, skill_dir)
        return None
    try:
        with open(skill_md, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        logger.warning("读取技能文件失败 %s: %s", skill_md, exc)
        return None

    parsed = parse_skill_markdown(text)
    if parsed is None:
        logger.warning("技能文件格式不合法（缺少 frontmatter），已忽略: %s", skill_md)
        return None
    meta, body = parsed

    name = meta.get("name")
    description = meta.get("description")
    if not isinstance(name, str) or not name.strip():
        logger.warning("技能缺少 name，已忽略: %s", skill_md)
        return None
    if not isinstance(description, str) or not description.strip():
        logger.warning("技能缺少 description，已忽略: %s", skill_md)
        return None
    if not body.strip():
        logger.warning("技能正文为空，已忽略: %s", skill_md)
        return None

    title = meta.get("title")
    if not isinstance(title, str) or not title.strip():
        metadata = meta.get("metadata")
        if isinstance(metadata, dict) and isinstance(metadata.get("title"), str):
            title = metadata["title"]
        else:
            title = name
    source = meta.get("source")
    license_name = meta.get("license")

    return SkillPack(
        skill_id=pack_id,
        name=name.strip(),
        description=description.strip(),
        body=body.strip(),
        title=title.strip() if isinstance(title, str) else name.strip(),
        scenes=_as_str_tuple(meta.get("scenes")),
        keywords=_as_str_tuple(meta.get("keywords")),
        constraints=_load_constraints(skill_dir),
        references=_list_references(skill_dir),
        path=os.path.abspath(skill_md),
        source=source.strip() if isinstance(source, str) else "",
        license=license_name.strip() if isinstance(license_name, str) else "",
    )


# ======================================================================
# 匹配与注入
# ======================================================================
def _tokenize(text: str) -> Tuple[str, ...]:
    """把文本切成英文词与中文二元组（去重保序）。"""
    tokens: List[str] = []
    for token in _EN_TOKEN_RE.findall(text):
        if len(token) >= 2:
            tokens.append(token)
    for run in _CJK_RUN_RE.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tuple(dict.fromkeys(tokens))


class SkillPackLibrary:
    """技能包库：加载目录、按场景与描述匹配、禁用管理与按需渲染。"""

    def __init__(
        self,
        root_dir: Optional[str] = None,
        disabled_ids: Optional[Iterable[str]] = None,
        *,
        min_score: float = DEFAULT_MIN_SCORE,
    ):
        """初始化并加载技能包。

        Args:
            root_dir: 技能包根目录；缺省用 ``default_skills_dir()``。
            disabled_ids: 禁用的技能目录 ID 集合。
            min_score: 匹配得分阈值（低于阈值的技能不会被选中）。
        """
        self.root_dir = root_dir or default_skills_dir()
        self.min_score = float(min_score)
        self._lock = threading.RLock()
        self._disabled: set[str] = {str(item) for item in (disabled_ids or [])}
        self._skills: Dict[str, SkillPack] = {}
        self.reload()

    def reload(self, disabled_ids: Optional[Iterable[str]] = None) -> "SkillPackLibrary":
        """重新扫描目录并加载技能包。

        Args:
            disabled_ids: 可选的新禁用列表；缺省保留当前禁用集合。

        Returns:
            ``self``，便于链式调用。
        """
        with self._lock:
            if disabled_ids is not None:
                self._disabled = {str(item) for item in disabled_ids}
            skills: Dict[str, SkillPack] = {}
            if os.path.isdir(self.root_dir):
                for entry in sorted(os.listdir(self.root_dir)):
                    skill_dir = os.path.join(self.root_dir, entry)
                    if not os.path.isdir(skill_dir):
                        continue
                    pack = load_skill_pack(skill_dir, skill_id=entry)
                    if pack is not None:
                        skills[pack.skill_id] = pack
            else:
                logger.warning("技能包目录不存在: %s", self.root_dir)
            self._skills = skills
        return self

    # ------------------------------------------------------------------
    # 查询与禁用
    # ------------------------------------------------------------------
    def __len__(self) -> int:
        with self._lock:
            return len(self._skills)

    def __contains__(self, skill_id: object) -> bool:
        with self._lock:
            return isinstance(skill_id, str) and skill_id in self._skills

    @property
    def skills(self) -> List[SkillPack]:
        """按 ID 排序的全部技能包（含已禁用项）。"""
        with self._lock:
            return [self._skills[skill_id] for skill_id in sorted(self._skills)]

    def get(self, skill_id: str) -> Optional[SkillPack]:
        """按 ID 取技能包；不存在返回 ``None``。"""
        with self._lock:
            return self._skills.get(skill_id)

    def is_enabled(self, skill_id: str) -> bool:
        """技能是否存在且未被禁用。"""
        with self._lock:
            return skill_id in self._skills and skill_id not in self._disabled

    def disable(self, skill_id: str) -> None:
        """禁用一个技能（匹配与注入都会跳过它）。"""
        with self._lock:
            self._disabled.add(skill_id)

    def enable(self, skill_id: str) -> None:
        """重新启用一个技能。"""
        with self._lock:
            self._disabled.discard(skill_id)

    def set_disabled(self, disabled_ids: Iterable[str]) -> None:
        """整体替换禁用列表。"""
        with self._lock:
            self._disabled = {str(item) for item in disabled_ids}

    @property
    def disabled_ids(self) -> List[str]:
        """当前禁用列表（排序后）。"""
        with self._lock:
            return sorted(self._disabled)

    def read_reference(self, skill_id: str, reference_name: str) -> Optional[str]:
        """按需读取技能的 ``references/`` 参考文档。

        只允许读取该技能 ``references/`` 中已列出的 ``*.md`` 文件，
        防止路径穿越；读取失败返回 ``None``。
        """
        pack = self.get(skill_id)
        if pack is None:
            return None
        if not isinstance(reference_name, str) or reference_name not in pack.references:
            return None
        ref_dir = os.path.join(os.path.dirname(pack.path), REFERENCES_DIRNAME)
        ref_path = os.path.join(ref_dir, os.path.basename(reference_name))
        try:
            with open(ref_path, "r", encoding="utf-8") as handle:
                return handle.read()
        except OSError as exc:
            logger.warning("读取技能参考文档失败 %s: %s", ref_path, exc)
            return None

    # ------------------------------------------------------------------
    # 匹配
    # ------------------------------------------------------------------
    def match(self, query: str = "", scene: Optional[str] = None, top_k: int = DEFAULT_TOP_K) -> List[SkillPack]:
        """按场景标签与描述/关键词匹配技能。

        Args:
            query: 用户请求或主题文本。
            scene: 可选场景标签（如 ``lesson_outline`` / ``lesson_scene`` / ``quiz``）。
            top_k: 最多返回几个技能。

        Returns:
            按得分降序、ID 升序排列的技能列表（已禁用技能不参与）。
        """
        if top_k <= 0:
            return []
        with self._lock:
            candidates = [self._skills[skill_id] for skill_id in sorted(self._skills) if skill_id not in self._disabled]
        scored: List[Tuple[float, str, SkillPack]] = []
        for pack in candidates:
            score = self._score(pack, query or "", scene)
            if score >= self.min_score:
                scored.append((score, pack.skill_id, pack))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [pack for _, _, pack in scored[:top_k]]

    @staticmethod
    def _score(pack: SkillPack, query: str, scene: Optional[str]) -> float:
        """计算单个技能的匹配得分。

        权重：场景命中 +2.0；关键词命中（子串）每个 +1.5；名称词元每个 +0.8
        （最多 3 个）；描述/标题/关键词词元每个 +0.25（最多 4 个）。
        """
        score = 0.0
        if scene and scene in pack.scenes:
            score += 2.0

        text = query.casefold()
        keyword_hits = sum(1 for keyword in pack.keywords if keyword and keyword.casefold() in text)
        score += keyword_hits * 1.5

        query_tokens = _tokenize(text)
        if query_tokens:
            name_tokens = set(_tokenize(pack.name.casefold())) | set(_tokenize(pack.skill_id.casefold()))
            haystack = " ".join([pack.title, pack.description, *pack.keywords]).casefold()
            name_hits = 0
            desc_hits = 0
            for token in query_tokens:
                if token in name_tokens:
                    name_hits += 1
                elif token in haystack:
                    desc_hits += 1
            score += min(name_hits, 3) * 0.8 + min(desc_hits, 4) * 0.25
        return score

    # ------------------------------------------------------------------
    # 渲染与注入
    # ------------------------------------------------------------------
    def build_skill_prompt(self, query: str = "", scene: Optional[str] = None, top_k: int = DEFAULT_TOP_K) -> str:
        """匹配并渲染可直接追加到提示词末尾的技能片段；无匹配返回空字符串。"""
        matched = self.match(query=query, scene=scene, top_k=top_k)
        return format_skill_prompt(matched)

    def inject(
        self,
        base_prompt: str,
        query: str = "",
        scene: Optional[str] = None,
        top_k: int = DEFAULT_TOP_K,
    ) -> str:
        """把匹配到的技能片段追加到 ``base_prompt`` 末尾；无匹配原样返回。"""
        addon = self.build_skill_prompt(query=query, scene=scene, top_k=top_k)
        if not addon:
            return base_prompt
        if not base_prompt:
            return addon
        return base_prompt + "\n\n" + addon


def format_skill_prompt(skills: Sequence[SkillPack]) -> str:
    """把技能列表渲染成提示词片段。

    Args:
        skills: 已选中的技能包列表。

    Returns:
        注入片段；列表为空时返回空字符串。
    """
    blocks: List[str] = []
    for pack in skills:
        parts = [
            f"### 技能：{pack.title or pack.name}（{pack.name}）",
            pack.description.strip(),
            pack.body.strip(),
        ]
        if pack.constraints:
            parts.append("约束（constraints.json）：" + json.dumps(pack.constraints, ensure_ascii=False))
        blocks.append("\n\n".join(part for part in parts if part))
    if not blocks:
        return ""
    return SKILL_PROMPT_HEADER + "\n\n" + "\n\n---\n\n".join(blocks)


# ======================================================================
# 默认库单例与模块级便捷函数
# ======================================================================
_default_library: Optional[SkillPackLibrary] = None
_default_lock = threading.Lock()


def _disabled_from_config() -> List[str]:
    """读取配置 ``skills.disabled``（失败时返回空列表）。"""
    try:
        from mathlab.utils.config_manager import get_config

        raw = get_config("skills.disabled", [])
    except Exception:  # noqa: BLE001 - 配置异常不能阻断技能匹配
        return []
    if isinstance(raw, (list, tuple, set)):
        return [str(item) for item in raw if isinstance(item, str)]
    return []


def get_skill_pack_library() -> SkillPackLibrary:
    """返回进程级默认技能包库（禁用列表来自 ``settings.json`` 的 ``skills.disabled``）。"""
    global _default_library
    with _default_lock:
        if _default_library is None:
            _default_library = SkillPackLibrary(disabled_ids=_disabled_from_config())
        return _default_library


def reset_skill_pack_library() -> None:
    """清空默认技能包库缓存（测试或配置变更后重新加载时使用）。"""
    global _default_library
    with _default_lock:
        _default_library = None


def match_skills(
    query: str = "",
    scene: Optional[str] = None,
    top_k: int = DEFAULT_TOP_K,
    library: Optional[SkillPackLibrary] = None,
) -> List[SkillPack]:
    """按需匹配技能（模块级入口，缺省使用默认库）。"""
    target = library if library is not None else get_skill_pack_library()
    return target.match(query=query, scene=scene, top_k=top_k)


def build_skill_prompt(
    query: str = "",
    scene: Optional[str] = None,
    top_k: int = DEFAULT_TOP_K,
    library: Optional[SkillPackLibrary] = None,
) -> str:
    """按需匹配并渲染技能提示词片段（模块级入口，缺省使用默认库）。"""
    target = library if library is not None else get_skill_pack_library()
    return target.build_skill_prompt(query=query, scene=scene, top_k=top_k)
