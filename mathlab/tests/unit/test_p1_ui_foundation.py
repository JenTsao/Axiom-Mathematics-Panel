"""P1 UI 底座守护测试。

四块内容（对应 P1 底座交付）：
1. 设计 token 补全：图标尺寸 / 层级 / 三主题阴影 + 校验函数；
2. QSS 多文件模板：``mathlab/ui/qss/*.qss`` 拆分、拼接顺序、零占位符残留、零硬编码色值；
3. WebEngine 主题桥：``utils.theme_bridge`` 生成 CSS 变量与注入脚本、
   ``ui.web_theme`` 推送辅助、四类 WebEngine 宿主接入（OmniBar / Monaco / Jupyter / ECharts）；
4. 基础组件库：``mathlab/ui/components`` 9 个组件的构造、行为、无障碍基线、
   零内联样式约束，以及三主题组件画廊截图基线。
"""

from __future__ import annotations

import json
import re
import types
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from mathlab.ui.components import (
    Badge,
    Card,
    EmptyState,
    Field,
    IconButton,
    ListRow,
    LoadingState,
    SectionHeader,
    SegmentedControl,
)
from mathlab.utils import theme_bridge
from mathlab.utils.theme_manager import (
    QSS_TEMPLATE_DIR,
    QSS_TEMPLATE_FILE,
    QSS_TEMPLATE_FILES,
    get_current_theme,
    list_qss_template_files,
    render_qss,
    set_theme,
)
from mathlab.utils.theme_tokens import (
    ELEVATION_TOKENS,
    ICON_TOKENS,
    THEME_TOKENS,
    ZINDEX_TOKENS,
    elevation_shadow,
    flat_tokens,
    validate_design_tokens,
    validate_theme_tokens,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UI_DIR = _REPO_ROOT / "mathlab" / "ui"
_COMPONENTS_DIR = _UI_DIR / "components"
_QSS_DIR = _UI_DIR / "qss"
_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z0-9_]+)\}")
_COLOR_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")
_RGBA_RE = re.compile(r"\brgba?\(", re.IGNORECASE)


def _unique_pixel_count(img, step: int = 8) -> int:
    colors = set()
    for y in range(0, img.height(), step):
        for x in range(0, img.width(), step):
            colors.add(img.pixel(x, y))
    return len(colors)


def _pixel_diff_ratio(img_a, img_b, step: int = 8) -> float:
    assert img_a.size() == img_b.size()
    total = 0
    diff = 0
    for y in range(0, img_a.height(), step):
        for x in range(0, img_a.width(), step):
            total += 1
            if img_a.pixel(x, y) != img_b.pixel(x, y):
                diff += 1
    return diff / max(1, total)


# ── 1. 设计 Token 补全 ───────────────────────────────────────────────────────


@pytest.mark.unit
def test_design_tokens_validate_clean():
    assert validate_theme_tokens() == []
    assert validate_design_tokens() == []


@pytest.mark.unit
def test_icon_and_zindex_tokens_baseline():
    assert set(ICON_TOKENS) == {
        "icon.size.xs",
        "icon.size.sm",
        "icon.size.md",
        "icon.size.lg",
        "icon.size.xl",
    }
    assert list(ICON_TOKENS.values()) == sorted(ICON_TOKENS.values())
    assert ICON_TOKENS["icon.size.md"] == 20

    z_values = list(ZINDEX_TOKENS.values())
    assert z_values == sorted(z_values) and len(set(z_values)) == len(z_values)
    assert ZINDEX_TOKENS["base"] < ZINDEX_TOKENS["toast"] < ZINDEX_TOKENS["tooltip"]


