"""状态徽标组件（P1 底座）。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

from ._style import set_dynamic_property

_TONES = ("neutral", "accent", "success", "warning", "danger")


class Badge(QLabel):
    """小号状态标签；``tone`` 决定语义配色（由 QSS 属性选择器消费）。"""

    def __init__(self, text: str = "", tone: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("mlBadge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setProperty("tone", tone if tone in _TONES else "neutral")

    def set_tone(self, tone: str) -> None:
        set_dynamic_property(self, "tone", tone if tone in _TONES else "neutral")

    def tone(self) -> str:
        return str(self.property("tone"))
