# MathLab UI 架构重构 — P0 基线清单与依赖图谱

| 项 | 内容 |
| :--- | :--- |
| 文档性质 | 第二轮（**架构级**）UI 重构的 P0 基线快照，不是设计提案 |
| 基线日期 | 2026-12-19 |
| 对应版本 | `3.8.0`（`mathlab/utils/version.py`） |
| 对应守护测试 | `mathlab/tests/unit/test_p0_ui_baseline.py`（7 条） |
| 维护规则 | 外壳 / 依赖 / 主题任何**有意**变更，必须在同一 PR 内同步更新本文档与测试常量；只改一侧 CI 会红 |

> 上一轮（token / QSS / 会话持久化 / Toast / 撤销）解决的是**样式层**问题，见 `UIUX_PRD.md`、`UI_SYSTEM_DESIGN.md`。
> 本文档服务于下一轮**结构与信息架构**重构：先把「现在的形状」钉死，后续每个 PR 才能看清 diff。

---

## 1. 基线范围与用法

本基线回答三个问题：

1. **现在有哪些主界面表面（surface）？** → §2 外壳装配清单
2. **谁依赖谁？** → §3 依赖图谱（面板 → 宿主、Mixin → 面板/引擎、信号接线、跨模块导入）
3. **重构后「看起来没坏」的判据是什么？** → §4 三主题截图基线 + §5 UX/可访问性观察 + §6 守护测试

常用命令：

```bash
pytest mathlab/tests/unit/test_p0_ui_baseline.py -o addopts="-q --tb=short --strict-markers"   # 仅 P0 基线（约 7s）
pytest mathlab/tests/unit/test_p0_ui_baseline.py::test_main_window_boot_matches_baseline_shell  # 冷启动冒烟
pytest -m "not slow and not e2e"                                                                # 日常快速回归
```

---

## 2. 外壳装配清单（当前 11 个主 surface）

### 2.1 七个静态 Dock（`mathlab/ui/_mixin_ui_setup.py::setup_docks`，L116-184）

| objectName | host 属性 | 面板类（模块） | 停靠区 | 标题 key / 现状 | Tab 合并 | 首启默认显隐 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `dockAlgebra` | `algebra_panel` | `AlgebraPanel`（`algebra_panel.py`） | Left | `algebra_panel.title` | — | 可见 |
| `dockProperties` | `properties_panel` | `PropertiesPanel`（`properties_panel.py`） | Right | `properties_panel.title` | — | 可见 |
| `dockConsole` | `console` | `PythonConsole`（`console.py`） | Bottom | `console.title` | 与 `dockMathConsole` 合并 | 可见 |
| `dockMathConsole` | `math_console` | `MathConsole`（`math_console.py`） | Bottom | `math_console.title` + `" (Octave / NumEngine)"` | 与 `dockConsole` 合并 | 隐藏 |
| `dockFunctionExplorer` | `function_explorer` | `FunctionExplorerPanel`（`function_explorer_panel.py`） | Left | `function_explorer.title` | — | 隐藏 |
| `dockAlgoVis` | `algo_vis_panel` | `AlgoVisPanel`（`algo_vis_panel.py`） | Right | `algo_vis.title` | 与 `dockAITools` 合并 | 可见（置前） |
| `dockAITools` | `ai_tools_panel` | `AIToolsPanel`（`ai_tools_panel.py`） | Right | `ai_tools.title` | 与 `dockAlgoVis` 合并 | 可见 |

说明 / 基线现状（重构时注意，不要在无意中改掉契约）：

- 默认显隐由 `session_state._apply_default_layout()` 决定：可见 = 代数 / 属性 / Python 控制台 / 算法可视化 / AI 工具；隐藏 = 数学控制台 / 函数探索器。`setup_docks()` 阶段只显式 `hide()` 函数探索器。
- `MathConsole.__init__` 在标题后追加 `" (Octave / NumEngine)"`，但 `retranslate_ui()`（`math_console.py:429`）会把标题重置为裸 `t("math_console.title")` → 语言切换后后缀丢失（已知小漂移，记录在案）。
- `AlgoVisPanel`、`AIToolsPanel` 把 `self.widget` 赋值为 `QWidget` 实例，**遮蔽了 `QDockWidget.widget()` 方法** → 外部不要用 `dock.widget()` 取内容区，基线测试改用 `findChildren(QWidget)` 校验。
- 动态插件面板：`add_dynamic_panel(name, widget)` → `QDockWidget`，`objectName = dock_dynamic_<name>`，放入右侧并 `tabifyDockWidget(self.ai_tools_panel, dock)`。