@pytest.mark.unit
def test_elevation_tokens_are_theme_symmetric_and_copied():
    reference = set(ELEVATION_TOKENS["dark"])
    assert reference == {"sm", "md", "lg"}
    for theme_name, levels in ELEVATION_TOKENS.items():
        assert set(levels) == reference, f"{theme_name} 阴影层级不一致"

    shadow = elevation_shadow("md", "dark")
    assert shadow == ELEVATION_TOKENS["dark"]["md"]
    shadow["blur"] = 999  # 必须是副本，不能污染 SSOT
    assert ELEVATION_TOKENS["dark"]["md"]["blur"] != 999
    assert elevation_shadow("md", "no-such-theme") == ELEVATION_TOKENS["dark"]["md"]
    assert elevation_shadow("no-such-level", "light") == ELEVATION_TOKENS["light"]["md"]


# ── 2. QSS 多文件模板 ───────────────────────────────────────────────────────


@pytest.mark.unit
def test_qss_template_split_layout():
    assert Path(QSS_TEMPLATE_DIR).is_dir(), "QSS 多文件模板目录缺失"
    names = [Path(p).name for p in list_qss_template_files()]
    assert names == [
        "00_base.qss",
        "10_shell.qss",
        "20_pages.qss",
        "30_panels.qss",
        "40_overlays.qss",
        "50_panel_components.qss",
        "60_components.qss",
        "70_shell.qss",
    ]
    assert tuple(list_qss_template_files()) == QSS_TEMPLATE_FILES
    assert Path(QSS_TEMPLATE_FILE).is_file(), "兼容别名 QSS_TEMPLATE_FILE 应指向存在的模板"
    assert not (_UI_DIR / "styles.qss").exists(), "旧单文件模板应已下线，避免两套真源"


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark", "sepia"])
def test_render_qss_merges_all_files_without_residue(theme):
    qss = render_qss(theme)
    assert "${" not in qss
    assert len(qss) > 2000
    # 每个拆分文件贡献一个标志性选择器，确认全部参与渲染
    for marker in (
        "QMainWindow, QDialog",  # 00_base
        "QMenuBar",  # 10_shell
        "QDialog#preferencesDialog",  # 20_pages
        "QLabel#section_label",  # 30_panels
        "QFrame#toastCard",  # 40_overlays
        "QLabel#floatingBubbleLabel",  # 50_panel_components
        "QFrame#mlCard",  # 60_components
        "QFrame#mlActivityBar",  # 70_shell
    ):
        assert marker in qss, f"{theme} 渲染结果缺少 {marker}"


@pytest.mark.unit
def test_qss_templates_have_no_raw_colors_and_only_known_tokens():
    known_flat = set(flat_tokens(THEME_TOKENS["dark"]))
    for path in sorted(_QSS_DIR.glob("*.qss")):
        text = path.read_text(encoding="utf-8")
        placeholders = set(_PLACEHOLDER_RE.findall(text))
        unknown = placeholders - known_flat
        assert not unknown, f"{path.name} 引用了未知 token: {sorted(unknown)}"
        assert not _COLOR_HEX_RE.findall(text), f"{path.name} 出现硬编码 HEX"
        assert not _RGBA_RE.findall(text), f"{path.name} 出现硬编码 rgba()"


# ── 3. WebEngine 主题桥 ─────────────────────────────────────────────────────


class _FakePage:
    def __init__(self) -> None:
        self.scripts: list[str] = []

    def runJavaScript(self, script: str) -> None:  # noqa: N802 (Qt 命名)
        self.scripts.append(script)


class _FakeWebView:
    def __init__(self, page: _FakePage) -> None:
        self._page = page

    def page(self) -> _FakePage:
        return self._page


