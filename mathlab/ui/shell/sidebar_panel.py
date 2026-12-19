"""左侧边栏（P2 App Shell）：承载代数 / 函数探索器等导航型面板。"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from .tabbed_panel import TabbedPanel


class SidebarPanel(TabbedPanel):
    """外侧左栏：标签页切换代数面板与函数探索器。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("mlShellSidebar", tabs_object_name="mlShellSidebarTabs", parent=parent)
