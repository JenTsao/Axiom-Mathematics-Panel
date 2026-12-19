"""MathLab 基础组件库（P1 底座）。

首批 9 个高频组件，全部满足：
- 样式只走 ``mathlab/ui/qss/60_components.qss`` 的 ``ml*`` 命名空间（token 驱动，三主题自适应）；
- Python 侧零内联样式、零硬编码色值；
- 文本由调用方传入（组件不硬编码文案，天然支持 i18n）；
- 可访问性基线：纯图标按钮带 tooltip / accessibleName，列表行可键盘聚焦。

用法::

    from mathlab.ui.components import Card, EmptyState, Field, IconButton, SegmentedControl
"""

from .badge import Badge
from .card import Card
from .empty_state import EmptyState
from .field import Field
from .icon_button import IconButton
from .list_row import ListRow
from .loading_state import LoadingState
from .section_header import SectionHeader
from .segmented_control import SegmentedControl

__all__ = [
    "Badge",
    "Card",
    "EmptyState",
    "Field",
    "IconButton",
    "ListRow",
    "LoadingState",
    "SectionHeader",
    "SegmentedControl",
]