@pytest.mark.unit
def test_token_to_css_var_naming():
    assert theme_bridge.token_to_css_var("bg.base") == "--ml-bg-base"
    assert theme_bridge.token_to_css_var("fg.onAccent") == "--ml-fg-onaccent"
    assert theme_bridge.token_to_css_var("radius.md") == "--ml-radius-md"


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark", "sepia"])
def test_css_variables_cover_all_tokens(theme):
    variables = theme_bridge.css_variables(theme)
    # 全部颜色 token 必须逐一映射且值一致
    for key, value in THEME_TOKENS[theme].items():
        var = theme_bridge.token_to_css_var(key)
        assert variables[var] == value, f"{theme}: {key} 未正确映射到 {var}"
    # 非颜色 token 抽样
    assert variables["--ml-radius-md"] == "8px"
    assert variables["--ml-space-2"] == "8px"
    assert variables["--ml-icon-size-md"] == "20px"
    assert variables["--ml-zindex-toast"] == "60"
    assert variables["--ml-motion-fast"] == "120ms"
    assert variables["--ml-elevation-md"].startswith("0px 4px 16px")
    assert "rgba(" in variables["--ml-elevation-md"]
    # 命名不冲突：字号与图标尺寸是两个变量
    assert variables["--ml-size-md"] != variables["--ml-icon-size-md"]

    css = theme_bridge.build_css_variables(theme)
    assert css.startswith(":root {") and css.rstrip().endswith("}")
    assert f"--ml-bg-base: {THEME_TOKENS[theme]['bg.base']};" in css


@pytest.mark.unit
def test_css_variables_unknown_theme_falls_back_to_dark():
    assert theme_bridge.css_variables("neon-pink") == theme_bridge.css_variables("dark")
    assert theme_bridge.resolve_theme_name(None) == "dark"


@pytest.mark.unit
def test_theme_injection_script_contract():
    script = theme_bridge.build_theme_injection_script("sepia")
    assert theme_bridge.STYLE_ELEMENT_ID in script
    assert theme_bridge.THEME_ATTR in script
    assert theme_bridge.THEME_EVENT in script
    assert theme_bridge.THEME_HOOK in script
    assert '"sepia"' in script
    assert f"--ml-bg-base: {THEME_TOKENS['sepia']['bg.base']};" in script
    # 幂等：按 id 查找并复用同一个 style 元素
    assert "document.getElementById(styleId)" in script
    # 未知主题回落到 dark
    assert theme_bridge.build_theme_injection_script("bogus") == theme_bridge.build_theme_injection_script("dark")


@pytest.mark.unit
def test_push_theme_to_page_and_inject_css():
    from mathlab.ui.web_theme import inject_css_to_page, push_theme_to_page

    page = _FakePage()
    assert push_theme_to_page(page, "light") is True
    assert len(page.scripts) == 1
    assert "--ml-bg-base: #FFFFFF;" in page.scripts[0]
    assert theme_bridge.THEME_HOOK in page.scripts[0]

    assert push_theme_to_page(None, "light") is False
    assert push_theme_to_page(object(), "light") is False

    assert inject_css_to_page(page, "body { color: var(--ml-fg-primary); }", "demo_style") is True
    assert "demo_style" in page.scripts[-1]
    assert "var(--ml-fg-primary)" in page.scripts[-1]
    assert inject_css_to_page(None, "x", "id") is False


@pytest.mark.unit
def test_web_pages_and_hosts_reference_theme_bridge():
    resources = _REPO_ROOT / "mathlab" / "resources"
    echarts_html = _REPO_ROOT / "mathlab" / "plugins" / "echarts_viewer" / "web" / "index.html"
    for page in (resources / "omni_bar.html", resources / "monaco.html", echarts_html):
        text = page.read_text(encoding="utf-8")
        assert "var(--ml-" in text, f"{page.name} 未接入 Web 主题变量"

    ts_source = (resources / "web_src" / "mathlab_editor.ts").read_text(encoding="utf-8")
    assert "applyTheme(themeName: string)" in ts_source
    assert "__mathlabApplyTheme" in ts_source
    assert "defineTheme('mathlab-dynamic'" in ts_source

    echarts_text = echarts_html.read_text(encoding="utf-8")
    assert "__mathlabApplyTheme" in echarts_text
    assert "function mlVar(" in echarts_text

    for rel in ("omni_bar.py", "code_editor.py", "jupyter_panel.py"):
        text = (_UI_DIR / rel).read_text(encoding="utf-8")
        assert "push_theme_to_page" in text, f"{rel} 未接入 Web 主题桥"
        assert "theme_signals.theme_changed" in text, f"{rel} 未订阅主题切换"