### 2.2 四个中央 Tab（`_mixin_ui_setup.py::setup_ui`，L40-66）

| 索引 | host 属性 | 组件（模块） | 标题 key | 装配条件 |
| :--- | :--- | :--- | :--- | :--- |
| 0 | `central_widget` | `GeometryCanvas`（`canvas.py`） | `main_window.geometry_tools` | 始终；**冷启动落点** |
| 1 | `notebook` | `NotebookPanel`（`notebook_panel.py`） | `notebook.title` | 始终 |
| 2 | `geogebra_panel` | `GeometryPanel`（`geometry_panel.py`，内含 `GeoGebraAlgebraPanel` + `GeoGebraCanvas`） | `main_window.mini_geogebra` | `ImportError` 时置 `None` |
| 3 | `jupyter_workspace` | `JupyterPanel`（`jupyter_panel.py`） | `main_window.jupyter_workspace` | `JupyterManager/JupyterPanel` 可导入时；后台 daemon 线程启动服务 |

说明 / 基线现状：

- 4 个 Tab 在 `setup_ui()` 阶段**全部同步构造**（Jupyter 面板对象 + 后台服务线程也在首屏派发），其中 Notebook / Mini GeoGebra / AI 工具等包含 WebEngine 或重型控件 → 首屏成本高，是 P2 App Shell 的收敛目标（惰性装载 + 按工作区展示）。
- 标题里的 emoji 现状：`en.json` / `zh.json` 的 `main_window.jupyter_workspace` 以 `"🌌 "` 开头（见 §5）。

### 2.3 其它全局 UI 表面（非 Dock / 非 Tab）

| 表面 | 创建位置 | 入口 / 快捷键 | 备注 |
| :--- | :--- | :--- | :--- |
| 菜单栏（6 菜单：File/Edit/View/Tools/AI/Help） | `_mixin_menus.py::setup_menus` | 顶部 | 所有 action 在此创建并接线 |
| 工具栏 `mainToolbar`（6 工具 + CommandBar + 缩放 ×2 + 语言 + 设置） | `_mixin_menus.py::setup_toolbar`（L243-335） | 顶部 | 工具 action 具备 tooltip + accessibleName |
| `CommandPalette`（命令面板，55 条命令、8 个分组） | `_mixin_ui_setup.py::setup_docks`（L165） | `Ctrl+Shift+P` | 由 `_mixin_commands.py::_register_commands` 注册 |
| `OmniBar`（自然语言命令条，WebEngine 懒加载） | `main_window.py:140` | `Ctrl+K` | `lazy=True`，首屏不创建 `QWebEngineView` |
| `ToastManager` | `main_window.py:83`；`_mixin_ui_setup.py::show_toast` | 右下角浮层 | 非模态，不抢焦点 |
| `PreferencesDialog` | `_mixin_dialogs.py::show_preferences_dialog` | `Ctrl+,` | 模态 |
| 主题 / 语言 / About 对话框 | `_mixin_dialogs.py` | View 菜单 | 主题入口已统一到偏好外观页 |
| `SignalLabPanel` / `FractalGPUExplorer` | `_mixin_menus.py::open_signal_lab` / `open_gpu_fractal_explorer` | Tools 菜单 | 每次打开新建独立窗口（未做单例复用） |

---

## 3. 依赖图谱

### 3.1 面板 → 宿主属性（AST 静态扫描，测试可复现）

扫描口径：类方法内通过 `self.window()` / `self.parent()`（含别名赋值与 `getattr`）访问的宿主属性。
当前全量结果为 3 处，正好等于测试常量 `HOST_DEPENDENCY_BASELINE`：

