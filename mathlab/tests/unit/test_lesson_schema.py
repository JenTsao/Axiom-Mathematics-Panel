"""课堂段（``lesson``）schema 回归测试。

覆盖 ``project_schema`` 对 ``lesson`` 的构建、归一化、幂等与坏场景容错，
以及 ``ProjectManager`` / ``FileIOMixin`` 两条保存路径对课堂段的保留。
"""

import copy
import types

import pytest

from mathlab.data.project import ProjectManager
from mathlab.data.project_schema import (
    LESSON_SCENE_TYPES,
    LESSON_SCHEMA_VERSION,
    build_project,
    normalize_lesson,
    normalize_project,
    read_project_file,
    write_project_file,
)


def _sample_lesson():
    return {
        "id": "lesson_1",
        "title": "导数的几何意义",
        "language": "zh-CN",
        "goals": ["理解导数即切线斜率"],
        "studentProfileRef": "default",
        "sourceRefs": [{"materialId": "mat_001", "chunkId": "c_12", "title": "人教版 §5.1"}],
        "skills": ["curriculum-planner"],
        "scenes": [
            {
                "id": "scene_1",
                "type": "explain",
                "title": "从割线到切线",
                "objective": "通过动态观察理解极限过程",
                "estimatedSeconds": 180,
                "content": {"markdown": "...", "latex": ["f'(x_0)=\\lim_{h\\to 0}\\frac{f(x_0+h)-f(x_0)}{h}"]},
                "actions": [
                    {"type": "speech", "text": "我们先看割线斜率的变化"},
                    {"type": "canvas_draw", "commands": [{"type": "add_point", "x": 1, "y": 1, "name": "P"}]},
                ],
            },
            {"id": "scene_2", "type": "quiz", "title": "随堂检测", "content": {"questions": []}},
        ],
    }


class TestNormalizeLesson:
    @pytest.mark.unit
    def test_non_dict_falls_back_to_empty(self):
        assert normalize_lesson(None) == {}
        assert normalize_lesson("bad") == {}
        assert normalize_lesson(["x"]) == {}

    @pytest.mark.unit
    def test_valid_lesson_is_preserved(self):
        lesson = normalize_lesson(_sample_lesson())

        assert lesson["id"] == "lesson_1"
        assert [s["id"] for s in lesson["scenes"]] == ["scene_1", "scene_2"]
        assert lesson["scenes"][0]["content"]["latex"]
        assert lesson["scenes"][0]["estimatedSeconds"] == 180
        assert lesson["sourceRefs"] == [{"materialId": "mat_001", "chunkId": "c_12", "title": "人教版 §5.1"}]

    @pytest.mark.unit
    def test_unknown_scene_types_are_dropped(self):
        lesson = _sample_lesson()
        lesson["scenes"].append({"id": "scene_3", "type": "hologram"})
        lesson["scenes"].append("not a scene")
        lesson["scenes"].append({"id": "scene_4", "type": "notebook", "content": {"cells": []}})

        normalized = normalize_lesson(lesson)

        assert [s["id"] for s in normalized["scenes"]] == ["scene_1", "scene_2", "scene_4"]

    @pytest.mark.unit
    def test_missing_fields_get_defaults_and_ids(self):
        normalized = normalize_lesson({"scenes": [{"type": "canvas"}, {"type": "summary", "id": "s9"}]})

        assert normalized["id"] == ""
        assert normalized["language"] == "zh-CN"
        assert normalized["studentProfileRef"] == "default"
        assert normalized["goals"] == [] and normalized["skills"] == [] and normalized["sourceRefs"] == []
        assert [s["id"] for s in normalized["scenes"]] == ["scene_1", "s9"]
        assert all(s["content"] == {} and s["actions"] == [] for s in normalized["scenes"])

    @pytest.mark.unit
    def test_wrong_field_types_are_coerced(self):
        normalized = normalize_lesson(
            {
                "id": 42,
                "title": None,
                "goals": ["ok", 3, None],
                "sourceRefs": [{"materialId": "m"}, "junk"],
                "skills": "not-a-list",
                "scenes": [{"type": "explain", "estimatedSeconds": "180", "actions": [{"type": "speech"}, "junk"]}],
            }
        )

        assert normalized["id"] == ""
        assert normalized["title"] == ""
        assert normalized["goals"] == ["ok"]
        assert normalized["sourceRefs"] == [{"materialId": "m"}]
        assert normalized["skills"] == []
        assert normalized["scenes"][0]["estimatedSeconds"] == 0
        assert normalized["scenes"][0]["actions"] == [{"type": "speech"}]

    @pytest.mark.unit
    def test_idempotent_and_input_untouched(self):
        raw = _sample_lesson()
        raw["scenes"].append({"type": "unknown"})
        snapshot = copy.deepcopy(raw)

        once = normalize_lesson(raw)
        twice = normalize_lesson(once)

        assert once == twice
        assert raw == snapshot

    @pytest.mark.unit
    def test_every_declared_scene_type_is_accepted(self):
        scenes = [{"type": scene_type, "id": f"s_{scene_type}"} for scene_type in LESSON_SCENE_TYPES]
        assert len(normalize_lesson({"scenes": scenes})["scenes"]) == len(LESSON_SCENE_TYPES)