@pytest.mark.unit
def test_jupyter_panel_theme_methods_with_fake_page():
    import mathlab.ui.jupyter_panel as jp

    page = _FakePage()
    fake_self = types.SimpleNamespace(_browser=_FakeWebView(page))
    assert jp.JupyterPanel._push_theme(fake_self, "light") is True
    assert theme_bridge.STYLE_ELEMENT_ID in page.scripts[-1]
    assert jp.JupyterPanel._inject_layout_css(fake_self) is True
    assert "var(--ml-bg-canvas)" in page.scripts[-1]
    # 布局 CSS 中不得写死颜色（三主题只靠变量）
    stripped = jp._JUPYTER_LAYOUT_CSS.replace("#jp-", "")
    assert "#" not in stripped.replace("!", "")
    assert jp.JupyterPanel._push_theme(types.SimpleNamespace(), "light") is False


@pytest.mark.unit
def test_echarts_plugin_theme_methods_with_fake_page():
    from mathlab.plugins.echarts_viewer.main import EChartsViewerPlugin

    plugin = EChartsViewerPlugin.__new__(EChartsViewerPlugin)
    page = _FakePage()
    plugin.web_view = _FakeWebView(page)

    plugin._on_web_load_finished(False)
    assert page.scripts == []
    plugin._on_web_load_finished(True)
    assert len(page.scripts) == 1
    assert theme_bridge.STYLE_ELEMENT_ID in page.scripts[0]

    plugin._on_theme_changed("sepia")
    assert len(page.scripts) == 2
    assert '"sepia"' in page.scripts[1]
    # 未初始化 web_view 时安全空转
    assert EChartsViewerPlugin._push_theme(EChartsViewerPlugin.__new__(EChartsViewerPlugin), "dark") is False


# ── 4. 基础组件库 ───────────────────────────────────────────────────────────


@pytest.mark.qt
def test_omni_bar_theme_handler_is_safe_before_lazy_init(qtbot):
    from mathlab.ui.omni_bar import OmniBar

    bar = OmniBar(lazy=True)
    qtbot.addWidget(bar)
    assert bar.web_view is None
    bar._on_theme_changed("light")  # 不应抛异常
    assert bar._push_theme() is False


@pytest.mark.qt
def test_components_construct_without_inline_styles(qtbot):
    card = Card("标题", "副标题")
    qtbot.addWidget(card)
    assert card.objectName() == "mlCard"
    assert card.title() == "标题" and card.subtitle() == "副标题"
    child = QLabel("body")
    card.add_widget(child)
    assert card.body_layout().count() == 1
    card.set_title("新标题")
    card.set_subtitle("")
    assert card.title() == "新标题" and card.subtitle() == ""

    header = SectionHeader("区块")
    qtbot.addWidget(header)
    assert header.title() == "区块"
    action = QLabel("action")
    header.set_action_widget(action)
    assert action.parent() is not None
    header.set_action_widget(None)

    badge = Badge("完成", tone="success")
    qtbot.addWidget(badge)
    assert badge.tone() == "success"
    badge.set_tone("danger")
    assert badge.tone() == "danger"
    badge.set_tone("invalid-tone")
    assert badge.tone() == "neutral"

    loading = LoadingState("加载中…")
    qtbot.addWidget(loading)
    assert loading.is_running() is True
    assert loading.message() == "加载中…"
    loading.set_message("即将完成")
    loading.set_running(False)
    assert loading.is_running() is False and loading.message() == "即将完成"

    line_edit = QLineEdit()
    field = Field("表达式", line_edit, helper="支持 x / sin(x)")
    qtbot.addWidget(field)
    assert field.input_widget() is line_edit
    assert field.line_edit() is line_edit
    assert field.label_widget().buddy() is line_edit
    assert line_edit.accessibleName() == "表达式"
    field.set_error("语法错误")
    assert field.helper_text() == "语法错误"
    assert field._helper_label.property("state") == "error"
    field.clear_error()
    assert field._helper_label.property("state") == "normal"

    icon_button = IconButton(icon=QIcon(), tooltip="运行", size="sm")
    qtbot.addWidget(icon_button)
    assert icon_button.objectName() == "mlIconButton"
    assert icon_button.toolTip() == "运行"
    assert icon_button.accessibleName() == "运行"
    assert icon_button.iconSize().width() == ICON_TOKENS["icon.size.sm"]
    assert icon_button.width() == ICON_TOKENS["icon.size.sm"] + 12

    segmented = SegmentedControl([("code", "代码"), ("md", "文档")])
    qtbot.addWidget(segmented)
    assert segmented.current_key() == "code"
    assert segmented.count() == 2
    assert segmented.set_current("missing") is False
    assert segmented.set_current("md") is True
    assert segmented.current_key() == "md"

    row = ListRow("点 A", "坐标 (1, 2)")
    qtbot.addWidget(row)
    assert row.objectName() == "mlListRow"
    assert row.accessibleName() == "点 A"
    row.set_selected(True)
    assert row.is_selected() is True
    trailing = QLabel("tail")
    row.set_trailing_widget(trailing)
    assert trailing.parent() is row

    for widget in (card, header, badge, loading, field, icon_button, segmented, row):
        assert widget.styleSheet() == "", f"{type(widget).__name__} 不应出现内联样式"


