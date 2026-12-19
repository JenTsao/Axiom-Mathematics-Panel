"""Tests for the FileManager project persistence and search layer.

Covers project creation/opening, recent-project retrieval, and the
SearchFilter matching logic. Extracted from the legacy ``test_core.py``
module.
"""

import copy
import json
import os

import pytest

from mathlab.data.file_manager import FileCategory, SearchFilter


class TestFileManager:
    """Tests for the FileManager project CRUD operations."""

    @pytest.mark.unit
    def test_create_project(self, file_manager):
        result = file_manager.create_project("Test Project", FileCategory.GEOMETRY)
        assert result["success"]
        assert os.path.exists(result["file_path"])

    @pytest.mark.unit
    def test_open_project(self, file_manager):
        create_result = file_manager.create_project("Test Project")
        result = file_manager.open_project(create_result["file_path"])
        assert result["success"]

    @pytest.mark.unit
    def test_search_projects(self, file_manager):
        file_manager.create_project("Geometry Project", FileCategory.GEOMETRY)
        file_manager.create_project("Algebra Project", FileCategory.ALGEBRA)

        search_filter = SearchFilter()
        search_filter.category = FileCategory.GEOMETRY.value
        results = file_manager.search_projects(search_filter)
        assert len(results) >= 1

    @pytest.mark.unit
    def test_get_recent_projects(self, file_manager):
        file_manager.create_project("Recent 1")
        file_manager.create_project("Recent 2")
        recent = file_manager.get_recent_projects(limit=5)
        assert len(recent) >= 2

    @pytest.mark.unit
    def test_duplicate_project_writes_canonical_schema(self, file_manager, temp_dir):
        from mathlab.data.project_schema import (
            PROJECT_SCHEMA_VERSION,
            engine_payload,
            read_project_file,
        )

        legacy_path = os.path.join(temp_dir, "legacy.mathlab")
        with open(legacy_path, "w", encoding="utf-8") as f:
            json.dump({"objects": {"p1": {"type": "Point", "name": "A"}}, "name_counter": {"P": 3}}, f)

        result = file_manager.duplicate_project(legacy_path, new_name="Copied")
        assert result["success"]
        loaded = read_project_file(result["new_path"])
        assert loaded["version"] == PROJECT_SCHEMA_VERSION
        assert loaded["name"] == "Copied"
        assert loaded["settings"]["name"] == "Copied"
        assert "created" in loaded["settings"]
        assert engine_payload(loaded)["name_counter"] == {"P": 3}

    @pytest.mark.unit
    def test_save_project_does_not_mutate_input(self, file_manager, temp_dir):
        from mathlab.data.project_schema import build_project

        path = os.path.join(temp_dir, "saved.mathlab")
        data = build_project(objects={"p1": {"type": "Point", "name": "A"}}, name="Demo")
        before = copy.deepcopy(data)
        assert file_manager.save_project(path, data)["success"]
        assert data == before

    @pytest.mark.unit
    def test_delete_project_backup_semantics(self, file_manager, temp_dir):
        path = file_manager.create_project("Backup Test")["file_path"]
        backup_path = path + ".backup"
        with open(backup_path, "w", encoding="utf-8") as f:
            f.write("old backup")

        assert file_manager.delete_project(path, keep_backup=False)["success"]
        assert not os.path.exists(path)
        assert os.path.exists(backup_path)

        path2 = file_manager.create_project("Backup Test 2")["file_path"]
        assert file_manager.delete_project(path2, keep_backup=True)["success"]
        assert not os.path.exists(path2)
        assert os.path.exists(path2 + ".backup")


class TestSearchFilter:
    """Tests for the SearchFilter matching predicates."""

    @pytest.mark.unit
    def test_matches_query(self):
        filter = SearchFilter()
        filter.query = "test"
        entry = {"name": "test_project", "category": "geometry"}
        assert filter.matches(entry)

    @pytest.mark.unit
    def test_matches_category(self):
        filter = SearchFilter()
        filter.category = "geometry"
        entry = {"name": "test", "category": "geometry"}
        assert filter.matches(entry)

    @pytest.mark.unit
    def test_matches_object_types(self):
        filter = SearchFilter()
        filter.object_types = ["Point", "Circle"]
        entry = {"name": "test", "object_types": ["Point", "Segment"]}
        assert filter.matches(entry)