class TestLessonInProjectFile:
    @pytest.mark.unit
    def test_build_project_defaults_to_empty_lesson(self):
        assert build_project()["lesson"] == {}

    @pytest.mark.unit
    def test_legacy_files_without_lesson_get_empty_section(self):
        normalized = normalize_project({"objects": {"p": {"type": "Point"}}, "name_counter": {"Point": 1}})

        assert normalized["lesson"] == {}
        assert normalized["objects"] == {"p": {"type": "Point"}}

    @pytest.mark.unit
    def test_round_trip_preserves_lesson(self, tmp_path):
        path = str(tmp_path / "lesson.mathlab")
        write_project_file(path, build_project(lesson=_sample_lesson()))

        loaded = read_project_file(path)

        assert loaded["lesson"] == normalize_lesson(_sample_lesson())
        assert loaded["version"] == "2.0"

    @pytest.mark.unit
    def test_bad_scene_in_file_does_not_break_open(self, tmp_path):
        path = str(tmp_path / "broken.mathlab")
        lesson = _sample_lesson()
        lesson["scenes"][1]["type"] = "exploding"
        write_project_file(path, build_project(lesson=lesson))

        loaded = read_project_file(path)

        assert [s["id"] for s in loaded["lesson"]["scenes"]] == ["scene_1"]

    @pytest.mark.unit
    def test_normalize_project_is_idempotent_with_lesson(self):
        project = build_project(lesson=_sample_lesson())

        once = normalize_project(project)
        twice = normalize_project(once)

        assert once == twice

    @pytest.mark.unit
    def test_project_manager_round_trip(self, tmp_path):
        path = str(tmp_path / "pm.mathlab")
        manager = ProjectManager()
        manager.lesson = normalize_lesson(_sample_lesson())
        assert manager.save_project(path)["success"] is True

        reopened = ProjectManager()
        assert reopened.open_project(path)["success"] is True

        assert reopened.lesson == manager.lesson

    @pytest.mark.unit
    def test_project_manager_new_project_clears_lesson(self):
        manager = ProjectManager()
        manager.lesson = normalize_lesson(_sample_lesson())

        manager.new_project()

        assert manager.lesson == {}

    @pytest.mark.unit
    def test_ui_save_path_keeps_lesson(self, tmp_path):
        from mathlab.ui._mixin_file_io import FileIOMixin

        class _Engine:
            @staticmethod
            def serialize_all():
                return {"objects": {}, "name_counter": {}}

            @staticmethod
            def clear():
                return None

        class _StatusBar:
            def showMessage(self, *_args):
                return None

        class _Window(FileIOMixin):
            def __init__(self):
                noop = types.SimpleNamespace(clear=lambda: None, clear_canvas=lambda: None)
                self.geometry_engine = _Engine()
                self.central_widget = noop
                self.algebra_panel = noop
                self.properties_panel = noop
                self.console = noop
                self._objects_data = {}
                self.current_lesson = normalize_lesson(_sample_lesson())
                self.current_project = None

            def statusBar(self):
                return _StatusBar()

        path = str(tmp_path / "ui.mathlab")
        window = _Window()
        FileIOMixin._save_project(window, path)

        loaded = read_project_file(path)
        assert loaded["lesson"] == normalize_lesson(_sample_lesson())
        assert window.current_project == path

        FileIOMixin._reset_workspace(window)
        assert window.current_lesson == {}
        assert LESSON_SCHEMA_VERSION == "1.0"