@pytest.mark.qt
def test_components_interactions_and_signals(qtbot):
    empty = EmptyState("暂无数据", "先添加一个点或函数", "新建")
    qtbot.addWidget(empty)
    empty.show()
    with qtbot.waitSignal(empty.action_clicked, timeout=1500):
        qtbot.mouseClick(empty.action_button(), Qt.MouseButton.LeftButton)
    empty.set_title("仍为空")
    empty.set_description("说明")
    empty.set_action_text("")
    assert empty.action_button().isHidden()

    segmented = SegmentedControl([("a", "A"), ("b", "B"), ("c", "C")])
    qtbot.addWidget(segmented)
    segmented.show()
    seen: list[str] = []
    segmented.changed.connect(seen.append)
    qtbot.mouseClick(segmented.button("b"), Qt.MouseButton.LeftButton)
    assert segmented.current_key() == "b"
    assert seen == ["b"]
    # 点击已选中项不应重复发信号
    qtbot.mouseClick(segmented.button("b"), Qt.MouseButton.LeftButton)
    assert seen == ["b"]
    # 程序切换默认不发射，显式 emit=True 才发
    assert segmented.set_current("c") is True
    assert seen == ["b"]
    assert segmented.set_current("c", emit=True) is False

    row = ListRow("函数 f(x)", "sin(x)")
    qtbot.addWidget(row)
    row.show()
    clicks: list[int] = []
    row.clicked.connect(lambda: clicks.append(1))
    qtbot.mouseClick(row, Qt.MouseButton.LeftButton)
    qtbot.keyClick(row, Qt.Key.Key_Return)
    assert len(clicks) == 2


