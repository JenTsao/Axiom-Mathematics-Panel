"""工作区堆栈（P2 App Shell）：中央主工作区的一次只显示一个页面。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QWidget


class WorkspaceStack(QStackedWidget):
    """按 key 管理中央工作区页面（画布 / 笔记本 / GeoGebra / Jupyter / AI）。"""

    current_workspace_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mlWorkspaceStack")
        self._keys: list[str] = []
        self._widgets: dict[str, QWidget] = {}
        self._current_key: str | None = None
        self._suppress = False
        self.currentChanged.connect(self._on_current_changed)

    def add_workspace(self, key: str, widget: QWidget, title: str = "") -> None:
        """注册并添加一个工作区页面；重复 key 抛出 ``ValueError``。"""
        if key in self._widgets:
            raise ValueError(f"duplicate workspace key: {key}")
        if title:
            widget.setAccessibleName(title)
        self._keys.append(key)
        self._widgets[key] = widget
        self.addWidget(widget)

    def _on_current_changed(self, index: int) -> None:
        if self._suppress or not (0 <= index < len(self._keys)):
            return
        key = self._keys[index]
        if key != self._current_key:
            self._current_key = key
            self.current_workspace_changed.emit(key)

    def set_workspace(self, key: str, emit: bool = False) -> bool:
        """切换当前工作区；返回是否发生变化。``emit=True`` 时变化会发射信号。"""
        widget = self._widgets.get(key)
        if widget is None or key == self._current_key:
            return False
        if emit:
            self.setCurrentWidget(widget)
            return True
        self._suppress = True
        try:
            self.setCurrentWidget(widget)
        finally:
            self._suppress = False
        self._current_key = key
        return True

    def set_current(self, key: str, emit: bool = False) -> bool:
        """``set_workspace`` 的统一别名（供会话恢复与通用面板协议复用）。"""
        return self.set_workspace(key, emit=emit)

    def current_key(self) -> str | None:
        return self._current_key

    def keys(self) -> list[str]:
        return list(self._keys)

    def workspace(self, key: str) -> QWidget | None:
        return self._widgets.get(key)

    def clear_workspaces(self) -> list[QWidget]:
        """移除全部页面但不销毁控件，返回原页面控件列表。"""
        widgets = [self._widgets[key] for key in self._keys]
        self._suppress = True
        try:
            for widget in widgets:
                self.removeWidget(widget)
            self._keys = []
            self._widgets = {}
            self._current_key = None
        finally:
            self._suppress = False
        return widgets