| 面板 | 访问方式 | 宿主属性 | 用途 / 位置（重建时需保留行为） |
| :--- | :--- | :--- | :--- |
| `AIToolsPanel` | `self.window()` ×8 处 | `ai_manager` | 调用 `ask(...)`、ML 拟合/聚类/识别；`quiz_panel` 构造传入（`ai_tools_panel.py:730,787,904,947,1011`） |
| | | `canvas_tracker` | 取 `current_state_json` 组装动态 system prompt（`:773`） |
| | | `central_widget` | `execute_commands_with_animation`、`highlight_elements`（`:876,1023,1042`） |
| | | `geometry_engine` | 读对象 / `commit_draft` / `discard_draft`（`:809,1022,1042,1079,1080,1089,1090`） |
| `PythonConsole` | `self.window()` | `ai_tools_panel` | `ask_ai:` 协议链接：显示并置前 AI 面板、填入 prompt 并发送（`console.py:386-396`） |
| `PreferencesDialog` | `self.parent()` | `ai_manager` | 保存后 `reload_config()`（`preferences_dialog.py:762-763`） |
| | | `autosaver` | 保存后 `reload_interval()`（`:766-767`） |

- 其余真实面板（Algebra / Properties / MathConsole / FunctionExplorer / AlgoVis / Notebook / GeometryPanel / Canvas / Jupyter）**0 处** `window()/parent()` 宿主访问。
- 口径限制：这是**静态近似**；面板经信号回调间接影响宿主的路径见 §3.3，`MainWindow` 侧反向读写面板属性的路径见 §3.2。

### 3.2 MainWindow Mixin → 面板 / 引擎（god object 现状）

`MainWindow`（`main_window.py`，303 行 / 7 方法）+ 7 个 Mixin 合计 **108 个方法**，全部共享同一个 `self`：

| Mixin（文件） | 行数 | 方法数 | 主要读写（宿主外部 `self.*`） |
| :--- | ---: | ---: | :--- |
| `UISetupMixin`（`_mixin_ui_setup.py`） | 261 | 15 | 创建 4 中央 Tab + 7 Dock + `cmd_palette`；读 `python_repl`、`cmd_manager`、`ipc_client`、`shortcut_registry`；调 `handle_ai_explain` / `handle_console_plot` |
| `MenusMixin`（`_mixin_menus.py`） | 412 | 12 | 创建菜单/工具栏/全部 action；接线 `toggle_*_panel`、文件 IO、对话框、`reset_default_layout`、`show_toast` |
| `SignalsMixin`（`_mixin_signals.py`） | 546 | 33 | 全部面板信号接线 + 几何事件分发；读 7 个面板对象、`geometry_engine`、`cas_provider`、`python_repl`、`undo_stack`、`command_bar`、`undo_action` / `redo_action` |
| `CommandsMixin`（`_mixin_commands.py`） | 293 | 2 | 向 `cmd_manager` 注册 55 条命令 / 8 分组；命令 lambda 直接读写 7 个面板、`central_tabs`、`central_widget`、`notebook`、`geogebra_panel` 及文件/对话框槽 |
| `AIMixin`（`_mixin_ai.py`） | 533 | 18 | AI Worker 生命周期；读 `ai_manager`、`ai_tools_panel`、`console`、`geometry_engine`、`cas_provider`、`omni_bar`、`plugin_manager`、`active_workers` |
| `FileIOMixin`（`_mixin_file_io.py`） | 177 | 10 | 项目读写 / 导出；读 `geometry_engine`、`central_widget`、`algebra_panel`、`properties_panel`、`console` |
| `DialogsMixin`（`_mixin_dialogs.py`） | 289 | 11 | 主题/语言/偏好/About + `retranslate_ui`（`_mixin_dialogs.py:170`）；访问约 64 个宿主属性（action / 菜单 / 面板 / 工具栏按钮） |
| `MainWindow`（`main_window.py`） | 303 | 7 | 引擎唯一实例化、装配顺序、`_deferred_init`、`closeEvent` 清理 |