@pytest.mark.unit
def test_component_sources_have_no_inline_style_or_raw_colors():
    for path in sorted(_COMPONENTS_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert ".setStyleSheet(" not in text, f"{path.name} 出现内联样式调用"
        assert not _COLOR_HEX_RE.findall(text), f"{path.name} 出现硬编码 HEX"
        assert not _RGBA_RE.findall(text), f"{path.name} 出现硬编码 rgba()"


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark", "sepia"])
def test_components_qss_selectors_present_all_themes(theme):
    qss = render_qss(theme)
    for selector in (
        "QFrame#mlCard",
        "QLabel#mlCardTitle",
        "QLabel#mlSectionTitle",
        "QLabel#mlBadge",
        "QWidget#mlEmptyState",
        "QWidget#mlLoadingState",
        "QWidget#mlField",
        "QToolButton#mlIconButton",
        "QWidget#mlSegmented",
        "QFrame#mlListRow",
    ):
        assert selector in qss, f"{theme} 缺少组件选择器 {selector}"


def _build_component_gallery() -> QWidget:
    root = QWidget()
    root.setObjectName("mlComponentGallery")
    layout = QVBoxLayout(root)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(12)

    header = SectionHeader("组件库基线")
    layout.addWidget(header)

    card = Card("函数卡片", "token 驱动 · 三主题自适应")
    row = ListRow("点 A", "坐标 (1, 2)")
    badge = Badge("已选中", tone="accent")
    row.set_trailing_widget(badge)
    card.add_widget(row)
    field = Field("表达式", QLineEdit("sin(x) + cos(x)"), helper="按 Enter 计算")
    card.add_widget(field)
    layout.addWidget(card)

    controls = QWidget()
    controls_layout = QVBoxLayout(controls)
    controls_layout.setContentsMargins(0, 0, 0, 0)
    controls_layout.setSpacing(8)
    segmented = SegmentedControl([("code", "代码"), ("plot", "绘图")])
    controls_layout.addWidget(segmented)
    button_row = QWidget()
    button_layout = QHBoxLayout(button_row)
    button_layout.setContentsMargins(0, 0, 0, 0)
    button_layout.addWidget(IconButton(icon=QIcon(), tooltip="运行", accessible_name="运行", size="md"))
    button_layout.addWidget(IconButton(icon=QIcon(), tooltip="设置", accessible_name="设置", size="sm"))
    controls_layout.addWidget(button_row)
    controls_layout.addWidget(LoadingState("正在计算…"))
    empty = EmptyState("暂无数据", "先添加一个点或函数", "新建")
    controls_layout.addWidget(empty)
    layout.addWidget(controls)
    layout.addStretch(1)
    return root


@pytest.mark.qt
def test_components_gallery_renders_three_themes(qtbot, qapp, monkeypatch):
    import mathlab.utils.theme_manager as tm

    monkeypatch.setattr(tm, "load_settings", lambda: {"theme": "dark", "accent": ""})
    monkeypatch.setattr(tm, "save_settings", lambda patch: None)
    monkeypatch.setattr(tm, "_cached_theme", None)

    host = QMainWindow()
    host.resize(480, 520)
    host.setCentralWidget(_build_component_gallery())
    qtbot.addWidget(host)
    host.show()
    qtbot.waitUntil(lambda: host.isVisible(), timeout=3000)
    qtbot.wait(30)

    artifact_dir = _REPO_ROOT / "test-results" / "ui-baseline"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    prev_theme = get_current_theme()
    images = {}
    manifest: dict = {"themes": {}}
    try:
        for theme in ("light", "dark", "sepia"):
            assert set_theme(theme) is True
            qtbot.wait(30)
            pixmap = host.grab()
            assert not pixmap.isNull(), f"{theme} 组件画廊截图为空"
            img = pixmap.toImage()
            unique = _unique_pixel_count(img)
            assert unique >= 6, f"{theme} 组件画廊疑似纯色（unique={unique}）"
            images[theme] = img
            assert pixmap.save(str(artifact_dir / f"p1_components_{theme}.png"), "PNG")
            manifest["themes"][theme] = {"unique_colors": unique, "artifact": f"p1_components_{theme}.png"}
    finally:
        set_theme(prev_theme)
        tm._cached_theme = None

    diffs: dict[str, float] = {}
    for a, b in (("light", "dark"), ("light", "sepia"), ("dark", "sepia")):
        ratio = _pixel_diff_ratio(images[a], images[b])
        diffs[f"{a}_vs_{b}"] = round(ratio, 4)
        assert ratio > 0.15, f"组件画廊主题 {a} 与 {b} 差异过小（{ratio:.2%}）"
    manifest["pairwise_diff_ratio"] = diffs
    (artifact_dir / "p1_components_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
