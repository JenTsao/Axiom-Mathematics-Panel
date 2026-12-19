"""区块标题组件（P1 底座）：标题 + 右侧可选操作槽。"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget


class SectionHeader(QWidget):
    """轻量区块标题行；样式由 ``QLabel#mlSectionTitle`` 提供。"""

    def __init__(self, title: str = "", action_widget: QWidget | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlSectionHeader")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self._title_label = QLabel(title, self)
        self._title_label.setObjectName("mlSectionTitle")
        row.addWidget(self._title_label, 1)

        self._action_layout = QHBoxLayout()
        self._action_layout.setContentsMargins(0, 0, 0, 0)
        self._action_layout.setSpacing(4)
        row.addLayout(self._action_layout)

        if action_widget is not None:
            self.set_action_widget(action_widget)

    def set_title(self, text: str) -> None:
        self._title_label.setText(text)

    def title(self) -> str:
        return self._title_label.text()

    def set_action_widget(self, widget: QWidget | None) -> None:
        """替换右侧操作控件（传 None 清空）。"""
        while self._action_layout.count():
            item = self._action_layout.takeAt(0)
            old = item.widget()
            if old is not None:
                old.setParent(None)
                old.deleteLater()
        if widget is not None:
            self._action_layout.addWidget(widget)
