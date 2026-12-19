"""空状态组件（P1 底座）：标题 + 说明 + 可选行动按钮。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class EmptyState(QWidget):
    """空数据 / 空结果占位；样式由 ``QWidget#mlEmptyState`` 系列规则提供。"""

    action_clicked = Signal()

    def __init__(
        self,
        title: str = "",
        description: str = "",
        action_text: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("mlEmptyState")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._title_label = QLabel(title, self)
        self._title_label.setObjectName("mlEmptyTitle")
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_label.setWordWrap(True)
        self._title_label.setVisible(bool(title))
        layout.addWidget(self._title_label)

        self._description_label = QLabel(description, self)
        self._description_label.setObjectName("mlEmptyDescription")
        self._description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._description_label.setWordWrap(True)
        self._description_label.setVisible(bool(description))
        layout.addWidget(self._description_label)

        self._action_button = QPushButton(action_text, self)
        self._action_button.setObjectName("mlEmptyAction")
        self._action_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._action_button.setVisible(bool(action_text))
        self._action_button.clicked.connect(lambda: self.action_clicked.emit())
        layout.addWidget(self._action_button, 0, Qt.AlignmentFlag.AlignCenter)

    def set_title(self, text: str) -> None:
        self._title_label.setText(text)
        self._title_label.setVisible(bool(text))

    def set_description(self, text: str) -> None:
        self._description_label.setText(text)
        self._description_label.setVisible(bool(text))

    def set_action_text(self, text: str) -> None:
        self._action_button.setText(text)
        self._action_button.setVisible(bool(text))

    def action_button(self) -> QPushButton:
        return self._action_button
