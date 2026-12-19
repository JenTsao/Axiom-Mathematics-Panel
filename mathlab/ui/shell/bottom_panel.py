"""底部面板（P2 App Shell）：承载 Python 控制台 / 数学控制台。"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from .tabbed_panel import TabbedPanel


class BottomPanel(TabbedPanel):
    """底部终端区：标签页切换 Python 控制台与数学控制台。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("mlShellBottom", tabs_object_name="mlShellBottomTabs", parent=parent)