> 重构含义：Mixins 的「外部 `self` 属性集合」就是未来 `AppShell` / `PanelContext` 需要提供的接口面；
> 当前没有任何一个面板契约；`DialogsMixin.retranslate_ui` 是跨面板耦合最重的一处（一次改 60+ 个控件文案）。

### 3.3 信号接线基线

**面板 → 宿主（`_mixin_signals.py::connect_signals`，L21-64）**

| 来源 | 信号 | 宿主槽 |
| :--- | :--- | :--- |
| `GeometryCanvas` | `point_added(float, float)` | `on_point_added` |
| | `segment_added_coords(x1, y1, x2, y2)` | `on_segment_added` |
| | `circle_added_coords(cx, cy, r)` | `on_circle_added` |
| | `polygon_added_coords(list)` | `on_polygon_added` |
| | `object_selected(str)` | `on_algebra_item_selected` |
| | `object_moved(str, float, float)` | `on_object_drag_moved`（仅 `undo_stack.enabled`） |
| | `object_move_finished(str)` | `on_object_drag_finished`（仅 `undo_stack.enabled`） |
| `GeometryEngine` | `add_listener(on_geometry_event)` | `object_added / object_updated / object_removed / canvas_cleared / scene_restored` |
| `AlgebraPanel` | `object_selected(str)`、`object_deleted(str)`、`object_renamed(str, str)`、`equation_changed(str, str)` | `on_algebra_item_selected`、`on_object_deleted`、`on_object_renamed`、`on_equation_changed` |
| `PropertiesPanel` | `object_renamed(str, str)`、`color_changed(str, str)`、`opacity_changed(str, int)`、`stroke_changed(str, float)`、`label_toggled(str, bool)` | `on_object_renamed`、`on_object_color_changed`、`on_object_opacity_changed`、`on_object_stroke_changed`、`on_object_label_toggled` |
| `PythonConsole` | `execute_command(str)` | `on_console_command` |
| `CommandBar` | `command_entered(str)` | `on_command_entered` |
| `AIToolsPanel` | `action_requested(dict)`、`fit_requested(list, str, dict)`、`cluster_requested(list, str, dict)`、`recognize_requested(list)`、`generate_points(int)` | `execute_ai_action`、`on_ai_fit_requested`、`on_ai_cluster_requested`、`on_ai_recognize_requested`、`on_ai_generate_points` |
| `FunctionExplorerPanel` | `function_added(dict)`、`function_updated(str, dict)`、`render_integral_area(str, float, float, float)`、`render_tangent_line(str, float, float)` | `on_function_added`、`on_function_updated`、`on_render_integral_area`、`on_render_tangent_line` |

**在 `setup_ui` / `setup_docks` 期接线（不在 `connect_signals` 内）**

- `notebook.ai_explain_requested(str, str)` → `handle_ai_explain`（`_mixin_ui_setup.py:46`）
- `math_console.bridge.signals.plot_requested(dict)` → `handle_console_plot`（`_mixin_ui_setup.py:184`）
- 全局快捷键（`ShortcutRegistry`）：`command_palette.show` = `Ctrl+Shift+P`；`omni_bar.toggle` = `Ctrl+K`（`main_window.py:143-148`）

**面板自有信号清单（类级 `Signal` 定义，重构必须保留或显式迁移）**

