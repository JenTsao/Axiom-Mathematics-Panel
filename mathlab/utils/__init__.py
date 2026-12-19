from .helpers import (
    clamp,
    distance,
    format_number,
    generate_id,
    lerp,
    midpoint,
    normalize_vector,
    parse_coordinates,
)
from .i18n_manager import SUPPORTED_LANGUAGES, I18nManager, get_i18n, t
from .logger import LOG_DIR, LOG_FILE, get_logger, setup_logger
from .theme_manager import THEMES, get_current_theme, get_theme_colors, set_theme

# latex_renderer 依赖 sympy / matplotlib，导入成本高；仅在真正访问这些
# 符号时按需加载，避免 `from mathlab.utils.logger import ...` 触发整条重依赖链。
_LATEX_EXPORTS = {
    "export_canvas_to_latex",
    "format_angle",
    "format_circle",
    "format_equation",
    "format_line",
    "format_point",
    "format_polygon",
    "format_segment",
    "format_solution",
    "render_expression",
}


def __getattr__(name):
    if name in _LATEX_EXPORTS:
        from . import latex_renderer

        return getattr(latex_renderer, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "lerp",
    "clamp",
    "distance",
    "midpoint",
    "normalize_vector",
    "format_number",
    "parse_coordinates",
    "generate_id",
    "render_expression",
    "format_point",
    "format_segment",
    "format_circle",
    "format_line",
    "format_angle",
    "format_polygon",
    "format_equation",
    "format_solution",
    "export_canvas_to_latex",
    "THEMES",
    "set_theme",
    "get_current_theme",
    "get_theme_colors",
    "I18nManager",
    "get_i18n",
    "t",
    "SUPPORTED_LANGUAGES",
    "setup_logger",
    "get_logger",
    "LOG_DIR",
    "LOG_FILE",
]
