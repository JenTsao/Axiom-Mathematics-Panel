<p align="center">
  <img src="https://img.shields.io/badge/license-CASAL%20v1.0-blue.svg" alt="License">
  <img src="https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-brightgreen.svg" alt="Python">
  <img src="https://img.shields.io/badge/PySide6-6.6+-red.svg" alt="PySide6">
  <img src="https://img.shields.io/badge/version-1.0.0-orange.svg" alt="Version">
  <img src="https://img.shields.io/badge/tests-742%20cases-brightgreen.svg" alt="Tests">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg" alt="Platform">
</p>

<div align="center">

# 🧮 MathLab (Axiom)

**下一代多智能体交互式数学教育与科研平台**

*从 MOOC 到 MAIC，打造 AI 驱动的智能教学新范式*

</div>

***

## 📌 当前状态

> 这一节只写**可核实**的事实：哪些能力真能跑、哪些只是代码就绪但没接线、哪些其实在仓库里并不存在。
> 想把话说准，请以这一节为准，下面的功能表与架构图是设计全景。

| 能力 | 实际状态 | 依据 |
| :--- | :--- | :--- |
| 几何 DAG 画板（依赖传播 / 约束求解 / 轨迹） | ✅ 可用，有单元与集成测试 | `core/geometry_engine.py`、`core/models/*`，`tests/unit/test_dag.py` 等 |
| CAS 符号计算、函数绘图、Cell 笔记本 | ✅ 可用 | `core/cas_provider.py`、`core/models/function.py`、`ui/notebook_panel.py` |
| 子进程沙箱 + Jupyter 内核沙箱 | ✅ 可用；执行前有 AST 安全扫描（父子两道） | `core/sandbox.py`、`core/sandbox_script.py`、`core/sandbox_security.py`、`core/expression_guard.py` |
| 多智能体调度（教研组长 → 子 Agent） | ✅ 可用（已修掉"子任务执行两遍"的缺陷） | `core/planner_agent.py::PlannerAgent`、`core/ai_engine_worker.py`、`core/agent_message.py` |
| C# 加速内核（含可选数值后端） | ✅ 导入安全：全部 `cs_*` 模块改为 try 加载 + 惰性单例 + 可用性标志，缺 pythonnet/.NET 时功能静默降级（`cas_provider` 积分降级 SciPy quad；分形 / 3D / FFT 面板禁用并记日志）。注意 `num_engine` 的 C# 路径实测慢于 SciPy，默认不启用 | `core/cs_*.py` |
| 内嵌 JupyterLab | ⚠️ 依赖 `jupyter-lab` 子命令已注册；本机若只装了包而入口点缺失，服务起不来（应用会记录超时并降级） | `core/jupyter_manager.py` |
| 主题系统（light/dark/sepia）、会话持久化、撤销栈 | ✅ 可用；真源是 token 表；QSS 拆为 `ui/qss/` 多文件模板，`theme_manager.set_theme()` 是唯一 app 级样式注入点 | `utils/theme_tokens.py`、`utils/theme_manager.py`、`ui/session_state.py`、`core/undo_stack.py` |
| 现代外壳（App Shell）与 P1 组件库 | ✅ 可用，默认仍是经典 Dock 布局；可在「视图 → 现代外壳」或配置 `ui_shell_mode` 切换，切换时保留/恢复经典布局快照与会话页签 | `ui/shell/*`、`ui/components/*`、`ui/_mixin_ui_setup.py::set_modern_shell`、`utils/config_manager.py` |
| **10 家大模型接入** | ❌ **未接线**（原 `config/ai_providers.json` + `core/ai_provider_config.py` 零引用死代码已删除）。真正生效的只有 `settings.json` 的 `ai_api_key`/`ai_base_url`/`ai_model` + OpenAI 兼容 SDK，偏好设置里另有一份硬编码的 4 家模板 | `core/ai_manager.py:reload_config`、`ui/preferences_dialog.py` |
| **AI Function Calling 闭环** | ⚠️ 半程。工具会被调用并显示，但 `tool_call_id` 被丢弃、结果不写回上下文，模型因此"看不到"工具产物；现有近似做法是失败后拼自然语言重问 | `core/ai_engine_worker.py::AIEngineWorker`、`core/memory_manager.py::add_tool_message`（生产代码零调用） |
| ~~`config/ai_tools_schema.py`~~ | ✅ 已删除（零引用死代码，真实工具定义在 `core/ai_tools.py`） | 全仓 grep |
| WebSocket 实时协作 / 跨设备与云端同步 / 云端资源库 / 插件市场 | ❌ **仓库中不存在**，仅在路线图规划内 | — |
| `.mlproj` 工程文件 | ❌ 不存在，实际扩展名是 **`.mathlab`**（JSON） | `data/project_schema.py`（canonical v2.0） |
| 统计检验（t 检验 / ANOVA / 卡方） | ❌ 无实现 | 全仓 grep |
| `python -m mathlab` | ❌ 不可用（没有 `mathlab/__main__.py`）；请用 `python mathlab/main.py` | — |

**其它已知限制**

- 前端产物 `mathlab/resources/dist/*.bundle.js` 被 `.gitignore` 排除，必须先 `npm run build:all` 才能拿到编辑器与命令面板（Omni-Bar）的前端 bundle。
- KaTeX / marked（以及 ECharts / three.js 插件页）走 CDN，且多数页面未开 `LocalContentCanAccessRemoteUrls`，**离线时这些区域会空白**。
- 仓库的 e2e 目录只有 `test_function_explorer.py`（2 条），没有覆盖 MainWindow 全链路的 e2e：QtWebEngine 在 `offscreen` 下退出时段错误（exit 139），完整的 GUI / WebEngine 启动链路目前无自动化覆盖。UI 回归以 `@pytest.mark.qt` 单元测试为主：`test_p0_ui_baseline.py`（7 条：5 qt + 2 unit，其中使用真实 `MainWindow` 冷启动夹具）与 `test_p2_app_shell.py`（14 条：12 qt + 2 unit，含真实 `MainWindow` 上的现代外壳切换）；夹具会隔离 IPC / Jupyter / AutoSaver 并跳过 `_deferred_init`。
- 运行测试会写被 Git 跟踪的 `mathlab/settings.json`（追加运行期默认键），提交前记得检查这个文件。

**当前测试基线**：40 个测试文件、742 条 `def test_` 用例（unit 670 / integration 12 / e2e 2 / 顶层 58，未计 `parametrize` 展开）；CI 分两轮执行「非 e2e（`-m "not slow"`）+ e2e」并施加 35% 覆盖率棘轮。UI 重构专项回归见 `test_p0_ui_baseline.py`（7）、`test_p1_ui_foundation.py`（20）、`test_p2_app_shell.py`（14）；安全绕过路径有专门回归用例（`tests/unit/test_p0_security_hardening.py`）。

***

## 📋 目录

