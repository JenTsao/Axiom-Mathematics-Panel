"""列表行组件（P1 底座）：标题 / 副标题 / 尾部槽，支持鼠标与键盘激活。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ._style import set_dynamic_property


class ListRow(QFrame):
    """可聚焦、可点击的列表行；样式由 ``QFrame#mlListRow`` 系列规则提供。"""

    clicked = Signal()

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlListRow")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setProperty("selected", "false")

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(2)
        self._title_label = QLabel(title, self)
        self._title_label.setObjectName("mlListRowTitle")
        text_column.addWidget(self._title_label)
        self._subtitle_label = QLabel(subtitle, self)
        self._subtitle_label.setObjectName("mlListRowSubtitle")
        self._subtitle_label.setVisible(bool(subtitle))
        text_column.addWidget(self._subtitle_label)
        row.addLayout(text_column, 1)

        self._trailing_layout = QHBoxLayout()
        self._trailing_layout.setContentsMargins(0, 0, 0, 0)
        self._trailing_layout.setSpacing(4)
        row.addLayout(self._trailing_layout)

    def set_title(self, text: str) -> None:
        self._title_label.setText(text)
        self.setAccessibleName(text)

    def set_subtitle(self, text: str) -> None:
        self._subtitle_label.setText(text)
        self._subtitle_label.setVisible(bool(text))

    def set_selected(self, selected: bool) -> None:
        set_dynamic_property(self, "selected", "true" if selected else "false")

    def is_selected(self) -> bool:
        return str(self.property("selected")) == "true"

    def set_trailing_widget(self, widget: QWidget | None) -> None:
        """替换行尾控件（如 Badge / IconButton）。"""
        while self._trailing_layout.count():
            item = self._trailing_layout.takeAt(0)
            old = item.widget()
            if old is not None:
                old.setParent(None)
                old.deleteLater()
        if widget is not None:
            self._trailing_layout.addWidget(widget)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)
