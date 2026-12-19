import re
from typing import Optional

from mathlab.core.prompt_manager import PromptManager
from mathlab.core.skill_pack import get_skill_pack_library
from mathlab.utils.logger import get_logger

logger = get_logger(__name__)


class ContextAssembler:
    """
    动态上下文组装引擎：按需注入背景知识，保持大模型注意力极度专注
    """

    def __init__(self, prompt_manager: PromptManager, skill_library=None):
        self.prompt_manager = prompt_manager
        # 获取 YAML 中的碎片库
        self.snippets = self.prompt_manager._prompts.get("snippets", {})
        # 教学技能包库（P0-5）；缺省用进程级默认库，测试可注入自定义库
        self.skill_library = skill_library

    def build_dynamic_system_prompt(
        self,
        base_system_prompt: str,
        user_text: str,
        canvas_tracker,
        scene: Optional[str] = None,
    ) -> str:
        addons = []

        # 规则 1：是否需要注入 LaTeX 规则？
        # 如果用户提问包含计算、证明、解释等字眼，大概率需要数学公式
        if re.search(r"(为什么|解释|证明|公式|计算|求|多大)", user_text):
            if "latex_rules" in self.snippets:
                addons.append(self.snippets["latex_rules"])

        # 规则 2：是否需要注入画板 JSON 状态？
        # 绝不盲目注入。只有当画板不是空的，且用户提及相关词汇时才注入。
        canvas_json = canvas_tracker.current_state_json if canvas_tracker else "{}"
        is_canvas_empty = canvas_json in [
            "{}",
            '{"points": {}, "lines": [], "circles": [], "polygons": []}',
        ]

        if not is_canvas_empty:
            # 宽泛的几何匹配词
            if re.search(r"(图|这|怎么画|面积|点|线|圆|三角形|角度|距离|相交)", user_text):
                snippet = self.snippets.get("canvas_state", "").replace("{canvas_json}", canvas_json)
                addons.append(snippet)

                # 规则 3：如果有高级的本地启发式结果（Insights），一并注入
                insights = getattr(canvas_tracker, "current_insights", "")
                if insights:
                    insight_snippet = self.snippets.get("local_insights", "").replace("{insights}", insights)
                    addons.append(insight_snippet)

        # 规则 4：是否需要注入软件操作指南？
        if re.search(r"(怎么操作|快捷键|帮助|怎么清空|能干嘛)", user_text):
            shortcuts = self.snippets.get("system_shortcuts", "")
            if shortcuts:
                addons.append(shortcuts)

        # 规则 5：按需注入匹配的教学技能包（P0-5）。
        # 只有命中的技能才会追加到本次动态提示词；未匹配时不注入，也不进入全局 prompt。
        skill_addon = self._build_skill_addon(user_text, scene)
        if skill_addon:
            addons.append(skill_addon)

        # 组装最终的 System Prompt
        if addons:
            return base_system_prompt + "\n\n" + "\n\n".join(addons)
        return base_system_prompt

    def _build_skill_addon(self, user_text: str, scene: Optional[str]) -> str:
        """按场景与描述匹配技能包并渲染片段；失败时静默降级为空字符串。"""
        try:
            library = self.skill_library if self.skill_library is not None else get_skill_pack_library()
            return library.build_skill_prompt(query=user_text, scene=scene)
        except Exception as exc:  # noqa: BLE001 - 技能匹配失败不能阻断对话组装
            logger.warning("教学技能包匹配失败: %s", exc)
            return ""
