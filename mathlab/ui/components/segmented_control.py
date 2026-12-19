"""分段切换控件组件（P1 底座）：互斥按钮组 + 键值信号。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget


class SegmentedControl(QWidget):
    """互斥分段按钮组；``changed`` 只在选中项真正变化时发射键值。"""

    changed = Signal(str)

    def __init__(
        self,
        items: list[tuple[str, str]] | list[str],
        current: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("mlSegmented")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)

        self._keys: list[str] = []
        self._buttons: dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._current: str = ""

        for item in items:
            if isinstance(item, tuple):
                key, label = str(item[0]), str(item[1])
            else:
                key = label = str(item)
            self._keys.append(key)
            button = QPushButton(label, self)
            button.setObjectName("mlSegmentedButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.clicked.connect(lambda _checked=False, k=key: self._handle_clicked(k))
            self._group.addButton(button)
            self._buttons[key] = button
            row.addWidget(button)

        if current is None and self._keys:
            current = self._keys[0]
        if current is not None:
            self.set_current(current)

    def _handle_clicked(self, key: str) -> None:
        if key != self._current:
            self._current = key
            self.changed.emit(key)

    def set_current(self, key: str, emit: bool = False) -> bool:
        """选中指定键；返回是否发生变化。``emit=True`` 时变化会发射 ``changed``。"""
        button = self._buttons.get(key)
        if button is None:
            return False
        changed = key != self._current
        self._current = key
        button.setChecked(True)
        if emit and changed:
            self.changed.emit(key)
        return changed

    def current_key(self) -> str:
        return self._current

    def keys(self) -> list[str]:
        return list(self._keys)

    def count(self) -> int:
        return len(self._keys)

    def button(self, key: str) -> QPushButton | None:
        return self._buttons.get(key)