| 模块 | 类 | 信号 |
| :--- | :--- | :--- |
| `canvas.py` | `GeometryCanvas` | `point_added`、`segment_added`、`circle_added`、`object_selected`、`object_moved`、`object_move_finished`、`segment_added_coords`、`circle_added_coords`、`polygon_added_coords` |
| `algebra_panel.py` | `AlgebraPanel` | `object_selected`、`object_renamed`、`object_deleted`、`equation_changed`（内部 `_AlgebraItem`: `clicked/rename_requested/delete_requested/equation_edited`） |
| `properties_panel.py` | `PropertiesPanel` | `property_changed`、`object_renamed`、`color_changed`、`opacity_changed`、`stroke_changed`、`label_toggled` |
| `console.py` | `PythonConsole` | `execute_command`、`stop_execution` |
| `math_console.py` | `MathConsole` | （无类级信号；绘图走 `OctaveBridge.signals.plot_requested`） |
| `function_explorer_panel.py` | `FunctionExplorerPanel` | `function_added`、`function_updated`、`render_integral_area`、`render_tangent_line`（`ParameterSlider.value_changed`） |
| `algo_vis_panel.py` | `AlgoVisPanel` | `algorithm_selected`、`step_requested` |
| `ai_tools_panel.py` | `AIToolsPanel` | `fit_requested`、`cluster_requested`、`recognize_requested`、`generate_points`、`action_requested` |
| `notebook_panel.py` | `NotebookPanel` | `ai_explain_requested`（内部 `VSCodeStyleCellWidget`: `execute_requested/cell_ai_explain_requested/language_changed/code_synced`） |
| `jupyter_panel.py` | `JupyterPanel` | `_diagnosis_ready`（内部诊断线程 → 主线程） |
| `preferences_dialog.py` | `PreferencesDialog` | `theme_changed`、`accent_color_changed`、`font_changed`、`language_changed`、`graphics_settings_changed`、`console_settings_changed`、`shortcuts_changed`、`advanced_settings_changed`、`canvas_white_paper_changed`、`undo_enabled_changed` |

### 3.4 UI 模块交叉导入（模块级 `mathlab.ui.*` 导入，共 9 个文件）

| 文件 | 导入的 `mathlab.ui.*` 模块 |
| :--- | :--- |
| `main_window.py` | 7 个 `_mixin_*` + `jupyter_panel`、`omni_bar`、`preferences_dialog`、`session_state`、`shortcut_registry`、`toast` |
| `_mixin_ui_setup.py` | `jupyter_panel`（软依赖） |
| `_mixin_dialogs.py` | `session_state` |
| `ai_tools_panel.py` | `animated_widgets`、`animations`、`code_editor`、`latex_chat_widget`、`quiz_panel` |
| `canvas.py` | `ai_cursor`、`floating_bubble` |
| `geometry_panel.py` | `geogebra_algebra_panel`、`geogebra_canvas` |
| `notebook_panel.py` | `code_editor`、`interactive_widgets`、`markdown_cell` |
| `math_console.py` | `easter_eggs` |
| `preferences_dialog.py` | `session_state` |

**架构边界（测试锁定）**：除 `main_window.py` 自身外，`mathlab/ui/*.py` 中 **0 个模块导入 `main_window`**（相对/绝对导入均扫描），后续面板迁移不得反向引入。

### 3.5 超大文件清单（P3 拆分优先级参考）

| 文件 | 行数 | 备注 |
| :--- | ---: | :--- |
| `mathlab/ui/qss/`（8 个模板文件） | 1804 | P1 起由原 `styles.qss`（1562 行）拆分：`00_base` / `10_shell` / `20_pages` / `30_panels` / `40_overlays` / `50_panel_components` / `60_components`（组件库）；P2 新增 `70_shell`（App Shell 五区布局） |
| `mathlab/ui/shell/`（9 个文件） | 613 | P2 App Shell：`activity_bar` / `workspace_stack` / `tabbed_panel` / `sidebar_panel` / `bottom_panel` / `inspector_panel` / `app_shell` / `adapters` / `__init__` |
| `mathlab/ui/canvas.py` | 1541 | 画布 + 交互 + 绘制 + 主题重刷 + 动画执行，单文件最重 |
| `mathlab/ui/ai_tools_panel.py` | 1263 | AI 对话 + 拟合/聚类/识别 + 草稿工具 + 多处 `window()` 访问宿主 |
| `mathlab/ui/preferences_dialog.py` | 797 | 偏好设置多页 + 10 个信号 |
| `mathlab/ui/function_explorer_panel.py` | 612 | 函数探索器 |
| `mathlab/ui/_mixin_signals.py` | 546 | 33 个槽 / 事件分发 |
| `mathlab/ui/_mixin_ai.py` | 533 | AI 集成（含全仓最坏圈复杂度 `execute_ai_action`） |
| `mathlab/ui/algo_vis_panel.py` | 508 | 算法可视化 |
| `mathlab/ui/properties_panel.py` | 507 | 属性面板 |
| `mathlab/ui/math_console.py` | 465 | 数学控制台 |
| `mathlab/ui/notebook_panel.py` | 455 | 笔记本 + 单元格外壳 |
| `mathlab/ui/_mixin_menus.py` | 412 | 菜单/工具栏 |
| `mathlab/ui/algebra_panel.py` | 398 | 代数面板 |

