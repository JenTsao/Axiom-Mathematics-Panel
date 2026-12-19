"""教学技能包加载器（P0-5）回归测试。

覆盖：内置 8 个技能加载、frontmatter/constraints/references 解析与坏文件降级、
按场景与描述匹配、禁用与配置读取、按需注入（``ContextAssembler`` 不污染全局
提示词）、来源声明与打包配置。
"""

import json
from pathlib import Path

import pytest

from mathlab.core.context_assembler import ContextAssembler
from mathlab.core.skill_pack import (
    SKILL_PROMPT_HEADER,
    SkillPackLibrary,
    build_skill_prompt,
    default_skills_dir,
    format_skill_prompt,
    get_skill_pack_library,
    load_skill_pack,
    match_skills,
    parse_skill_markdown,
    reset_skill_pack_library,
)

REPO_ROOT = Path(__file__).resolve().parents[3]

EXPECTED_BUNDLED_SKILLS = {
    "curriculum-planner",
    "feynman-learning",
    "zone-of-proximal-development",
    "predict-observe-explain",
    "spiral-curriculum",
    "understanding-by-design",
    "learning-to-learn",
    "classroom-explanation",
}


def _write_skill(
    root: Path,
    skill_id: str,
    frontmatter: str,
    body: str = "这是技能正文指令。",
    extra_files=None,
    header: str = "",
) -> Path:
    skill_dir = root / skill_id
    skill_dir.mkdir(parents=True, exist_ok=True)
    text = f"{header}---\n{frontmatter}\n---\n\n{body}\n"
    (skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
    for relative, content in (extra_files or {}).items():
        path = skill_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return skill_dir


# ======================================================================
# 内置技能包
# ======================================================================
class TestBundledSkills:
    @pytest.mark.unit
    def test_bundled_skills_load_with_metadata(self):
        library = SkillPackLibrary()

        assert Path(default_skills_dir()).is_dir()
        assert {pack.skill_id for pack in library.skills} == EXPECTED_BUNDLED_SKILLS
        assert len(library) == len(EXPECTED_BUNDLED_SKILLS)
        for pack in library.skills:
            assert pack.name.strip()
            assert pack.description.strip()
            assert pack.body.strip()
            assert pack.keywords
            assert pack.scenes
            assert "OpenMAIC" in pack.source
            assert pack.license == "MIT"

    @pytest.mark.unit
    def test_bundled_skill_files_carry_source_and_mit_notice(self):
        root = Path(default_skills_dir())
        for skill_id in EXPECTED_BUNDLED_SKILLS:
            text = (root / skill_id / "SKILL.md").read_text(encoding="utf-8")
            assert "OpenMAIC" in text, skill_id
            assert "MIT" in text, skill_id
            assert text.lstrip().startswith("<!--"), skill_id

    @pytest.mark.unit
    def test_bundled_constraints_and_references(self):
        library = SkillPackLibrary()

        zpd = library.get("zone-of-proximal-development")
        assert zpd is not None and zpd.constraints["diagnoseBeforePractice"] is True

        poe = library.get("predict-observe-explain")
        assert poe is not None
        assert poe.constraints["requirePredictionBeforeObservation"] is True
        assert "poe-template.md" in poe.references
        reference = library.read_reference("predict-observe-explain", "poe-template.md")
        assert reference is not None and "POE" in reference
        # 未列出 / 路径穿越 / 不存在的技能都不能读取
        assert library.read_reference("predict-observe-explain", "../SKILL.md") is None
        assert library.read_reference("predict-observe-explain", "missing.md") is None
        assert library.read_reference("no-such-skill", "poe-template.md") is None

        ubd = library.get("understanding-by-design")
        assert ubd is not None and "grasps.md" in ubd.references

        curriculum = library.get("curriculum-planner")
        assert curriculum is not None and curriculum.constraints == {}
        assert library.read_reference("curriculum-planner", "anything.md") is None

    @pytest.mark.unit
    def test_third_party_notices_and_bundle_specs_cover_skills(self):
        notices = (REPO_ROOT / "THIRD_PARTY_NOTICES").read_text(encoding="utf-8")
        assert "OpenMAIC" in notices and "MIT License" in notices and "THU-MAIC" in notices

        root_spec = (REPO_ROOT / "mathlab.spec").read_text(encoding="utf-8")
        build_spec = (REPO_ROOT / "mathlab" / "build_spec.spec").read_text(encoding="utf-8")
        assert "mathlab/config/skills" in root_spec
        assert "mathlab/config/skills" in build_spec


# ======================================================================
# 解析与降级
# ======================================================================
class TestParsing:
    @pytest.mark.unit
    def test_parse_skips_leading_html_comment(self):
        text = "<!-- 来源：OpenMAIC，MIT -->\n---\nname: demo\ndescription: 演示技能\n---\n\n正文内容\n"
        parsed = parse_skill_markdown(text)

        assert parsed is not None
        meta, body = parsed
        assert meta["name"] == "demo" and meta["description"] == "演示技能"
        assert body == "正文内容"
        assert "OpenMAIC" not in body

    @pytest.mark.unit
    def test_parse_rejects_invalid_frontmatter(self):
        assert parse_skill_markdown("没有 frontmatter 的普通文本") is None
        assert parse_skill_markdown("---\nname: demo\ndescription: 缺少结束分隔符") is None
        assert parse_skill_markdown("---\n- a\n- b\n---\n正文") is None
        assert parse_skill_markdown("---\nname: [unclosed\n---\n正文") is None
        assert parse_skill_markdown(None) is None

    @pytest.mark.unit
    def test_load_skill_pack_with_optional_files(self, tmp_path):
        skill_dir = _write_skill(
            tmp_path,
            "demo-skill",
            "name: demo-skill\ntitle: 演示技能\ndescription: 用于演示\nscenes: [lesson_scene, chat]\n"
            "keywords: [演示, demo]\nsource: OpenMAIC\nlicense: MIT",
            body="步骤一：先做演示。",
            extra_files={
                "constraints.json": json.dumps({"maxSteps": 3}),
                "references/guide.md": "# 指南\n内容",
                "references/notes.txt": "ignored",
            },
            header="<!-- 头部来源声明 -->\n",
        )

        pack = load_skill_pack(str(skill_dir))

        assert pack is not None
        assert pack.skill_id == "demo-skill"
        assert pack.title == "演示技能"
        assert pack.scenes == ("lesson_scene", "chat")
        assert pack.keywords == ("演示", "demo")
        assert pack.constraints == {"maxSteps": 3}
        assert pack.references == ("guide.md",)
        assert pack.source == "OpenMAIC" and pack.license == "MIT"
        assert pack.body == "步骤一：先做演示。"

    @pytest.mark.unit
    def test_metadata_title_fallback_and_missing_name_rejected(self, tmp_path):
        skill_dir = _write_skill(
            tmp_path,
            "meta-title",
            "name: meta-title\ndescription: 使用 metadata.title\nmetadata:\n  title: 元数据标题",
        )
        pack = load_skill_pack(str(skill_dir))
        assert pack is not None and pack.title == "元数据标题"

        for skill_id, frontmatter in (
            ("no-name", "description: 缺少名字"),
            ("no-desc", "name: no-desc"),
            ("empty-body", "name: empty-body\ndescription: 空正文"),
        ):
            bad_dir = _write_skill(tmp_path, skill_id, frontmatter, body="" if skill_id == "empty-body" else "正文")
            assert load_skill_pack(str(bad_dir)) is None

    @pytest.mark.unit
    def test_bad_files_degrade_without_breaking_library(self, tmp_path):
        _write_skill(tmp_path, "good-skill", "name: good-skill\ndescription: 正常技能", body="正常正文")
        (tmp_path / "missing-file").mkdir()
        _write_skill(tmp_path, "no-frontmatter", "name: x\ndescription: y")
        (tmp_path / "no-frontmatter" / "SKILL.md").write_text("只是一段普通文本", encoding="utf-8")
        _write_skill(tmp_path, "broken-yaml", "name: [unclosed\ndescription: y")
        _write_skill(
            tmp_path,
            "bad-constraints",
            "name: bad-constraints\ndescription: 约束损坏仍应加载",
            extra_files={"constraints.json": "{not json"},
        )
        (tmp_path / "not-a-skill-dir.txt").write_text("ignore", encoding="utf-8")

        library = SkillPackLibrary(str(tmp_path))

        assert {pack.skill_id for pack in library.skills} == {"good-skill", "bad-constraints"}
        assert library.get("bad-constraints").constraints == {}
        assert library.get("good-skill").body == "正常正文"

    @pytest.mark.unit
    def test_missing_root_directory_yields_empty_library(self, tmp_path):
        library = SkillPackLibrary(str(tmp_path / "does-not-exist"))

        assert len(library) == 0
        assert library.skills == []
        assert library.match("费曼学习法") == []
        assert library.build_skill_prompt("费曼学习法") == ""


# ======================================================================
# 匹配
# ======================================================================
class TestMatching:
    @pytest.mark.unit
    def test_keyword_match_selects_feynman_skill(self):
        library = SkillPackLibrary()

        matched = library.match("请用费曼学习法帮我学导数")

        assert matched and matched[0].skill_id == "feynman-learning"

    @pytest.mark.unit
    def test_keyword_match_selects_curriculum_planner(self):
        library = SkillPackLibrary()

        ids = [pack.skill_id for pack in library.match("帮我规划一学期的系列课")]

        assert "curriculum-planner" in ids

    @pytest.mark.unit
    def test_scene_match_filters_and_orders(self):
        library = SkillPackLibrary()

        matched = library.match(scene="lesson_outline", top_k=10)

        ids = [pack.skill_id for pack in matched]
        assert ids
        assert all("lesson_outline" in pack.scenes for pack in matched)
        assert "curriculum-planner" in ids and "understanding-by-design" in ids
        assert [pack.skill_id for pack in library.match(scene="lesson_outline", top_k=2)] == ids[:2]

    @pytest.mark.unit
    def test_scene_plus_query_ranks_the_best_match_first(self):
        library = SkillPackLibrary()

        matched = library.match("设计一节习题课诊断薄弱点", scene="quiz")

        assert matched and matched[0].skill_id == "zone-of-proximal-development"

    @pytest.mark.unit
    def test_description_token_match(self, tmp_path):
        _write_skill(
            tmp_path,
            "quadratic-helper",
            "name: quadratic-helper\ndescription: Helps with quadratic vertex form and completing the square",
            body="顶点式正文",
        )
        library = SkillPackLibrary(str(tmp_path))

        matched = library.match("quadratic vertex")

        assert [pack.skill_id for pack in matched] == ["quadratic-helper"]

    @pytest.mark.unit
    def test_unrelated_or_empty_query_matches_nothing(self):
        library = SkillPackLibrary()

        assert library.match("今天天气怎么样") == []
        assert library.match("hello world") == []
        assert library.match("   ") == []
        assert library.match("费曼学习法", top_k=0) == []

    @pytest.mark.unit
    def test_top_k_limits_results(self):
        library = SkillPackLibrary()

        assert len(library.match(scene="lesson_outline", top_k=1)) == 1
        assert len(library.match(scene="lesson_outline", top_k=3)) == 3

    @pytest.mark.unit
    def test_module_level_match_and_prompt_helpers(self, tmp_path):
        _write_skill(tmp_path, "helper-skill", "name: helper-skill\ndescription: 辅助技能\nkeywords: [辅助]")
        library = SkillPackLibrary(str(tmp_path))

        matched = match_skills("需要辅助", library=library)
        prompt = build_skill_prompt("需要辅助", library=library)

        assert [pack.skill_id for pack in matched] == ["helper-skill"]
        assert SKILL_PROMPT_HEADER in prompt
        assert "这是技能正文指令" in prompt


# ======================================================================
# 禁用、注入与全局提示词隔离
# ======================================================================
class TestDisableAndInjection:
    @pytest.mark.unit
    def test_disable_and_enable_control_matching(self):
        library = SkillPackLibrary()
        assert library.is_enabled("feynman-learning")

        library.disable("feynman-learning")
        assert not library.is_enabled("feynman-learning")
        assert library.disabled_ids == ["feynman-learning"]
        assert library.get("feynman-learning") is not None
        assert all(pack.skill_id != "feynman-learning" for pack in library.match("费曼学习法"))
        assert "费曼学习法" not in library.build_skill_prompt("费曼学习法")

        library.enable("feynman-learning")
        assert library.is_enabled("feynman-learning")
        assert library.match("费曼学习法")[0].skill_id == "feynman-learning"

    @pytest.mark.unit
    def test_constructor_disabled_ids_and_set_disabled(self):
        library = SkillPackLibrary(disabled_ids=["classroom-explanation", "unknown-skill"])

        assert library.disabled_ids == ["classroom-explanation", "unknown-skill"]
        assert not library.is_enabled("classroom-explanation")
        assert not library.is_enabled("unknown-skill")

        library.set_disabled(["curriculum-planner"])
        assert library.disabled_ids == ["curriculum-planner"]
        assert library.is_enabled("classroom-explanation")

    @pytest.mark.unit
    def test_build_prompt_contains_only_matched_skill(self):
        library = SkillPackLibrary()

        prompt = library.build_skill_prompt(query="请用费曼学习法帮我学导数", top_k=1)

        assert prompt.startswith(SKILL_PROMPT_HEADER)
        assert "费曼学习法" in prompt
        assert "系列课规划" not in prompt
        assert library.build_skill_prompt(query="今天天气怎么样") == ""

    @pytest.mark.unit
    def test_format_includes_constraints(self):
        library = SkillPackLibrary()

        text = format_skill_prompt([library.get("zone-of-proximal-development")])

        assert "习题课（最近发展区）" in text
        assert "diagnoseBeforePractice" in text

    @pytest.mark.unit
    def test_inject_appends_only_when_matched(self):
        library = SkillPackLibrary()

        injected = library.inject("BASE", query="费曼学习法")
        assert injected.startswith("BASE\n\n" + SKILL_PROMPT_HEADER)
        assert library.inject("BASE", query="今天天气怎么样") == "BASE"
        assert library.inject("", query="费曼学习法").startswith(SKILL_PROMPT_HEADER)

    @pytest.mark.unit
    def test_default_library_reads_disabled_config(self, monkeypatch):
        import mathlab.core.skill_pack as skill_pack_module
        import mathlab.utils.config_manager as config_manager

        monkeypatch.setattr(
            config_manager,
            "get_config",
            lambda key, default=None: ["feynman-learning"] if key == "skills.disabled" else default,
        )
        reset_skill_pack_library()
        try:
            library = get_skill_pack_library()
            assert library.disabled_ids == ["feynman-learning"]
            assert not library.is_enabled("feynman-learning")
        finally:
            reset_skill_pack_library()
        assert skill_pack_module._default_library is None

    @pytest.mark.unit
    def test_config_default_has_skills_disabled_list(self):
        from mathlab.utils.config_manager import _DEFAULT_CONFIG

        assert _DEFAULT_CONFIG["skills"]["disabled"] == []


class TestContextAssemblerSkills:
    @pytest.fixture
    def prompt_manager(self):
        from mathlab.core.prompt_manager import prompt_manager

        return prompt_manager

    @pytest.mark.unit
    def test_unmatched_query_leaves_system_prompt_unchanged(self, prompt_manager):
        assembler = ContextAssembler(prompt_manager, skill_library=SkillPackLibrary())

        result = assembler.build_dynamic_system_prompt("BASE_PROMPT", "今天天气怎么样", None)

        assert result == "BASE_PROMPT"

    @pytest.mark.unit
    def test_matched_query_appends_only_matched_skill(self, prompt_manager):
        assembler = ContextAssembler(prompt_manager, skill_library=SkillPackLibrary())

        result = assembler.build_dynamic_system_prompt("BASE_PROMPT", "请用费曼学习法帮我学导数", None)

        assert result.startswith("BASE_PROMPT\n\n" + SKILL_PROMPT_HEADER)
        assert "费曼学习法" in result
        assert "系列课规划" not in result

    @pytest.mark.unit
    def test_scene_parameter_drives_scene_matching(self, prompt_manager):
        library = SkillPackLibrary()
        assembler = ContextAssembler(prompt_manager, skill_library=library)

        result = assembler.build_dynamic_system_prompt("BASE", "", None, scene="lesson_outline")

        assert "系列课规划" in result
        # 场景匹配只命中声明了该场景的技能，不会把全部技能塞进去
        assert "费曼学习法" not in result

    @pytest.mark.unit
    def test_custom_skill_library_and_failure_degrade(self, prompt_manager, tmp_path):
        _write_skill(
            tmp_path,
            "scene-only",
            "name: scene-only\ndescription: 仅用于大纲场景\nscenes: [lesson_outline]",
            body="场景技能专属正文",
        )
        _write_skill(tmp_path, "other-skill", "name: other-skill\ndescription: 其它技能", body="其它技能正文")
        library = SkillPackLibrary(str(tmp_path))
        assembler = ContextAssembler(prompt_manager, skill_library=library)

        injected = assembler.build_dynamic_system_prompt("BASE", "", None, scene="lesson_outline")
        assert "场景技能专属正文" in injected
        assert "其它技能正文" not in injected
        assert assembler.build_dynamic_system_prompt("BASE", "", None) == "BASE"

        class _BrokenLibrary:
            def build_skill_prompt(self, query="", scene=None, top_k=2):
                raise RuntimeError("boom")

        broken = ContextAssembler(prompt_manager, skill_library=_BrokenLibrary())
        assert broken.build_dynamic_system_prompt("BASE", "费曼学习法", None) == "BASE"

    @pytest.mark.unit
    def test_global_prompts_do_not_contain_skill_content(self, prompt_manager):
        for scenario in ("base_assistant", "code_explainer", "socratic_tutor", "visual_quiz_tutor"):
            system_prompt = prompt_manager.get_system(scenario)
            assert SKILL_PROMPT_HEADER not in system_prompt
            assert "费曼学习法" not in system_prompt
            assert "概念脊柱" not in system_prompt
