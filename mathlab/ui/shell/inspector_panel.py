"""右侧检查器（P2 App Shell）：承载属性面板 / 算法可视化。"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from .tabbed_panel import TabbedPanel


class InspectorPanel(TabbedPanel):
    """右侧检查器：标签页切换属性与算法可视化面板。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("mlShellInspector", tabs_object_name="mlShellInspectorTabs", parent=parent)
