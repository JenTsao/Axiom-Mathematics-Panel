"""图标按钮组件（P1 底座）：尺寸走 ICON_TOKENS，必须带可访问名称。"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QToolButton, QWidget

from mathlab.utils.theme_tokens import ICON_TOKENS

_SIZE_KEYS = ("xs", "sm", "md", "lg")


class IconButton(QToolButton):
    """纯图标按钮。

    Args:
        icon: 按钮图标（通常为带主题前景色的 SVG 图标）。
        tooltip: 悬停提示（同时作为 ``accessible_name`` 的兜底）。
        accessible_name: 无障碍名称；为空时回落到 ``tooltip``。
        size: ``xs / sm / md / lg``，图标边长取 ``ICON_TOKENS``，按钮边长 = 图标 + 12。
        checkable: 是否为切换按钮。
    """

    def __init__(
        self,
        icon: QIcon | None = None,
        tooltip: str = "",
        accessible_name: str = "",
        size: str = "md",
        checkable: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("mlIconButton")
        self._size_key = size if size in _SIZE_KEYS else "md"
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCheckable(bool(checkable))

        icon_px = ICON_TOKENS[f"icon.size.{self._size_key}"]
        self.setIconSize(QSize(icon_px, icon_px))
        self.setFixedSize(icon_px + 12, icon_px + 12)
        if icon is not None:
            self.setIcon(icon)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(accessible_name or tooltip)

    def set_icon(self, icon: QIcon) -> None:
        self.setIcon(icon)

    def size_key(self) -> str:
        return self._size_key
