"""左侧活动栏（P2 App Shell）：按工作区切换的纵向导航。"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QFrame, QToolButton, QVBoxLayout, QWidget

from mathlab.utils.theme_tokens import ICON_TOKENS


class ActivityBar(QFrame):
    """纵向工作区导航栏。

    每个条目是一个可勾选的 ``QToolButton``（对象名 ``mlActivityButton``），
    在同一个互斥按钮组内管理；只有当前工作区键真正变化时才发射
    ``workspace_changed``，避免程序同步选中态时产生回流信号。
    """

    workspace_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlActivityBar")
        self.setFrameShape(QFrame.Shape.NoFrame)

        self._buttons: dict[str, QToolButton] = {}
        self._current_key: str | None = None

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 8, 4, 8)
        self._layout.setSpacing(4)
        self._layout.addStretch(1)

    def add_item(self, key: str, text: str, tooltip: str = "", icon: QIcon | None = None) -> QToolButton:
        """新增一个导航条目；同键幂等返回既有按钮。"""
        if key in self._buttons:
            return self._buttons[key]

        button = QToolButton(self)
        button.setObjectName("mlActivityButton")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.setText(text)
        button.setToolTip(tooltip or text)
        button.setAccessibleName(tooltip or text)
        button.setProperty("workspaceKey", key)

        if icon is not None and not icon.isNull():
            icon_px = ICON_TOKENS["icon.size.md"]
            button.setIcon(icon)
            button.setIconSize(QSize(icon_px, icon_px))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        else:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)

        button.clicked.connect(lambda _checked=False, k=key: self._on_button_clicked(k))
        self._group.addButton(button)
        self._buttons[key] = button
        # 末尾恒为弹簧，新条目插在它前面
        self._layout.insertWidget(self._layout.count() - 1, button)

        if self._current_key is None:
            self.set_current(key)
        return button

    def _on_button_clicked(self, key: str) -> None:
        if key == self._current_key:
            return
        self._current_key = key
        self.workspace_changed.emit(key)

    def set_current(self, key: str, emit: bool = False) -> bool:
        """选中指定条目；返回当前键是否发生变化。"""
        button = self._buttons.get(key)
        if button is None:
            return False
        changed = key != self._current_key
        self._current_key = key
        if not button.isChecked():
            button.setChecked(True)
        if changed and emit:
            self.workspace_changed.emit(key)
        return changed

    def set_item_text(self, key: str, text: str, tooltip: str = "") -> None:
        """刷新条目文案（语言切换时使用）。"""
        button = self._buttons.get(key)
        if button is None:
            return
        button.setText(text)
        hint = tooltip or text
        button.setToolTip(hint)
        button.setAccessibleName(hint)

    def current_key(self) -> str | None:
        return self._current_key

    def keys(self) -> list[str]:
        return list(self._buttons)

    def button(self, key: str) -> QToolButton | None:
        return self._buttons.get(key)

    def count(self) -> int:
        return len(self._buttons)