- [📌 当前状态](#-当前状态)
- [🌟 核心亮点](#-核心亮点)
- [✨ 功能特性](#-功能特性)
- [🏗️ 系统架构](#-系统架构)
- [⚙️ 计算内核体系](#计算内核体系)
- [🎓 自适应学习系统](#-自适应学习系统)
- [📚 教学法引导引擎](#-教学法引导引擎)
- [🔄 结构化通信协议](#-结构化通信协议)
- [🚀 快速开始](#-快速开始)
- [🧪 测试](#-测试)
- [🛠️ 开发指南](#-开发指南)
- [📁 项目结构](#-项目结构)
- [🔧 技术栈](#-技术栈)
- [🧩 插件系统](#-插件系统)
- [📡 API 接口](#-api-接口)
- [📦 构建与发布](#-构建与发布)
- [📝 路线图](#-路线图)
- [🤝 贡献指南](#-贡献指南)
- [📄 许可证](#-许可证)
- [📬 联系方式](#-联系方式)

***

## 🌟 核心亮点

MathLab 的定位是：**同一个窗口里同时具备几何 DAG 引擎、符号/数值计算、内嵌 JupyterLab、AI 多智能体与插件生态**。

| 能力维度      | 具体做什么                                   |
| :-------- | :--------------------------------------- |
| 执行安全     | 状态栏实时监控、影子状态追踪、子进程沙箱（超时/内存/CPU 看门狗）与 Jupyter 内核沙箱双轨 |
| 界面工程     | 经典 Dock 与可切换的现代 App Shell 双布局；QSS 多文件 token 模板、P1 基础组件库、WebEngine 主题桥 |
| 智能体分工    | 教研组长拆解规划 + 授课讲师逐步讲解，意图识别、自动路由、失败反思重试      |
| 上下文工程    | 按需组装上下文、Token 费用优化、推理结果缓存                |
| 认知建模     | Bloom / ZPD / UDL 学习画像，自适应难度与薄弱点回补       |
| 结构化通信    | `AgentMessage` 统一格式 + `MessageBus` 消息总线（点对点 / 广播 / 按类型订阅） |
| 计算纵深     | SymPy 符号 + SciPy 数值 + 可选 C# 加速内核，缺失自动降级   |

***

## ✨ 功能特性

| 类别                | 特性            | 说明                                         |
| :---------------- | :------------ | :----------------------------------------- |
| 🤖 **L3 多智能体**    | Swarm 协作架构    | 意图识别、自动路由、自我反思与纠错重试                        |
| 📐 **专业几何画板**     | DAG 依赖引擎      | 支持圆锥曲线、约束求解与轨迹追踪                           |
| 🧊 **3D 渲染引擎**    | Three.js 可视化  | 曲面、向量场、等值面、GPU 分形                          |
| 🧮 **CAS 符号计算**   | SymPy 封装      | 方程求解、微积分、极限、因式分解                           |
| 📓 **交互笔记本**      | Cell 笔记本      | Markdown / 代码 / 公式 / 画板混排                  |
| 🧠 **AI 多智能体系统**  | OpenAI 兼容协议接入 | 任意 base_url + 模型名切换；提供商预设见下表说明（10 家清单目前**未接线**） |
| 🔌 **Jupyter 集成** | 内嵌 JupyterLab | Python 与 Qt 双向变量同步                         |
| ⚡ **C# 加速内核**     | pythonnet 桥接  | 几何求交 / FFT / 复数 / 数值积分 / 3D 网格；含可选数值后端（特征值·Cholesky·线性求解） |
| 🛡️ **安全沙箱**      | 双沙箱架构       | 子进程沙箱（超时/内存/CPU 看门狗）+ Jupyter 内核沙箱（状态保持、富输出捕获）     |
| 🎨 **UI 与主题**      | 双布局 / 多文件 QSS | 经典 Dock 与现代 App Shell（`ui_shell_mode`）可切换；light/dark/sepia 三主题 token；9 个基础组件；WebEngine 页面同步主题 |
| 🧩 **插件系统**       | 可扩展 API       | 内置 3D Viewer、ECharts、矩阵工具、微积分工具、动画演示     |
| 🎓 **自适应学习**      | 认知建模          | Bloom/ZPD/UDL 个性化教学                        |
| 📚 **教学法引擎**      | 三维度评估         | 教学质量可控、教育原则约束                              |
| 🔄 **结构化通信**      | 标准协议          | Agent 间可靠消息传递                              |

***

## 🏗️ 系统架构

### 五层架构体系

```
┌────────────────────────────────────────────────────────────────────────┐
│                       用户界面层 (UI Layer)                            │
│ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐   │
│ │2D 画板 │ │3D 画板 │ │笔记本  │ │命令面板│ │Agent UI│ │Jupyter │   │
│ └────────┘ └────────┘ └────────┘ └────────┘ └────────┘ └────────┘   │
├────────────────────────────────────────────────────────────────────────┤
│                      业务逻辑层 (Core Layer)                           │
│ ┌────────────────────────────────────────────────────────────────┐    │
│ │ 几何引擎 (DAG)   CAS 数学总线   动画引擎   多智能体路由管理    │    │
│ │ 自适应学习引擎   教学法引擎     消息总线    Agent 通信协议     │    │
│ └────────────────────────────────────────────────────────────────┘    │
├────────────────────────────────────────────────────────────────────────┤
│                      扩展与数据引擎 (Data & VM Layer)                  │
│ ┌────────────────────────────────────────────────────────────────┐    │
│ │ Plugin VM        NumEngine      WebEngine Sandbox              │    │
│ └────────────────────────────────────────────────────────────────┘    │
├────────────────────────────────────────────────────────────────────────┤
│                      安全隔离层 (Sandbox Layer)                        │
│ ┌────────────────────────────────────────────────────────────────┐    │
│ │  Python REPL (subprocess)  │  WebEngine Sandbox  │  Plugin VM │    │
│ └────────────────────────────────────────────────────────────────┘    │
├────────────────────────────────────────────────────────────────────────┤
│                      数据与协作层 (Data Layer)                         │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐                 │
│ │ 项目文件 │ │ 文件索引 │ │ 自动存档 │ │ 插件目录 │                 │
│ │ (.mathlab)│ │(FileIndex)│ │(AutoSaver)│ │          │                 │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘                 │
│  规划中（本仓库尚无实现）：WebSocket 实时协作 · 跨设备/云端同步 · 云端资源库  │
└────────────────────────────────────────────────────────────────────────┘
```

### UI 布局与主题工程

- **主题真源**：`utils/theme_tokens.py` 提供 light / dark / sepia 三套 token；`utils/theme_manager.set_theme()` 渲染 `ui/qss/*.qss`（8 个模板，按文件名排序拼接，`${token}` 占位符，0 个硬编码 HEX）后执行全应用唯一一次 `app.setStyleSheet()`。新增色值必须先补三主题 token，再在 QSS 中引用。
- **P1 基础组件**：`ui/components/` 提供 9 个组件（`Card` / `SectionHeader` / `Badge` / `EmptyState` / `LoadingState` / `Field` / `IconButton` / `SegmentedControl` / `ListRow`），样式只写在 `ui/qss/60_components.qss` 的 `ml*` 命名空间，Python 侧零内联样式、零硬编码色值。
- **P2 现代外壳（App Shell）**：`ui/shell/` 提供 ActivityBar（工作区导航）、Sidebar（代数 / 函数探索器）、WorkspaceStack（画布 / 笔记本 / GeoGebra / Jupyter / AI）、BottomPanel（Python / 数学控制台）、Inspector（属性 / 算法可视化）。默认布局仍为经典 Dock（`ui_shell_mode="classic"`）；可在「视图 → 现代外壳」或配置中切到 `modern`，`adapters` 负责经典↔现代布局转换，`ui/session_state.py`（schemaVersion=2）额外保存 shell 页签；经典布局与 4 个中央 Tab 契约保持不变。
- **WebEngine 主题桥**：Omni-Bar / Monaco / Jupyter / ECharts 页面通过 `utils/theme_bridge.py`（`--ml-*` CSS 变量 + `__mathlabApplyTheme` 钩子）与 `ui/web_theme.py` 同步主题。
- **设计文档**：`mathlab/docs/UI_SYSTEM_DESIGN.md`、`mathlab/docs/UI_REFACTOR_BASELINE.md`、`mathlab/docs/UIUX_PRD.md`。

### 核心引擎详解

#### GeometryEngine（几何引擎）

基于有向无环图（DAG）的依赖管理，支持几何对象的创建、更新和约束求解。

**支持的几何对象：**

- **基础对象**：点（Point）、线段（Segment）、直线（Line）、圆（Circle）
- **圆锥曲线**：椭圆（Ellipse）、双曲线（Hyperbola）、抛物线（Parabola）、一般圆锥曲线（ConicSection）
- **函数图像**：显式函数（FunctionPlot）、隐函数（ImplicitPlot）、极坐标函数（PolarPlot）
- **高级对象**：多边形（Polygon）、轨迹（Locus）

#### CASProvider（符号计算引擎）

封装 SymPy 提供表达式化简、方程求解、微积分运算等功能；SymPy 采用惰性加载（首次使用时导入），自适应积分与数值微分会路由到 C# `FastCalculus`（缺少 pythonnet/.NET 时自动降级到 SciPy）。

#### Agent Registry & Tools（多智能体系统）

内建专家名片表（`core/agent_registry.py`），各专家共享 `core/ai_tools.py::AVAILABLE_TOOLS` 工具集：

| 专家 ID      | 名称   | 图标 | 职责                                                   |
| :--------- | :--- | :- | :----------------------------------------------------- |
| `planner`  | 教研组长 | 🎓 | 拆解 3–5 个教学步骤，协调解析几何与数据可视化专家 |
| `general`  | 通用数学助手 | 🧠 | Thought / Action / Observation 闭环求解 |
| `geometry` | 解析几何专家 | 📐 | 编写 NumPy / SciPy 代码并调用几何画板绘图 |
| `quiz`     | 出题考官 | 📝 | 根据知识点或画板状态出题、给标准答案与解析 |
| `dataviz`  | 数据可视化专家 | 📊 | 生成交互式图表并通过内置渲染桥接器展示 |

#### Notebook（交互笔记本）

SageMath 风格的 Cell 笔记本，支持 Markdown 和代码单元格的混合编排；每个笔记本持有独立的 `OctaveBridge` 计算内核（`MathLabNotebook.kernel`）。

### 计算内核体系

除几何引擎与符号引擎外，MathLab 的计算能力由四类内核构成：

| 类别 | 内核 | 位置 | 说明 |
| :--- | :--- | :--- | :--- |
| **Python 计算内核** | `NumEngine` | `core/num_engine.py` | NumPy/SciPy 数值内核（防腐层）：线性代数、数值微积分、优化、信号处理、统计 |
| | `OctaveBridge` | `core/octave_bridge.py` | MATLAB/Octave 语法桥接内核：语法翻译后在 `self.env` 工作区执行，带 `plot_requested` / `slider_requested` 信号 |
| | `CASProvider` | `core/cas_provider.py` | SymPy 符号计算内核（懒加载 + 结果缓存） |
| **C# 加速内核** | `FastGeometry`（`cs_geometry`） | `core/cs_geometry_engine.py` | 直线 / 圆求交，内存池化 |
| | `FastCalculus`（`cs_calculus`） | `core/cs_calculus_engine.py` | 自适应积分、数值微分（Python 委托回调） |
| | `FastFFT`（`cs_fft`） | `core/cs_fft_engine.py` | 频谱分析 |
| | `FastComplex`（`cs_complex`） | `core/cs_complex_engine.py` | Mandelbrot / Julia 分形渲染 |
| | `FastMesh3D`（`cs_mesh_3d`） | `core/cs_mesh_engine.py` | 3D 波纹曲面网格生成 |
| | `FastMath`（`CsNumEngine`） | `core/cs_num_engine.py` | 特征值 / Cholesky / 线性求解；**可选**数值后端，默认关闭（见下文） |
| **沙箱执行内核** | `SandboxProcess` / `SandboxManager` | `core/sandbox.py` | 独立 Python 子进程 + JSON IPC + 看门狗线程（超时/内存/CPU）+ AST 白名单校验，服务 Python 控制台 |
| | `JupyterSandbox` | `core/jupyter_manager.py` | 真正的 ipykernel 内核（jupyter_client）：状态保持、超时中断、富文本/图像输出捕获、内存监控 |
| **几何内核** | `GeometryEngine` | `core/geometry_engine.py` | 主画板内核：Qt 信号 + DAG 依赖传播 + 最小二乘约束求解 |
| | `GeometryEngine`（GeoGebra 版） | `core/geogebra_engine.py` | Mini GeoGebra 面板的独立 `GeoEntity` 父子依赖树内核 |

#### 可选 C# 数值后端（FastMath）

`NumEngine` 的 `eigenvalues` / `cholesky` / `solve_linear_system` 可切换到 C# `FastMath` 实现，任何失败都会自动回退到 NumPy/SciPy：

```bash
# 环境变量启用
set MATHLAB_CS_NUM_ENGINE=1        # Windows
export MATHLAB_CS_NUM_ENGINE=1     # macOS / Linux
```

```python
# 或在代码中显式启用
from mathlab.core.num_engine import NumEngine

engine = NumEngine(prefer_csharp=True)
print(engine.csharp_backend_enabled)   # True（引擎可用时）
```

> ⚠️ **默认关闭的原因**：实测 C#/MathNet 路径慢于 SciPy/LAPACK（600×600 方阵：Cholesky 61.7ms vs 7.3ms、线性求解 79.7ms vs 8.2ms、特征值 1212ms vs 904ms），瓶颈在 MathNet 托管实现与 pythonnet 跨语言封送。该后端定位为"可切换 / 可降级"能力，而非默认加速路径；在缺少 SciPy 的环境中可作为备用实现。

***

## 🎓 自适应学习系统

基于论文《From MOOC to MAIC》设计的自适应学习引擎，实现个性化教学体验。

### 学生认知模型（StudentModel）

多维度追踪学习状态：

| 维度        | 说明                               |
| :-------- | :------------------------------- |
| **知识掌握度** | 各知识点的掌握程度（0.0\~1.0，EMA 平滑更新）     |
| **认知层级**  | 当前 Bloom 认知层级（记忆→理解→应用→分析→评价→创造） |
| **学习偏好**  | 视觉型/分析型/语言型/均衡型（UDL 多元表达）        |
| **薄弱知识点** | 掌握度低于 40% 的知识点列表                 |
| **参与度**   | 学习活跃度评分（0.0\~1.0）                |
| **互动历史**  | 最近 200 条互动记录                     |

### 最近发展区（ZPD）

动态调整内容难度，确保"跳一跳够得着"：

```
┌─────────────────────────────────────────────────────────────┐
│  恐慌区 ──────── 挑战区 ──────── 舒适区 ──────── 已有知识   │
│    ↑               ↑               ↑                       │
│   禁止          需要引导        独立完成                    │
│   直接跳转      用于成长        建立信心                    │
└─────────────────────────────────────────────────────────────┘
```

### 持久化存储

学生画像自动保存到 `~/.mathlab/student_profiles/`，跨会话保持学习进度。

***

## 📚 教学法引导引擎

基于教育理论的内容生成与质量评估系统。

### 教学法约束注入

将教育理论转化为 LLM 可执行的教学约束：

| 理论               | 应用                  |
| :--------------- | :------------------ |
| **Bloom 分类法**    | 教学步骤覆盖认知层级梯度，每步标注层级 |
| **Vygotsky ZPD** | 内容难度落在最近发展区内        |
| **UDL**          | 多元表达：每个概念至少用两种方式呈现  |
| **苏格拉底式**        | 禁止直接给答案，以引导式提问结尾    |

### 三维度质量评估

| 维度         | 权重  | 评估内容                 |
| :--------- | :-- | :------------------- |
| **内容理解**   | 40% | 公式/解释/中间步骤/内容长度      |
| **上下文连贯性** | 25% | 认知层级梯度/跨度/逻辑连接词      |
| **教学设计**   | 35% | 苏格拉底约束/UDL多元表达/脚手架约束 |

### 质量评估闭环

```
教学内容生成 → 三维度评估 → 生成改进反馈 → 注入 LLM 迭代优化
```

***

## 🔄 结构化通信协议

替代原有基于回调函数的 ad-hoc 通信方式。

### 消息类型（MessageType）

| 类型                                    | 用途     |
| :------------------------------------ | :----- |
| `TASK_REQUEST`                        | 请求执行任务 |
| `TASK_RESULT`                         | 任务执行结果 |
| `TASK_PROGRESS`                       | 任务进度更新 |
| `TASK_ERROR`                          | 任务执行错误 |
| `QUERY` / `RESPONSE`                  | 查询与响应  |
| `COLLABORATION_REQUEST/ACCEPT/REJECT` | 协作请求   |
| `NOTIFICATION` / `BROADCAST`          | 通知与广播  |

### 消息流转示例

```
PlannerAgent → (TASK_REQUEST) → GeometryAgent
GeometryAgent → (TASK_RESULT) → PlannerAgent
PlannerAgent → (TASK_PROGRESS) → 广播给所有订阅者
```

***

## 🚀 快速开始

### 环境要求

| 项目         | 要求                                  |
| :--------- | :---------------------------------- |
| **Python** | 3.10 – 3.12（CI 矩阵；MyPy 基线为 3.11）      |
| **GUI 依赖**   | PySide6 ≥ 6.6.0（见根 `requirements.txt`）       |
| **操作系统**   | Windows 10+、macOS 12+、Ubuntu 20.04+ |
| **内存**     | 建议 8GB 以上                           |
| **磁盘空间**   | 至少 2GB 可用空间                         |
| **可选**     | .NET SDK（编译 C# 加速内核）、JupyterLab（内嵌工作区） |

### 安装步骤

#### 方式一：从源码安装（推荐）

```bash
# 1. 克隆仓库
git clone https://github.com/JenTsao/Axiom-Mathematics-Panel.git
cd Axiom-Mathematics-Panel

# 2. 创建虚拟环境
python -m venv venv

# 3. 激活虚拟环境
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

# 4. 安装依赖（根目录清单与 CI 一致；mathlab/requirements.txt 为打包用清单）
pip install -r requirements.txt

# 5.（可选）安装可选依赖：AI 拟合 / 神经网络 / 高级可视化
#    方式一：extras 安装（等价于 mathlab[ai|neural|visualization|full]）
pip install -e "./mathlab[full]"
#    方式二：使用可选依赖清单
pip install -r mathlab/requirements-optional.txt

# 6.（可选）编译 C# 加速内核（需要 .NET SDK；未编译时相关模块自动降级，不影响启动）
dotnet build MathLab.CSharpEngine/MathLab.CSharpEngine.csproj -c Release

# 7. 安装开发工具（可选）
pip install pre-commit
pre-commit install
```

#### 方式二：使用预编译包

从 [Releases](https://github.com/JenTsao/Axiom-Mathematics-Panel/releases) 页面下载对应平台的安装包（以 v1.0.0 为例）：

- **Windows**：安装程序 `MathLab-1.0.0-Windows-Setup.exe`（推荐，含中文/英文安装向导与许可协议页），或便携包 `MathLab-v1.0.0-Windows.zip`（解压即用）
- **macOS**：`MathLab-v1.0.0-macOS.zip`（解压后将 MathLab.app 拖入「应用程序」）
- **Linux**：`MathLab-v1.0.0-Linux.tar.gz`（解压后运行 `MathLab/MathLab`）

### 启动应用

```bash
# 开发模式（标准入口）
python mathlab/main.py

# 若报 No module named 'mathlab'：main.py 只把 mathlab/ 加入 sys.path，
# 需要 PYTHONPATH=. （PowerShell: $env:PYTHONPATH="."）或 pip install -e ./mathlab
```

> `python -m mathlab` **不可用**：仓库里没有 `mathlab/__main__.py`。

### 快速验证

启动后，在底部 **Python 控制台**（或 Jupyter 工作区）中输入以下命令验证安装——这些快捷函数由 `python_repl.update_namespace()` 注入：

```python
# ── 测试几何引擎（坐标参数；返回对象 ID，名称自动生成如 P1/P2）──
p1 = draw_point(0, 0)
p2 = draw_point(3, 4)
draw_segment(p1, p2)          # 用对象 ID 连接线段
draw_circle(p1, 2.5)          # 以 p1 为圆心、半径 2.5

# ── 测试函数绘图 ──
plot_function("sin(x)/x", x_range=(-10, 10))

# ── 测试 CAS（返回 dict：solutions 为 LaTeX 列表，raw_solutions 为 SymPy 结果）──
from mathlab.core.cas_provider import CASProvider

cas = CASProvider()
result = cas.solve_equation("x**2 - 4", "x")
print(result["raw_solutions"])   # [-2, 2]
print(result["solutions"])       # ['-2', '2']
```

***

## 🧪 测试

### 运行测试

```bash
# 运行全部测试（在仓库根目录执行；testpaths 已在 pyproject.toml 指定）
python -m pytest

# 跳过慢测试与非 e2e 测试（CI 第一轮）
python -m pytest mathlab/tests/ --ignore=mathlab/tests/e2e -m "not slow"

# 单独运行端到端测试（CI 第二轮，--cov-append 合并覆盖率）
python -m pytest mathlab/tests/e2e/

# 运行特定目录 / 文件
python -m pytest mathlab/tests/unit/
python -m pytest mathlab/tests/unit/test_num_engine.py -v

# 覆盖率报告（addopts 已默认启用，产物输出到 test-results/）
python -m pytest --cov=mathlab --cov-report=term-missing
```

### 测试配置

测试配置位于根目录 `pyproject.toml`：

```toml
[tool.pytest.ini_options]
testpaths = ["mathlab/tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
addopts = [
    "-v",
    "--tb=short",
    "--strict-markers",
    "--junitxml=test-results/results.xml",
    "--cov=mathlab",
    "--cov-report=term-missing",
    "--cov-report=html:test-results/coverage",
    "--cov-report=xml:test-results/coverage.xml",
    "--cov-branch",
]
markers = [
    "unit: fast isolated unit tests",
    "integration: multi-component integration tests",
    "e2e: end-to-end UI tests requiring Qt event loop",
    "slow: marks tests as slow (deselect with '-m \"not slow\"')",
    "qt: marks tests that require Qt event loop",
]
```

### 测试分类

| 类别      | 规模与范围                     | 命令                                                         |
| :------ | :--------------------- | :--------------------------------------------------------- |
| 单元测试    | 35 个文件 / 670 条：引擎、模型、后端、UI 组件与回归 | `pytest mathlab/tests/unit/`                               |
| 集成测试    | 2 个文件 / 12 条：模块间交互（几何 DAG、Octave/NumEngine） | `pytest mathlab/tests/integration/`                        |
| 端到端测试   | 1 个文件 / 2 条：需要 Qt 事件循环的面板流程 | `pytest mathlab/tests/e2e/`                         |
| 顶层结构与插件回归 | 2 个文件 / 58 条：分层架构断言、内置插件功能回归 | `pytest mathlab/tests/test_architecture_refactor.py mathlab/tests/test_plugin_p0.py` |

### 新增测试覆盖（3.8）

| 模块                      | 测试数量     | 覆盖率 |
| :---------------------- | :------- | :-- |
| `student_model.py`      | 36 项     | 92% |
| `pedagogical_engine.py` | 32 项     | 97% |
| `agent_message.py`      | 26 项     | 90% |
| `plugins/calculus_tools` + `plugins/animation_studio` | 32 项 | 88% / 62% |
| `num_engine_backend`（3.8.x 新增） | 21 项 | C# 后端开关/路由/失败回退 + 真实引擎一致性 |
| **新增小计**                  | **147 项**（3.8 新增 126 项 + 3.8.x 新增 21 项） | —   |

> 全量测试规模：**40 个测试文件、742 条 `def test_` 用例**（unit 35/670、integration 2/12、e2e 1/2、顶层 2/58；未计 `parametrize` 展开）。CI 分两轮执行：先跑 `mathlab/tests/` 排除 `e2e` 并 `-m "not slow"`，再单独跑 e2e，最后合并覆盖率并以 35% 为棘轮下限（`test.yml`）。
> 其中 `test_num_engine_backend.py`（21 条）含 6 项"真实 C# 引擎"测试：本地具备 pythonnet + DLL 时执行、CI 自动跳过，用于防止静默回退掩盖后端故障。
> UI 重构专项回归：`test_p0_ui_baseline.py`（7 条）、`test_p1_ui_foundation.py`（20 条）、`test_p2_app_shell.py`（14 条）以及 `test_p1_hardening.py`（依赖清单一致性 / 沙箱规则 parity 等）。

***

## 🛠️ 开发指南

### 开发环境搭建

```bash
# 安装运行 + 测试依赖（根清单与 CI 一致）
pip install -r requirements.txt

# （可选）安装可选依赖：AI 拟合 / 神经网络 / 高级可视化
pip install -r mathlab/requirements-optional.txt

# 安装质量工具与 pre-commit（与 CI 一致）
pip install black isort flake8 flake8-pyproject mypy types-PyYAML pylint bandit safety pre-commit

# 安装 pre-commit hooks（可选）
pre-commit install
```

### IDE 配置

#### VS Code

推荐安装以下扩展：

- Python (ms-python.python)
- Pylance (ms-python.vsc-python-indent)
- Python Indent (KevinRose.vsc-python-indent)

项目已包含 `.vscode/settings.json` 配置。

#### PyCharm

1. 打开项目根目录
2. 配置 Python 解释器为 `venv/Scripts/python`
3. 标记 `mathlab` 为 Sources Root

### 代码规范

项目使用与 CI 完全一致的工具链（配置文件：`.flake8`、`.pylintrc`、`mypy.ini`、`.bandit`、`pyproject.toml`）：

| 工具                   | 用途                | 说明                                                       |
| :------------------- | :---------------- | :---------------------------------------------------------- |
| **Black**            | 代码格式化（120 列）      | 校验带 `--check ... --diff`；去掉 `--check` 即可自动修复 |
| **isort**            | 导入排序（black profile） | 校验带 `--check-only ... --diff`；去掉 `--check-only --diff` 即可自动修复 |
| **Flake8**           | 风格检查              | `--max-line-length=120 --extend-ignore=E203,W503,E501`，排除 `resources` / `logs` |
| **Pylint**           | 静态分析（评分门限 5.0）    | `--disable=R,C --fail-under=5.0 --output-format=parseable` |
| **MyPy**             | 类型检查              | `mypy.ini`（Python 3.11 基线）；`ui.*` / `utils.*` / `plugins.*` 及部分模块整体 `ignore_errors` |
| **Bandit**           | 安全扫描（`-ll`，中危及以上） | `-c .bandit`（跳过 B102 / B307 / B602 / B603） |
| **守卫脚本**             | UI 样式 / i18n / 仓库结构 / 打包配置 | `check_ui_style.py`、`check_i18n.py`、`check_repo_guardrails.py`、`check_build_spec.py` |

```bash
# 格式化检查（与 CI 参数逐字一致；去掉 --check / --check-only --diff 即可自动修复）
black mathlab/ --check --line-length=120 --extend-exclude='mathlab/resources|mathlab/logs' --diff
isort mathlab/ --check-only --profile black --skip-glob='mathlab/resources/*' --skip-glob='mathlab/logs/*' --diff

# 风格、类型与安全检查
flake8 mathlab/ --max-line-length=120 --extend-ignore=E203,W503,E501 \
       --exclude=mathlab/resources/,mathlab/logs/ --count --statistics --show-source
mypy mathlab/ --config-file mypy.ini
pylint mathlab/ --rcfile=.pylintrc --disable=R,C --fail-under=5.0 --output-format=parseable
bandit -r mathlab/ -x mathlab/resources,mathlab/logs -f json -o bandit-report.json -ll -c .bandit

# 守卫脚本
python mathlab/scripts/check_ui_style.py
python mathlab/scripts/check_i18n.py
python mathlab/scripts/check_repo_guardrails.py --report
python mathlab/scripts/check_build_spec.py --report
```

> 提示：Black（120 列）与 isort（profile black，默认 88 列）对 import 行长度的要求不同，超长的 `from x import (...)` 建议使用「多行 + 尾逗号」写法，可同时通过两项检查。

### 调试技巧

#### 使用 VS Code 调试

项目包含 `.vscode/launch.json`，可直接按 F5 启动调试。

#### 日志系统

MathLab 内置完整的日志系统：

```python
from mathlab.utils.logger import get_logger

logger = get_logger(__name__)
logger.info("这是一条信息日志")
logger.debug("这是一条调试日志")
logger.warning("这是一条警告日志")
logger.error("这是一条错误日志")
```

日志文件位于 `mathlab/logs/` 目录。

### 提交规范

使用 Conventional Commits 规范：

```
feat: 新功能
fix: 修复 bug
docs: 文档更新
style: 代码格式调整
refactor: 重构
test: 测试相关
chore: 构建/工具相关
```

***

## 📁 项目结构

```
Axiom-Mathematics-Panel/
├── MathLab.CSharpEngine/             # C# 加速内核（pythonnet 桥接，6 个 Fast* 类）
│   ├── FastMath.cs                   # 数值：特征值 / Cholesky / 线性方程组
│   ├── FastGeometry.cs               # 几何：直线·圆求交（内存池化）
│   ├── FastCalculus.cs               # 数值微积分（自适应积分 / 微分）
│   ├── FastFFT.cs                    # 快速傅里叶变换
│   ├── FastComplex.cs                # 复数运算与分形
│   ├── FastMesh3D.cs                 # 3D 网格 / 波纹曲面
│   ├── MathLab.CSharpEngine.csproj   # C# 项目文件
│   └── bin/{Release,Debug}/netstandard2.0/   # 编译产物
├── installer/                        # Windows Inno Setup 安装包脚本（MathLab.iss + LICENSE.txt + languages/）
├── mathlab/                          # 主包（158 个 .py / 约 3.7 万行；含测试共 205 个 .py / 约 4.9 万行）
│   ├── main.py                       # 应用入口（含 frozen 打包资源定位）
│   ├── __init__.py                   # 延迟导入门面（导出 8 个核心类）
│   ├── setup.py                      # setuptools 配置（extras: ai / neural / visualization / full）
│   ├── build_spec.spec               # 包内 PyInstaller 配置
│   ├── settings.json                 # 运行配置（ipc / ai / sandbox / jupyter / theme / language / ui_shell_mode）
│   ├── requirements.txt              # 打包依赖清单
│   ├── requirements-optional.txt     # 可选依赖（sklearn / torch / onnxruntime / matplotlib / pyqtgraph）
│   ├── config/                       # prompts.yaml（生效）
│   ├── core/                         # 核心层（59 个模块）
│   │   ├── geometry_engine.py        # 几何内核：DAG 依赖 + Qt 信号 + 最小二乘约束求解
│   │   ├── models/                   # 几何模型子包（base / point / line / circle / conic / function / locus / polygon / dag）
│   │   ├── num_engine.py             # 数值内核（NumPy/SciPy，可切换 C# 后端）
│   │   ├── octave_bridge.py          # MATLAB/Octave 语法桥接内核
│   │   ├── cas_provider.py           # 符号计算内核（SymPy 懒加载 + 缓存）
│   │   ├── cs_*_engine.py            # 6 个 C# 内核封装（geometry / calculus / fft / complex / mesh / num）
│   │   ├── sandbox.py                # 子进程沙箱 + SandboxManager
│   │   ├── sandbox_script.py         # 沙箱子进程入口（受限执行）
│   │   ├── sandbox_security.py       # AST 代码安全扫描（父子两道扫描的规则来源）
│   │   ├── expression_guard.py       # 表达式解析唯一安全入口（禁直接用 sympy 的 sympify/parse_expr）
│   │   ├── jupyter_manager.py        # JupyterLab 服务器 + JupyterSandbox（ipykernel）
│   │   ├── ai_manager.py             # AI 管理器（调度 / 配置 / ML 统计）
│   │   ├── ai_engine_worker.py       # 流式 LLM Worker（聚合 tool_calls 并回传信号）
│   │   ├── planner_agent.py          # 教研组长 PlannerAgent + StepResultCollector
│   │   ├── ai_tools.py               # LLM 工具 schema 与校验
│   │   ├── ai_facade.py              # 统一 AI 任务门面
│   │   ├── agent_message.py          # 结构化通信协议（ACP 消息总线）
│   │   ├── agent_registry.py         # 多智能体注册表
│   │   ├── agent_bridge.py           # Agent 后台任务 ↔ UI 桥
│   │   ├── student_model.py          # 学生认知模型 + AdaptiveEngine
│   │   ├── pedagogical_engine.py     # 教学法引擎（Bloom/ZPD/UDL + 质量评估）
│   │   ├── plugin_base.py            # 插件抽象基类
│   │   ├── plugin_manager.py         # 插件扫描 / 激活 / 卸载
│   │   ├── extension_api.py          # 插件安全 API（MathLabAPI）
│   │   ├── async_workers.py          # QRunnable 任务框架（TaskManager）
│   │   ├── canvas_tracker.py         # 画布语义追踪（AI 可读 JSON）
│   │   ├── command_manager.py        # 全局命令注册中心
│   │   ├── context_assembler.py      # JIT 上下文组装
│   │   ├── memory_manager.py         # 对话记忆窗口裁剪
│   │   ├── algo_animator.py          # 算法动画（依赖 networkx）
│   │   ├── animation.py              # Manim 风格绘制动画
│   │   ├── error_manager.py          # 全局异常 / 崩溃报告 / 自动保存
│   │   ├── ipc_client.py / ipc_server.py     # UDP IPC（画板 ↔ 内核）
│   │   ├── geogebra_engine.py        # Mini GeoGebra 依赖引擎
│   │   ├── geometry_helpers.py / smart_guides.py   # 磁吸与辅助线
│   │   ├── skill_manager.py / prompt_manager.py    # 技能库与提示词
│   │   ├── python_repl.py            # Python REPL（命名空间注入）
│   │   ├── notebook.py               # 笔记本数据模型
│   │   └── signals.py                # 主题信号 ThemeSignals（其余旧信号类已标 DEPRECATED）
│   ├── ui/                           # 界面层（65 个 .py：顶层 45 + components 11 + shell 9）
│   │   ├── main_window.py            # 主窗口（组合 7 个 Mixin + QMainWindow）
│   │   ├── _mixin_*.py               # 布局 / 菜单 / 信号 / 命令 / AI / 文件 / 对话框
│   │   ├── canvas.py                 # 几何画布（网格 / 缩放 / LaTeX 渲染）
│   │   ├── algebra_panel.py / properties_panel.py   # 代数列表与属性面板
│   │   ├── notebook_panel.py / markdown_cell.py / code_editor.py  # 笔记本与 Monaco 编辑器
│   │   ├── ai_tools_panel.py / latex_chat_widget.py # AI 面板与 LaTeX 聊天渲染
│   │   ├── jupyter_panel.py / omni_bar.py / command_bar.py        # Jupyter、Omni-Bar、命令面板
│   │   ├── function_explorer_panel.py / signal_lab_panel.py / fractal_gpu_panel.py
│   │   ├── geogebra_canvas.py / geogebra_algebra_panel.py / geometry_panel.py
│   │   ├── algo_vis_panel.py / math_console.py / console.py / quiz_panel.py
│   │   ├── qss/                       # 8 个全局 QSS 模板（按文件名拼接，${token} 占位，0 硬编码 HEX）
│   │   ├── components/                # P1 基础组件库（Card / SectionHeader / Badge / Field / IconButton … 9 个）
│   │   ├── shell/                     # P2 现代外壳（ActivityBar / Sidebar / WorkspaceStack / BottomPanel / Inspector + adapters）
│   │   └── web_theme.py               # WebEngine 主题桥（Qt 侧推送辅助）
│   ├── plugins/                      # 内置插件（5 个）
│   │   ├── plugin_3d_viewer/         # Three.js 3D 画板 v2.0.0（使用 C# FastMesh3D）
│   │   ├── calculus_tools/           # 微积分工具（导数 / 积分 / 极限 / 泰勒）
│   │   ├── animation_studio/         # 动画演示（平移 / 旋转 / 缩放 / 参数动画）
│   │   ├── echarts_viewer/           # ECharts 数据可视化
│   │   └── matrix_tools/             # 矩阵工具
│   ├── utils/                        # 工具层（11 个模块：logger / config_manager / i18n / theme_manager / theme_tokens / theme_bridge / latex_renderer / markdown_service / version 等）
│   ├── data/                         # 数据层（project.py / file_manager.py / project_schema.py，canonical v2.0）
│   ├── tests/                        # 测试（unit 35 / integration 2 / e2e 1 + 顶层 2 = 40 个测试文件 / 742 条用例）
│   ├── locale/                       # 国际化（zh.json / en.json，双语叶键对称）
│   ├── resources/                    # 前端资源（WebView JS/TS、图标、HTML、Monaco、KaTeX）
│   ├── docs/                         # 项目文档（含 UI_SYSTEM_DESIGN.md / UI_REFACTOR_BASELINE.md / api.md 等 13 篇）
│   └── scripts/                      # 6 个守卫脚本（check_ui_style / check_i18n / check_imports / check_repo_guardrails / check_build_spec / check_startup_perf）+ update_i18n.py
├── .github/workflows/                # CI：test / code-quality / build-smoke / dependency-audit / repo-guardrails / secret-scan / perf / release（8 条）
├── .github/actions/linux-gui-deps/   # 公共 composite action：Linux Qt/xvfb 系统依赖（test / build-smoke / perf 共用）
├── .vscode/                          # 编辑器配置
├── .flake8 / .pylintrc / .bandit / mypy.ini      # 质量工具配置
├── pyproject.toml                    # pytest、覆盖率、Black 与 isort 配置
├── requirements.txt                  # 根依赖清单（CI 使用）
├── mathlab.spec                      # 根目录 PyInstaller 配置
├── LICENSE                           # CASAL v1.0 许可证（源可用，禁止 AI/ML 训练）
├── AGENTS.md                         # AI 编码智能体协作指南（架构约定 / 质量门 / 技术债）
└── README.md                         # 项目说明（本文档）
```

***

## 🔧 技术栈

### 核心依赖（运行必须）

| 类别           | 技术       | 版本     | 用途                             |
| :----------- | :------- | :----- | :----------------------------- |
| **GUI 框架**   | PySide6  | ≥6.6.0 | Qt for Python，跨平台桌面 UI（含 WebEngine Addons） |
| **符号计算**     | SymPy    | ≥1.12  | CAS 符号计算引擎                     |
| **数值计算**     | NumPy    | ≥1.26  | 数组运算、线性代数                      |
| **科学计算**     | SciPy    | ≥1.11  | 高级数值算法（含 `least_squares` 约束求解） |
| **图论 / 算法动画** | NetworkX | ≥3.1   | 几何 DAG 与算法动画图生成（运行必需依赖）           |
| **代码补全**     | Jedi     | ≥0.19  | Python 代码智能提示                  |
| **进程监控**     | psutil   | ≥5.9   | 沙箱资源监控（超时/内存/CPU）              |
| **HTTP 客户端** | requests | ≥2.31  | Jupyter IPC 与云端调用              |
| **机器学习**     | scikit-learn | ≥1.3  | AI 拟合与聚类                       |
| **绘图**       | matplotlib ≥3.8 / pyqtgraph ≥0.13 | — | 图表与实时曲线                        |
| **LLM 客户端**  | openai   | ≥1.0   | 多提供商大模型接入（兼容 OpenAI 协议）        |
| **配置与渲染**    | PyYAML ≥6.0 / markdown ≥3.5 / Pygments ≥2.17 | — | 提示词模板、Markdown 渲染、语法高亮         |
| **Jupyter**  | jupyterlab ≥4.0 / jupyter\_client ≥8.0 / ipykernel ≥6.0 / jupyter\_server ≥2.0 | — | 内嵌 JupyterLab 与内核沙箱            |
| **Python ↔ .NET** | pythonnet | ≥3.0 | C# 加速内核桥接（缺失时自动降级）             |

> 根 `requirements.txt`（CI 唯一安装来源）、`mathlab/requirements.txt`（打包用）与 `mathlab/setup.py` 的 `install_requires` 保持同一套运行依赖与版本下界，由 `tests/unit/test_p1_hardening.py::TestDependencyParity` 自动守护；改一份必须同步另两份。

### AI 集成（多提供商）

| 组件                                                | 用途           |
| :------------------------------------------------ | :----------- |
| OpenAI 兼容客户端（`openai` SDK）                        | 实际生效的调用路径：读 `settings.json` 的 `ai_api_key` / `ai_base_url` / `ai_model`，可指向任何 OpenAI 协议兼容网关 |
| 提供商预设清单（OpenAI / Claude / Gemini / DeepSeek / Kimi / MiniMax / 通义千问 / 智谱 / 豆包 / Ollama，共 10 家） | ~~`mathlab/config/ai_providers.json`~~（零引用死代码，连同其读取者 `core/ai_provider_config.py` 已删除）；偏好设置里另有一份硬编码的 4 家模板；Claude / MiniMax 的非兼容端点在这条路径下不可用 |
| Function Calling                                  | 工具调用协议（工具结果尚未回填进上下文，见「当前状态」） |
| Streaming                                         | 流式响应         |

### 可选依赖（按需安装）

```bash
# AI 机器学习能力
pip install mathlab[ai]

# 深度学习能力
pip install mathlab[neural]

# 高级可视化
pip install mathlab[visualization]

# 全部可选依赖
pip install mathlab[full]
```

### C# 加速内核

| 模块                                         | 用途                    |
| :----------------------------------------- | :-------------------- |
| `MathLab.CSharpEngine` (.NET Standard 2.0) | 通过 pythonnet 桥接的本地加速库 |
| FastGeometry                               | 几何求交（直线 / 圆），内存池化                                                          |
| FastCalculus                               | 自适应数值积分与微分（Python 委托回调）                                                    |
| FastComplex                                | 复数运算与分形渲染                                                                 |
| FastFFT                                    | 快速傅里叶变换                                                                   |
| FastMesh3D                                 | 3D 网格 / 波纹曲面生成                                                            |
| FastMath                                   | 特征值 / Cholesky / 线性方程组；**可选**数值后端，默认关闭（详见「计算内核体系 · 可选 C# 数值后端」）         |
| MathNet.Numerics                           | C# 数值计算基础库                                                                |

> C# 内核未编译或环境缺少 pythonnet 时，各 `cs_*_engine` 模块会安全降级（导入不抛异常），对应功能回退到 Python 实现或提示不可用。

### 开发工具

| 工具                                  | 用途                                             |
| :---------------------------------- | :--------------------------------------------- |
| pytest / pytest-qt / pytest-cov     | 单元与 UI 测试、覆盖率报告                                |
| black / isort / flake8 / pylint / mypy | 格式化、导入排序、风格、静态分析、类型检查                       |
| bandit / safety / pip-audit         | 安全扫描与依赖漏洞检查（`bandit -ll`；`pip-audit` / `safety` / `npm audit` 统一在 `dependency-audit.yml`，依赖变更 + 每周定时触发） |
| gitleaks / actionlint               | 密钥扫描与 GitHub Actions 工作流检查                     |
| PyInstaller                         | 应用打包（`mathlab.spec` 或 `mathlab/build_spec.spec`，ONEDIR） |
| pre-commit                          | Git hooks（可选，`.pre-commit-config.yaml`）              |

***

## 🧩 插件系统

MathLab 支持插件扩展，内置以下插件：

### 内置插件

| 插件                     | 功能                                                            |
| :--------------------- | :---------------------------------------------------------- |
| **3D Viewer**（v2.0.0） | 参数曲面、隐函数曲面、向量场可视化、交互式旋转/缩放；60FPS 波纹曲面（C# FastMesh3D）+ Three.js 渲染 |
| **ECharts Viewer**     | 柱状图、折线图、饼图、散点图、热力图、实时数据更新                                   |
| **Matrix Tools**       | 矩阵可视化、特征值/特征向量、SVD 分解、矩阵运算                                  |
| **Calculus Tools**     | 导数与切线、定积分（带阴影区域）、极限、泰勒展开；计算结果可一键绘制到几何画板                     |
| **Animation Studio**   | 平移/旋转/缩放几何变换动画、函数参数动画（如 `sin(a*x)` 中 `a` 连续变化）、缓动函数、播放控制     |

### P0 插件功能详解

#### Calculus Tools（微积分工具）

基于 `CASProvider`（SymPy 封装）+ `GeometryEngine` 的可视化微积分面板：

- **导数与切线**：求 `f'(x)` 符号表达式，并在指定 `x₀` 处绘制切线 `FunctionPlot`
- **定积分**：计算 `∫ₐᵇ f(x)dx` 精确值，阴影区域通过多边形对象可视化
- **极限**：支持 `x → x₀` 与 `x → ±∞`，自动检测左右极限
- **泰勒展开**：在 `x₀` 处展开到 `n` 阶，将逼近多项式绘制为函数曲线

设计要点：
- `_plotted_ids` 追踪所有生成的几何对象，`cleanup()` 时统一清理
- 所有 CAS 调用通过 `try/except` 包装，错误信息回显到状态栏
- 通过 `getattr(self.api, "_main_window")` 防御式访问 `geometry_engine` 与 `cas_provider`

#### Animation Studio（动画演示）

基于 `QTimer` + `_anim_state` 状态机的动画引擎：

- **平移（Translate）**：所有选中点按 `Δx, Δy` 平移
- **旋转（Rotate）**：以 `(cx, cy)` 为中心、`θ°` 为角度旋转
- **缩放（Scale）**：以 `(cx, cy)` 为中心、`k` 为因子缩放
- **函数参数动画（Param Func）**：表达式 `f(a, x)` 中的参数 `a` 在 `[a_start, a_end]` 区间连续变化，实时刷新 `FunctionPlot`

设计要点：
- 缓动函数 `_ease_in_out(t) = 0.5 * (1 - cos(πt))` 实现平滑加减速
- `block_signals(True)` 批量更新点位置后手动 `_notify()` 触发画布刷新
- 停止/暂停时通过 `_restore_originals()` 恢复点原始坐标
- `_start_param_func` 返回 `True/False`，`_on_play` 检查返回值避免无效状态切换

### 开发自定义插件

```python
from mathlab.core.plugin_base import MathLabPlugin


class MyPlugin(MathLabPlugin):
    """自定义插件示例

    放置位置：``mathlab/plugins/<插件目录>/main.py``。
    ``PluginManager`` 会 importlib 导入该模块并**无参实例化**，
    随后以插件专属的 ``MathLabAPI`` 调用 ``on_activate(api)``。
    """

    name = "My Plugin"        # 类属性，不是构造函数参数
    version = "1.0.0"
    author = "Your Name"
    description = "插件说明"

    def on_activate(self, api):
        """激活：注册命令 / 添加侧边栏面板"""
        self.api = api
        api.register_command("my.command", "示例命令", self.my_handler, "我的分类")
        api.print_to_console("MyPlugin 已激活", "info")

    def on_deactivate(self):
        """停用：释放插件持有的定时器、监听器等资源。

        命令与面板由 api.cleanup() 统一注销，无需逐个反注册。
        """
        pass

    def my_handler(self, *args):
        """命令处理器"""
        print("Hello from MyPlugin")
```

> ⚠️ 两个易错点：① 插件**必须能被无参构造**（`MyPlugin()`），不要定义带参数的 `__init__`；② 生命周期方法是 `on_activate` / `on_deactivate`，而非 `activate` / `deactivate`，且 `MathLabAPI` **没有** `unregister_command` 方法（清理由 `api.cleanup()` 完成）。

***

## 📡 API 接口

### Python 包 API（延迟导入）

MathLab 作为标准 Python 包暴露顶级类，支持按需延迟加载避免启动时阻塞：

```python
import mathlab

# 延迟加载核心类（仅在访问时触发实际导入）
window = mathlab.MainWindow()          # 需配合 QApplication 使用
geometry = mathlab.GeometryEngine()
cas = mathlab.CASProvider()
ai = mathlab.AIManager()
repl = mathlab.PythonREPL()
project = mathlab.ProjectManager()
sandbox = mathlab.SandboxManager()
animator = mathlab.AlgoAnimator()
```

> `MainWindow` 需先创建 `QApplication`，且会初始化全部引擎、插件与 IPC 服务；仅做库调用时建议直接使用其余核心类。

### Python REPL 命名空间 API

应用启动时，`python_repl.update_namespace()` 会自动注入一系列快捷函数到 Jupyter 内核中：

```python
# ── 几何绘制 ──
draw_point(x, y)                # 绘制点
draw_segment(p1, p2)            # 绘制线段
draw_circle(center, radius)     # 绘制圆
draw_ellipse(center_id, a, b)   # 绘制椭圆
draw_hyperbola(center_id, a, b) # 绘制双曲线
draw_parabola(vertex_id, p, direction) # 绘制抛物线

# ── 函数绘图 ──
plot_function(expr, x_range=(-10, 10))  # 显式函数
plot_implicit(expr, x_range, y_range)    # 隐函数
plot_polar(expr, theta_range=(0, 2π))   # 极坐标函数

# ── CAS 运算 ──
solve(equation, var)          # 方程求解
simplify(expression)          # 化简
integrate(expr, var)          # 积分
differentiate(expr, var)      # 求导
limit(expr, var, point)       # 极限
```

### IPC 通信

MathLab 使用 UDP 协议进行进程间通信（Qt 主进程 ↔ Python 内核）：

- **发送端口**：45678（Python → Qt）
- **接收端口**：45679（Qt → Python）

***

## 📦 构建与发布

### 使用 PyInstaller 构建

```bash
# 方式一：使用根目录配置
pyinstaller mathlab.spec

# 方式二：使用包内配置
pyinstaller mathlab/build_spec.spec

# 输出位于 dist/ 目录
```

> 仓库两份 spec 均为 **ONEDIR** 布局。CI 在测试与打包前都会先构建前端产物（`cd mathlab/resources/web_src && npm ci && npm run build:all`）并执行 `dotnet build MathLab.CSharpEngine/MathLab.CSharpEngine.csproj -c Release`；本地构建可跳过 C# 内核（未构建时应用可正常运行，相关模块自动降级）。打包配置可用 `python mathlab/scripts/check_build_spec.py --report` 做零依赖静态校验，加 `--import-smoke` 可在独立子进程中做导入冒烟（不触碰 `mathlab.main`）。

### 使用 Nuitka 构建（社区方案，未纳入 CI）

仓库未提供 Nuitka 专用配置或流水线，发布构建统一使用 PyInstaller。如自行尝试，需要额外处理 QtWebEngine / Jupyter 资源与 `mathlab/resources/dist` 前端产物：

```bash
python -m nuitka --standalone --enable-plugin=pyside6 mathlab/main.py
```

### CI/CD 工作流

项目使用 GitHub Actions 进行自动化，共 8 条工作流（`.github/workflows/`）：

| 工作流 | 触发 | 执行内容 |
| :--- | :--- | :--- |
| **test.yml** | push / PR（`main`、`develop`，路径过滤）+ 手动 | 2 轮 pytest：先跑非 e2e（`--ignore=mathlab/tests/e2e -m "not slow"`），再单独跑 e2e（`--cov-append`）；覆盖率 XML 固定写 `test-results/coverage.xml`，棘轮 ≥35%。PR 仅 1 个 job（Ubuntu × Python 3.11），push main / 手动展开 3 OS × Python 3.10/3.11/3.12；Linux 侧用 xvfb + GUI 依赖 |
| **code-quality.yml** | push / PR（`mathlab/**.py`、locale、依赖清单、质量工具配置、workflow 路径）+ 手动 | `static-lint`（Flake8 / Bandit / Black / Isort / UI 样式守卫 / i18n 守卫 / `check_imports.py` 导入完整性）、`pylint`、`mypy`、`actionlint`、汇总 `summary`；任一检查未通过时汇总任务同步以失败退出 |
| **build-smoke.yml** | push / PR（打包相关路径）+ 手动 | `spec-static`（`check_build_spec.py` 零依赖静态校验）→ `pyinstaller`（PR 仅 Ubuntu；push/手动 Linux + Windows），Linux 安装 PySide6 图形依赖后打包 ONEDIR，做产物结构检查 + 子进程隔离导入冒烟 |
| **dependency-audit.yml** | 每周一 03:00 UTC + 依赖清单 / `web_src` lockfile 变更 + 手动 | `pip-audit`（根与包内清单）、`safety`（根清单）、`npm audit --audit-level=high`（`web_src`）+ 三份依赖清单一致性校验（`TestDependencyParity`） |
| **repo-guardrails.yml** | push / PR（`mathlab/**.py`、locale、version、LICENSE、AGENTS 等路径）+ 手动 | `check_repo_guardrails.py`：超大文件 / 复杂度棘轮、版本与许可证一致、locale 双语对称 |
| **secret-scan.yml** | push / PR + 手动（无路径过滤） | `gitleaks`（完整 git 历史）+ 校验 `mathlab/settings.json` 的 `ai_api_key` 为空 |
| **perf.yml** | push / PR（源码 / QSS / locale / 依赖变动）+ 手动 | 启动性能守卫（`check_startup_perf.py`）：入口导入 / MainWindow 装配 / 首屏耗时棘轮；启动期重依赖泄漏与提前创建 `QWebEngineView` 为硬门禁 |
| **release.yml** | 推送 `v*.*.*` 标签（排除 `v*-*` 预发布）/ 手动（必须填 `tag`） | 3 OS 矩阵构建（PyInstaller；Windows 额外用 Inno Setup 生成安装包）→ 发布 GitHub Release → 失败通知 |

所有 Linux GUI 作业共用 `.github/actions/linux-gui-deps` 安装 Qt / Xvfb / OpenGL 系统依赖（含 `libxcb-cursor0`）；工作流中的 `uses:` 统一锁定到 Node 24 运行时版本的提交 SHA（行尾标注版本号）。

### 版本管理

版本号遵循语义化版本（Semantic Versioning）：

- **主版本号**：不兼容的 API 变更
- **次版本号**：向下兼容的功能新增
- **修订号**：向下兼容的问题修复

***

## 📝 路线图

### 版本历史

当前版本 **1.0.0**（`mathlab/utils/version.py` 是唯一真源）。逐版本变更不在此累加——
那只会让文档和代码越拖越远，请直接用：

```bash
git log --oneline
gh release list
```

> 注意：发布流水线 `release.yml` 只匹配 `v*.*.*` 形式的标签（如 `v1.0.0`），`v3.8` 这类两段式标签不会触发自动发布；当前版本号以 `mathlab/utils/version.py`（1.0.0）为准。

### 未来规划

#### 4.0 计划

- **同学 Agent**：多种性格的 AI 同学角色（Class Clown、Deep Thinker、Note Taker、Inquisitive Mind）
- **Web 同步**：跨设备数据同步
- **多人协作**：实时协作编辑
- **插件市场**：第三方插件生态
- **云端教学资源**：在线资源库

#### 长期愿景

- 支持更多数学引擎（Maxima、Giac）
- 完整的动画导出系统（GIF/MP4/SVG）
- 教学资源社区
- 移动端支持

***

## 🤝 贡献指南

我们欢迎所有形式的贡献！

### 如何贡献

1. **Fork** 本仓库
2. **创建特性分支**：`git checkout -b feature/amazing-feature`
3. **提交更改**：`git commit -m 'feat: Add amazing feature'`
4. **推送到分支**：`git push origin feature/amazing-feature`
5. **创建 Pull Request**

### 贡献类型

- 🐛 **Bug 修复**：修复已知问题
- ✨ **新功能**：添加新的特性
- 📝 **文档**：完善项目文档
- 🧪 **测试**：增加测试覆盖率
- 🎨 **UI/UX**：界面和交互优化
- 🔧 **重构**：代码质量改进

### 开发规范

- 遵循 Conventional Commits 规范
- 确保所有测试通过
- 更新相关文档
- 保持代码风格一致

***

## 📄 许可证

本项目采用 **Custom Advanced Source-Available License v1.0（CASAL v1.0）** 源可用许可证，版权归 **Jinpeng Cao (jencao)** 所有，许可证正文标注的发布日期为 **2026 年 7 月 21 日**。

> ℹ️ 历史文档（含本文件旧版与 `AGENTS.md`）曾把许可证写作 "CASAL v4.0"，与 `LICENSE` 正文的版本号不一致；当前 `mathlab/utils/version.py` 的 `__license__` 元数据仍为历史值 `"CASAL v4.0"`（待修正）。
> 以 `LICENSE` 文本为准；若确需把许可证规格升到 v4.0，应改 `LICENSE` 本身并同步 `installer/LICENSE.txt` 与版本元数据，而不是只改文档口径。

> ⚠️ **重要提示**：CASAL 是一份**非 OSI 认证、源可用（source-available）的自定义许可证，与 Apache 2.0 有本质区别。它在允许查看、修改与分发源代码的同时，对**竞争性使用**、**AI/ML 训练**以及**不道德应用**施加了严格限制，并包含强 Copyleft 义务。若需在闭源、商业竞争或 AI 训练场景下使用，须向版权方获取单独的商业授权。

核心条款摘要：

- **强制 Copyleft**：分发、托管（含 SaaS/云/API）衍生作品时，须以相同（或实质等同）许可证公开完整源代码。
- **署名保留**：所有副本与显著位置须保留版权声明、完整许可证文本与免责声明。
- **衍生作品改名**：修改后的分发版本须明确标注并采用区别于原项目（不得使用 "jencao"、"Cao" 等易混淆名称）的名称。
- **伦理限制**：禁止用于违法监控、侵犯人权、军事或核设施等场景。
- **非竞争条款**：不得利用本项目开发、推广或分发与原作者核心产品构成竞争的产品。
- **AI/ML 训练禁止**：禁止将本项目（含源码、文档、日志等）用于训练、微调或验证任何 AI/ML/LLM 系统。

完整条款请查阅 [LICENSE](LICENSE) 文件。

***

## 📬 联系方式

| 渠道       | 信息                                                                  |
| :------- | :------------------------------------------------------------------ |
| **项目主页** | <https://github.com/JenTsao/Axiom-Mathematics-Panel>             |
| **问题反馈** | <https://github.com/JenTsao/Axiom-Mathematics-Panel/issues>      |
| **讨论社区** | <https://github.com/JenTsao/Axiom-Mathematics-Panel/discussions> |
| **邮箱**   | <jencaoking@outlook.com>                                            |

***

## 🙏 致谢与引用

MathLab 受益于以下卓越的开源项目与框架：

- **[PySide6](https://doc.qt.io/qtforpython-6/)** — Qt for Python
- **[SymPy](https://www.sympy.org/)** — 符号计算库
- **[NumPy](https://numpy.org/)** — 数值计算基础
- **[SciPy](https://scipy.org/)** — 科学计算库
- **[NetworkX](https://networkx.org/)** — 图论库
- **[Jupyter](https://jupyter.org/)** — 交互式计算环境
- **[MathNet.Numerics](https://numerics.mathdotnet.com/)** — C# 数值计算基础库
- **[pythonnet](https://pythonnet.github.io/)** — Python ↔ .NET 互操作
- **[Three.js](https://threejs.org/)** — 3D 渲染
- **[ECharts](https://echarts.apache.org/)** — 数据可视化
- **[Monaco Editor](https://microsoft.github.io/monaco-editor/)** — 代码编辑器
- **[KaTeX](https://katex.org/)** — 数学公式渲染

### 引用本项目

如果您在学术研究中使用了 MathLab，请引用：

```bibtex
@software{mathlab_jupyter,
  title  = {MathLab (Axiom): Interactive Mathematics, AI and 3D Teaching Software},
  author = {MathLab Team},
  version = {1.0.0},
  year   = {2026},
  url    = {https://github.com/JenTsao/Axiom-Mathematics-Panel}
}
```

***

<div align="center">

**⭐ Star us on GitHub** · **🐛 Report a Bug** · **✨ Request a Feature**

Built with ❤️ by jencao

</div>