（行数口径：Python `str.splitlines()` 计数，2026-12-19 实测；`mathlab/ui/*.py` 共 44 个文件。）

---

## 4. 三主题截图基线

守护测试：`test_p0_ui_baseline.py::test_three_themes_render_real_shell_baseline`

| 项 | 基线值 / 判据 |
| :--- | :--- |
| 对象 | 真实 `MainWindow`（Jupyter / IPC / AutoSaver / `_deferred_init` 以桩隔离），1280×800 请求尺寸 |
| 实际抓图尺寸 | 1762×956（受各面板 `minimumSizeHint` 影响，offscreen 下窗口被撑大；仅作记录，不作硬断言） |
| 主题 | `light` / `dark` / `sepia` |
| 非空判据 | 抓图非空，宽 ≥ 800、高 ≥ 600 |
| 非纯色判据 | 抽样（step=12）不同颜色数 ≥ 8（实测 29 / 33 / 33） |
| 两两差异判据 | 抽样（step=8）像素差异比例 > 0.15（实测 light↔dark 1.000、light↔sepia 0.9999、dark↔sepia 1.000） |
| 主题注入判据 | `app.styleSheet()` 无 `${` 残留且包含当前主题 `bg.base`；`canvas._theme_name == theme`；画布背景 == `THEME_TOKENS[theme]["bg.canvas"]` |
| 产物 | `test-results/ui-baseline/shell_{light,dark,sepia}.png` + `manifest.json`（`test-results/` 已被 `.gitignore` 忽略，每次跑测试重新生成，供人工对照） |

> 环境提示：在当前本机 offscreen 环境下，截图里文字字形渲染为 tofu 方块（字体环境问题，不影响配色/布局断言）。
> 另：**本机 Python 3.14.6 + PySide6 6.11.1** 下，构造真实面板（含 WebEngine）后 pytest 进程退出阶段会出现
> `0xC0000005 / -1073740940` 退出码（用例结果本身全部通过，junit XML 正常写出）；既有 `test_mixin_ui_setup.py`
> 同样复现，属既有环境现象，CI 矩阵为 Python 3.10–3.12，不在本轮 P0 处理范围内。

---

## 5. UX / 可访问性基线观察（`ui-ux-pro-max` 检查项映射）

P0 阶段只**记录不改动**；后续按 P2/P3 处理：

| 检查项（技能类别） | 当前状态 | 证据 / 守护 | 计划阶段 |
| :--- | :--- | :--- | :--- |
| 文字对比度 WCAG AA | `fg.primary/secondary/muted` 对 `bg.base/surface` 三主题均 ≥ 4.5:1 | 既有 `test_ui_ux_optimization.py::TestWCAGContrastAndQSS` | 保持 |
| 图标按钮可标识（tooltip + accessibleName） | 工具栏 6 工具 + 缩放 ×2 + 语言/设置按钮均已具备 | 新增 `test_toolbar_icon_only_controls_have_accessible_names` | P3 扩展到 Dock 内按钮与面板控件 |
| 焦点可见（focus ring） | `ui/qss/10_shell.qss §3` 已有统一 focus 环规则 | 暂无自动化断言 | P3 补键盘遍历 e2e |
| 加载 / 空 / 错误三态 | AI 加载条、Jupyter `_LoadingCard`、函数探索器按钮有加载态；多数面板只有「有数据」一态 | 既有 `test_ui_ux_optimization.py` 选择器断言 | P1/P3 抽 `EmptyState` / `LoadingState` 组件 |
| **结构图标禁 emoji** | 工具栏已清理（R-26），但仍有残留：`geometry_panel.py:43-46` 工具按钮 `👆 ⏺ 📏 ❌`；`notebook_panel.py:192-193` `💾 📂`；`locale/*.json` 的 `main_window.jupyter_workspace` 以 `"🌌 "` 开头 | 观察项，未纳入 P0 断言 | P3 统一 SVG 图标 |
| 导航层级与可发现性 | 11 个主 surface（7 Dock + 4 Tab）+ 2 个浮层（命令面板 / OmniBar）+ 2 个独立工具窗；执行入口重复 4 套（Python 控制台 / 数学控制台 / Notebook / Jupyter），几何画布 2 套（主画布 / Mini GeoGebra） | §2 清单 | P2 App Shell + Workspace 收敛 |
| 点击目标尺寸（桌面场景） | 工具栏 `lang_btn` 64×28、`settings_btn` 28×28，其余按钮随 QSS `CONTROL_MIN_H`（button 32 / primary 40） | `theme_tokens.py::CONTROL_MIN_H` | P3 统一到桌面 28/32 档并审计 |
| 动效时长与语义 | `MOTION_TOKENS`：fast 120 / base 200 / slow 300 / emphasis 600 ms；`animations.py` 的淡入淡出已引用 | `theme_tokens.py::MOTION_TOKENS` | P3 检查「减少动效」可行性（桌面 Qt 无统一系统钩子） |
| 键盘可达性 | `ShortcutRegistry`（冲突检测 + WebEngine 焦点保护）、`Ctrl+Shift+P`、`Ctrl+K`、`Ctrl+,` 已注册 | 既有 `test_ui_ux_optimization.py::TestShortcutRegistry` | P3 补完整 Tab 序 / 焦点陷阱检查 |

