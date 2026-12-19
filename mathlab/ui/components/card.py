"""基础卡片容器组件（P1 底座）。"""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class Card(QFrame):
    """中性表面卡片：可选标题 / 副标题 + 垂直内容区。

    样式由 ``ui/qss/60_components.qss`` 的 ``QFrame#mlCard`` 系列规则提供。
    """

    def __init__(self, title: str = "", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlCard")
        self.setFrameShape(QFrame.Shape.NoFrame)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 16, 16, 16)
        self._root.setSpacing(12)

        self._title_label: QLabel | None = None
        self._subtitle_label: QLabel | None = None
        self._header: QWidget | None = None
        if title or subtitle:
            self._ensure_header(title, subtitle)

        self._body = QVBoxLayout()
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(8)
        self._root.addLayout(self._body)

    def _ensure_header(self, title: str = "", subtitle: str = "") -> None:
        if self._header is None:
            self._header = QWidget(self)
            self._header.setObjectName("mlCardHeader")
            header_layout = QVBoxLayout(self._header)
            header_layout.setContentsMargins(0, 0, 0, 0)
            header_layout.setSpacing(2)

            self._title_label = QLabel(title, self._header)
            self._title_label.setObjectName("mlCardTitle")
            header_layout.addWidget(self._title_label)

            self._subtitle_label = QLabel(subtitle, self._header)
            self._subtitle_label.setObjectName("mlCardSubtitle")
            self._subtitle_label.setVisible(bool(subtitle))
            header_layout.addWidget(self._subtitle_label)

            self._root.insertWidget(0, self._header)
        else:
            if title and self._title_label is not None:
                self._title_label.setText(title)
            if subtitle and self._subtitle_label is not None:
                self._subtitle_label.setText(subtitle)
                self._subtitle_label.setVisible(True)

    def add_widget(self, widget: QWidget) -> None:
        """向卡片内容区追加控件。"""
        self._body.addWidget(widget)

    def add_layout(self, layout) -> None:
        """向卡片内容区追加布局。"""
        self._body.addLayout(layout)

    def add_stretch(self, stretch: int = 1) -> None:
        self._body.addStretch(stretch)

    def body_layout(self) -> QVBoxLayout:
        """返回内容区布局（供调用方做精细排布）。"""
        return self._body

    def set_title(self, text: str) -> None:
        self._ensure_header(title=text)
        assert self._title_label is not None
        self._title_label.setText(text)

    def set_subtitle(self, text: str) -> None:
        self._ensure_header(subtitle=text)
        assert self._subtitle_label is not None
        self._subtitle_label.setText(text)
        self._subtitle_label.setVisible(bool(text))

    def title(self) -> str:
        return self._title_label.text() if self._title_label is not None else ""

    def subtitle(self) -> str:
        return self._subtitle_label.text() if self._subtitle_label is not None else ""
