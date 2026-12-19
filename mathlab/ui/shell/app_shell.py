"""App Shell（P2）：Activity Bar + Sidebar + WorkspaceStack + BottomPanel + Inspector。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QWidget

from mathlab.utils.i18n_manager import t

from .activity_bar import ActivityBar
from .bottom_panel import BottomPanel
from .inspector_panel import InspectorPanel
from .sidebar_panel import SidebarPanel
from .workspace_stack import WorkspaceStack


class AppShell(QWidget):
    """现代外壳：以 Activity Bar 切换中央工作区，三侧区域以标签页承载。"""

    workspace_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlAppShell")

        self.activity_bar = ActivityBar(self)
        self.sidebar = SidebarPanel(self)
        self.workspace_stack = WorkspaceStack(self)
        self.bottom_panel = BottomPanel(self)
        self.inspector = InspectorPanel(self)

        self._workspace_title_keys: dict[str, str] = {}
        self._tab_title_keys: dict[str, dict[str, str]] = {"sidebar": {}, "inspector": {}, "bottom": {}}

        self._vertical_splitter = QSplitter(Qt.Orientation.Vertical, self)
        self._vertical_splitter.setObjectName("mlShellVerticalSplitter")
        self._vertical_splitter.setChildrenCollapsible(False)
        self._vertical_splitter.addWidget(self.workspace_stack)
        self._vertical_splitter.addWidget(self.bottom_panel)
        self._vertical_splitter.setStretchFactor(0, 3)
        self._vertical_splitter.setStretchFactor(1, 1)

        self._horizontal_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._horizontal_splitter.setObjectName("mlShellSplitter")
        self._horizontal_splitter.setChildrenCollapsible(False)
        self._horizontal_splitter.addWidget(self.sidebar)
        self._horizontal_splitter.addWidget(self._vertical_splitter)
        self._horizontal_splitter.addWidget(self.inspector)
        self._horizontal_splitter.setStretchFactor(0, 0)
        self._horizontal_splitter.setStretchFactor(1, 1)
        self._horizontal_splitter.setStretchFactor(2, 0)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.activity_bar)
        root.addWidget(self._horizontal_splitter, 1)

        self.activity_bar.workspace_changed.connect(self._on_activity_workspace_changed)
        self.workspace_stack.current_workspace_changed.connect(self._on_stack_workspace_changed)

    # ── 工作区 ────────────────────────────────────────────────────────────
    def add_workspace(
        self,
        key: str,
        title: str,
        widget: QWidget,
        icon: QIcon | None = None,
        title_key: str | None = None,
    ) -> None:
        """向中央工作区与 Activity Bar 同步注册一个工作区。"""
        self.workspace_stack.add_workspace(key, widget, title)
        self.activity_bar.add_item(key, title, tooltip=title, icon=icon)
        if title_key:
            self._workspace_title_keys[key] = title_key

    def set_workspace(self, key: str, emit: bool = False) -> bool:
        changed = self.workspace_stack.set_current(key, emit=emit)
        if changed and self.activity_bar.current_key() != key:
            self.activity_bar.set_current(key)
        return changed

    def current_workspace(self) -> str | None:
        return self.workspace_stack.current_key()

    def reset_to_defaults(self) -> None:
        """把工作区与三侧标签页恢复到首个页面。"""
        keys = self.workspace_stack.keys()
        if keys:
            self.set_workspace(keys[0])
        for panel in (self.sidebar, self.inspector, self.bottom_panel):
            panel_keys = panel.keys()
            if panel_keys:
                panel.set_current(panel_keys[0])

    def _on_activity_workspace_changed(self, key: str) -> None:
        self.workspace_stack.set_workspace(key, emit=True)

    def _on_stack_workspace_changed(self, key: str) -> None:
        if self.activity_bar.current_key() != key:
            self.activity_bar.set_current(key)
        self.workspace_changed.emit(key)

    # ── 三侧标签面板 ──────────────────────────────────────────────────────
    def add_sidebar_tab(self, key: str, title: str, widget: QWidget, title_key: str | None = None) -> None:
        self.sidebar.add_tab(key, title, widget)
        if title_key:
            self._tab_title_keys["sidebar"][key] = title_key

    def add_inspector_tab(self, key: str, title: str, widget: QWidget, title_key: str | None = None) -> None:
        self.inspector.add_tab(key, title, widget)
        if title_key:
            self._tab_title_keys["inspector"][key] = title_key

    def add_bottom_tab(self, key: str, title: str, widget: QWidget, title_key: str | None = None) -> None:
        self.bottom_panel.add_tab(key, title, widget)
        if title_key:
            self._tab_title_keys["bottom"][key] = title_key

    # ── 维护 ──────────────────────────────────────────────────────────────
    def clear_contents(self) -> None:
        """清空五个区域的页面条目（控件保持存活，由调用方重新归属）。"""
        self.sidebar.clear_tabs()
        self.inspector.clear_tabs()
        self.bottom_panel.clear_tabs()
        self.workspace_stack.clear_workspaces()

    def retranslate_ui(self) -> None:
        """语言切换后按标题 key 刷新 Activity Bar 与三侧标签文本。"""
        for key, title_key in self._workspace_title_keys.items():
            title = t(title_key)
            self.activity_bar.set_item_text(key, title, tooltip=title)
        panels = (("sidebar", self.sidebar), ("inspector", self.inspector), ("bottom", self.bottom_panel))
        for region, panel in panels:
            for key, title_key in self._tab_title_keys[region].items():
                panel.set_tab_title(key, t(title_key))
