"""加载状态组件（P1 底座）：不确定进度条 + 说明文案。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget


class LoadingState(QWidget):
    """轻量加载占位；进度条为不确定模式（range 0,0），由 QSS 统一着色。"""

    def __init__(self, message: str = "", running: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlLoadingState")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._bar = QProgressBar(self)
        self._bar.setObjectName("mlLoadingBar")
        self._bar.setRange(0, 0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(4)
        self._bar.setMaximumWidth(240)
        layout.addWidget(self._bar, 0, Qt.AlignmentFlag.AlignCenter)

        self._message_label = QLabel(message, self)
        self._message_label.setObjectName("mlLoadingMessage")
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message_label.setWordWrap(True)
        layout.addWidget(self._message_label)

        self._running = bool(running)
        self._bar.setVisible(self._running)
        self._message_label.setVisible(bool(message))
        self.setAccessibleName(message or "Loading")

    def set_message(self, text: str) -> None:
        self._message_label.setText(text)
        self._message_label.setVisible(bool(text))
        self.setAccessibleName(text or "Loading")

    def set_running(self, running: bool) -> None:
        """切换运行态：停止时隐藏进度条（保留文案供调用方改写为结果）。"""
        self._running = bool(running)
        self._bar.setVisible(self._running)

    def is_running(self) -> bool:
        return self._running

    def message(self) -> str:
        return self._message_label.text()