---

## 6. 守护测试清单（`test_p0_ui_baseline.py`，7 条）

| # | 用例 | 标记 | 锁定的基线 |
| ---: | :--- | :--- | :--- |
| 1 | `test_shell_assembles_seven_docks_with_baseline_contract` | `qt` | 7 Dock 的 objectName / 类 / 模块 / 停靠区 / 标题 / 内容控件 / Tab 合并 / `function_explorer` 默认隐藏 |
| 2 | `test_central_tabs_contract_and_switching` | `qt` | 4 中央 Tab 的索引 / 绑定属性 / 类 / 标题 key，以及依次切换后当前页一致、回到索引 0 |
| 3 | `test_main_window_boot_matches_baseline_shell` | `qt` | 真实 `MainWindow` 冷启动：4 Tab + 7 Dock + 默认显隐（`restore_session` 默认布局）+ 6 个菜单标题 + `mainToolbar` + 6 工具 action |
| 4 | `test_toolbar_icon_only_controls_have_accessible_names` | `qt` | 纯图标控件 tooltip + accessibleName 非空 |
| 5 | `test_panel_host_dependencies_match_baseline` | `unit` | AST 扫描的面板 → 宿主属性依赖 == `HOST_DEPENDENCY_BASELINE` |
| 6 | `test_ui_modules_do_not_import_main_window` | `unit` | 除 `main_window.py` 外 UI 模块零反向导入 `main_window` |
| 7 | `test_three_themes_render_real_shell_baseline` | `qt` | 三主题真实外壳截图非空/非纯色/两两差异/画布背景跟随 + 落盘基线图 |

与既有护栏的关系（不重复造轮子）：

- `test_mixin_ui_setup.py`（23 条）：以桩面板测试 `UISetupMixin` 装配逻辑（本文件补的是**真实面板 + 真实 MainWindow** 冒烟）。
- `test_theme_screenshot_regression.py`（1 条）：轻量样例控件树的三主题差异（本文件把基线扩到真实外壳）。
- `test_theme_tokens.py` / `test_canvas_theme.py` / `test_theme_manager.py` / `test_ui_regression_qa.py` / `test_ui_ux_optimization.py`：token 对称、画布调色板、会话持久化、WCAG 对比度、Toast/快捷键等。

P1 底座补充守护：`mathlab/tests/unit/test_p1_ui_foundation.py`（26 条）—— 覆盖 P1 新增 token、QSS 多文件模板、
Web 主题桥与 9 个基础组件（含三主题组件画廊截图 `test-results/ui-baseline/p1_components_*.png`）。

