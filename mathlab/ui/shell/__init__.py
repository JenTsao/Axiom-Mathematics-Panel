"""P2 App Shell（现代外壳）。

五个区域：ActivityBar（工作区导航）/ Sidebar（代数与函数探索器）/
WorkspaceStack（画布 / 笔记本 / GeoGebra / Jupyter / AI）/
BottomPanel（Python 控制台 / 数学控制台）/ InspectorPanel（属性 / 算法可视化）。

默认布局仍是经典 Dock（``ui_shell_mode="classic"``）；现代外壳由
``adapters.enable_modern_shell`` / ``disable_modern_shell`` 在运行时切换，
并通过 ``View`` 菜单动作或配置键持久化选择。
"""

from .activity_bar import ActivityBar
from .adapters import (
    ClassicSnapshot,
    capture_classic_snapshot,
    disable_modern_shell,
    enable_modern_shell,
    is_modern_shell_active,
)
from .app_shell import AppShell
from .bottom_panel import BottomPanel
from .inspector_panel import InspectorPanel
from .sidebar_panel import SidebarPanel
from .tabbed_panel import TabbedPanel
from .workspace_stack import WorkspaceStack

__all__ = [
    "ActivityBar",
    "AppShell",
    "BottomPanel",
    "ClassicSnapshot",
    "InspectorPanel",
    "SidebarPanel",
    "TabbedPanel",
    "WorkspaceStack",
    "capture_classic_snapshot",
    "disable_modern_shell",
    "enable_modern_shell",
    "is_modern_shell_active",
]
