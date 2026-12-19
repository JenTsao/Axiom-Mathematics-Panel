"""标签页面板基类（P2 App Shell）：Sidebar / Inspector / Bottom 三区共用。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget


class TabbedPanel(QWidget):
    """带 key 语义的标签容器：封装 QTabWidget 的增删、切换与变更信号。"""

    tab_changed = Signal(str)

    def __init__(
        self,
        object_name: str,
        tabs_object_name: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._tabs = QTabWidget(self)
        self._tabs.setObjectName(tabs_object_name or f"{object_name}Tabs")
        self._tabs.setDocumentMode(True)
        layout.addWidget(self._tabs)

        self._keys: list[str] = []
        self._widgets: dict[str, QWidget] = {}
        self._current_key: str | None = None
        self._suppress = False
        self._tabs.currentChanged.connect(self._on_current_changed)

    def add_tab(self, key: str, title: str, widget: QWidget) -> None:
        """新增标签页；重复 key 抛出 ``ValueError``。"""
        if key in self._widgets:
            raise ValueError(f"duplicate tab key: {key}")
        self._keys.append(key)
        self._widgets[key] = widget
        self._tabs.addTab(widget, title)

    def _on_current_changed(self, index: int) -> None:
        if self._suppress or not (0 <= index < len(self._keys)):
            return
        key = self._keys[index]
        if key != self._current_key:
            self._current_key = key
            self.tab_changed.emit(key)

    def set_current(self, key: str, emit: bool = False) -> bool:
        """切换当前标签页；返回是否发生变化。``emit=True`` 时变化会发射信号。"""
        if key not in self._widgets or key == self._current_key:
            return False
        index = self._keys.index(key)
        if emit:
            self._tabs.setCurrentIndex(index)
            return True
        self._suppress = True
        try:
            self._tabs.setCurrentIndex(index)
        finally:
            self._suppress = False
        self._current_key = key
        return True

    def set_tab_title(self, key: str, title: str) -> None:
        if key in self._widgets:
            self._tabs.setTabText(self._keys.index(key), title)

    def current_key(self) -> str | None:
        return self._current_key

    def keys(self) -> list[str]:
        return list(self._keys)

    def widget(self, key: str) -> QWidget | None:
        return self._widgets.get(key)

    def tab_widget(self) -> QTabWidget:
        """返回底层 ``QTabWidget``（供 QSS / 测试访问）。"""
        return self._tabs

    def count(self) -> int:
        return len(self._keys)

    def clear_tabs(self) -> list[QWidget]:
        """移除全部标签页但不销毁控件，返回原页面控件列表。"""
        widgets = [self._widgets[key] for key in self._keys]
        self._suppress = True
        try:
            while self._tabs.count():
                self._tabs.removeTab(0)
            self._keys = []
            self._widgets = {}
            self._current_key = None
        finally:
            self._suppress = False
        return widgets