P2 App Shell 补充守护：`mathlab/tests/unit/test_p2_app_shell.py`（16 条）—— 覆盖外壳组件、经典↔现代外壳
适配器（含真实 `UISetupMixin` 面板装配）、`ui_shell_mode` 配置与 View 菜单切换、真实 `MainWindow` 切换与
`retranslate_ui`、`session_state` v2 shell 键读写/v1 回落、`70_shell.qss` 三主题选择器与外壳模块零内联样式约束。

更新流程：

1. 有意修改外壳 / 依赖 / 主题行为 → 同一 PR 更新 `test_p0_ui_baseline.py` 顶部常量与本文档对应表格；
2. 新增静态 Dock 或中央 Tab → 同时更新 `DOCK_CONTRACT` / `CENTRAL_TAB_CONTRACT` + §2 表 + `session_state._DEFAULT_VISIBLE_DOCKS`（若涉及默认显隐）；
3. 新增面板 `window()/parent()` 依赖 → 更新 `HOST_DEPENDENCY_BASELINE` + §3.1 表，并在 PR 描述中说明为何不能通过 `PanelContext` 注入替代。

---

## 7. P2 App Shell 交付记录（2026-12-19）

P2 在**不改变 P0 经典布局默认行为**的前提下，新增可切换的现代外壳（App Shell）：

| 区域 | 组件（`mathlab/ui/shell/`） | 承载内容（来自经典布局） |
| :--- | :--- | :--- |
| Activity Bar | `ActivityBar`（`mlActivityBar`，互斥 `mlActivityButton`） | 工作区切换：画布 / 笔记本 / Mini GeoGebra / Jupyter / AI 工具内容 |
| WorkspaceStack | `WorkspaceStack`（`mlWorkspaceStack`） | `central_widget` / `notebook` / `geogebra_panel` / `jupyter_workspace` / `ai_tools_panel` 内容 |
| Sidebar | `SidebarPanel`（`mlShellSidebar`） | `algebra_panel` / `function_explorer` 内容 |
| Inspector | `InspectorPanel`（`mlShellInspector`） | `properties_panel` / `algo_vis_panel` 内容 |
| BottomPanel | `BottomPanel`（`mlShellBottom`） | `console` / `math_console` 内容 |

切换与持久化：

- 配置键 `ui_shell_mode`（`utils/config_manager._DEFAULT_CONFIG`，默认 `"classic"`，可选 `"modern"`）；
  启动时 `MainWindow.__init__` 在 `restore_session()` 后调 `UISetupMixin._init_ui_shell()`。
- `View` 菜单新增可勾选动作「现代外壳（App Shell）」（`view.modern_shell`），
  经 `UISetupMixin.set_modern_shell()` 调 `shell.adapters.enable_modern_shell()` /
  `disable_modern_shell()`，并 `update_config({"ui_shell_mode": ...})` 持久化。
- 适配器只迁移面板**内容控件**（`QDockWidget` 内的内容 / 中央 Tab 页），宿主属性
  （`algebra_panel`、`console`、`central_widget` 等）、信号接线与面板对象保持不变；
  经典 Dock 整体隐藏但保留存活。切回经典时按 `ClassicSnapshot` 还原中央 Tab 顺序 / 标题 /
  当前页、Dock 内容与 `restoreState()` 停靠状态（若会话在 modern 模式下保存导致 Dock 全隐藏，
  回落默认显隐）。重复切换会重建新的 `AppShell` 实例。
- 样式：`ui/qss/70_shell.qss`（token 占位符，三主题自适应，零硬编码色值）。
- 会话：`session_state.SCHEMA_VERSION` 1 → 2；仅当 `win.shell` 存在时读写
  `shell/workspace` / `shell/sidebarTab` / `shell/inspectorTab` / `shell/bottomTab`，
  经典布局与测试桩的 key 集合不变；v1 会话回落默认布局。
- 已知限制（留待后续）：现代外壳下活动 Dock 的经典显隐被冻结；modern 模式期间由插件新建的
  动态面板会先隐藏、切回经典后按停靠状态恢复；工作区控件仍为首屏全量构造，尚未做惰性装载。

守护：`mathlab/tests/unit/test_p2_app_shell.py`（16 条），P0/P1 全部既有用例保持通过。
