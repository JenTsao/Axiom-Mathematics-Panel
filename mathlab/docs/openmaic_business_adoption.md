# OpenMAIC → Axiom（MathLab）可用业务提取与落地文档

> 生成日期：2026-12-19
> 源项目：OpenMAIC（Open Multi-Agent Interactive Classroom，v1.7.0，MIT）
> 目标项目：Axiom Mathematics Panel / MathLab（v1.0.0，PySide6 桌面端，CASAL v1.0）
> 文档范围：从 OpenMAIC 中**提取可在 Axiom 上复用的业务能力、流程设计与数据/接口思路**，并给出与 Axiom 现有模块的映射、优先级、落地方案、风险与合规约束。
> 说明：本文所有“现状”均来自两个仓库当前源码与文档（文末附索引）；带“建议 / 拟”字样的是方案设计，并非已实现功能。

---

## 1. 摘要

### 1.1 两个项目的定位差异

| 维度 | OpenMAIC | Axiom（MathLab） |
| :--- | :--- | :--- |
| 形态 | Web 平台（Next.js 16 + React 19 + PostgreSQL） | 桌面应用（PySide6 / Qt for Python） |
| 核心场景 | 任意主题/文档 → 多智能体互动课堂（幻灯片、测验、交互动画、PBL） | 交互式数学工作台（几何 DAG、CAS、数值计算、Jupyter、算法可视化、多智能体 AI） |
| 多智能体 | 服务端 Pi 导演循环 + AI 教师 / AI 同学 / 圆桌 + 动作引擎 | `PlannerAgent`（教研组长）+ 子 Agent（通用/几何/出题/数据可视化）+ `MessageBus` + 文件式记忆 |
| 内容生成 | 两阶段流水线：大纲 → 场景（slide / quiz / interactive / pbl） | 单次解题/教学步骤规划；已有教学法约束（Bloom/ZPD/UDL/Socratic）与三维质量评估 |
| 学习闭环 | 课堂回放、测验 AI 判分、PBL 里程碑评估、学习进度 | `StudentModel` + `AdaptiveEngine`（掌握度 / ZPD / 学习风格），但题型与判分闭环较弱 |
| 计算与执行 | 浏览器沙箱 / 交互式 HTML widget | SymPy + NumPy/SciPy + 可选 C# 内核 + 双子进程/Jupyter 沙箱（更适合理工计算） |
| 持久化 | 服务端 PostgreSQL、课程库、文件夹、owner 隔离、课程级撤销 | 本地 `.mathlab`（canonical v2.0）+ 自动保存 + 画布撤销栈 |
| 配置 | `openmaic.yml` providers + slots + fallback + lock | `settings.json` 单组 `ai_api_key / ai_base_url / ai_model` + OpenAI 兼容 SDK |

### 1.2 提取结论

OpenMAIC 中**在 Axiom 上有明确业务价值且能落地**的能力可归为 8 条主线 + 4 条支撑能力：

| 编号 | 业务主线 | 对 Axiom 的价值 | 建议优先级 |
| :--- | :--- | :--- | :--- |
| B1 | 两阶段“大纲 → 场景”课程/课堂生成流水线 | 把“一次解题”升级为“生成完整数学课堂项目” | **P0** |
| B2 | 多智能体互动课堂（AI 教师 + AI 同学 + 圆桌辩论 + 共享白板） | 补齐 README 路线图中的“同学 Agent”，复用现有 AgentRegistry/MessageBus | **P0** |
| B3 | 测验与判分闭环（单选/多选/简答 + AI 判分 + 反馈回写） | 强化 `quiz_panel` + `StudentModel` 的教学闭环 | **P0** |
| B4 | 教学动作引擎（语音/白板/公式/代码/图表/聚光/激光/widget 操作） | 让 AI 讲解可“演示化”，落到几何画板、Notebook、插件面板 | **P1** |
| B5 | 深度交互场景（3D / 模拟实验 / 小游戏 / 思维导图 / 在线编程） | 与 3D Viewer、Animation Studio、ECharts、Jupyter 结合生成数学交互实例 | **P1** |
| B6 | PBL 项目制学习（里程碑、三角色、作品提交、AI 评估、沙箱验证） | 做“数学建模 / Python 编程项目”陪学；Axiom 沙箱是现成优势 | **P1** |
| B7 | 知识库 / 资料库 + 文档解析 + 联网调研（RAG、@ 引用、搜索、事实核查） | 教材、竞赛题、论文入库，生成有据可依的课堂与讲解 | **P1**（联网可降为 P2） |
| B8 | 教学技能（SKILL.md）体系 + 导出分发（PPTX/HTML/ZIP/MP4） | 升级现有 intent→code 技能库；课堂成果可分享、可离线 | **P0**（技能）/ **P1-P2**（导出） |
| S1 | 模型槽位与多提供商路由（provider-neutral） | 修复 README 已指出的“10 家模型未接线”，按任务选模型 | **P0/P1** |
| S2 | 异步生成任务 / 分阶段进度 / 失败重试 / JSON 修复 | 长耗时课堂生成不阻塞 Qt 主线程，可取消、可恢复 | **P1** |
| S3 | 本地课程库 / 版本与课程级撤销 / 自动保存 | 在 `.mathlab` 之上做本地课程库与撤销，不引入服务端 | **P1** |
| S4 | 安全与 Prompt 卫生约定（URL guard、owner scoping、schema-first、provider neutrality） | 直接对齐 Axiom `AGENTS.md` 的安全与架构约束 | **P0（约束）** |

**最先应做的 5 件事**

1. **修复 AI Function Calling 闭环**（`tool_call_id` 回填 + 工具结果写入上下文）。这是 B2/B3/B4/B5/B6 全部工具型业务的共同前置阻塞项（README「当前状态」已明确标注为“半程”）。
2. **引入课程/场景 DSL 与两阶段生成器**（大纲 → 场景），产出 `.mathlab` 兼容的“课堂项目”，场景类型映射到 Axiom 既有面板：Notebook / 几何画板 / 测验 / 插件交互 / PBL / 讲解动作。
3. **扩展测验引擎与判分闭环**：支持单选、多选、简答、数值/公式判分 + AI 判分 + 反馈回写 `StudentModel`。
4. **把 `SKILL.md` 教学技能体系引入 Axiom**：从 OpenMAIC `skills/agent-runtime/` 首批挑选数学与学习科学最相关的技能（见 §6.8），改造 `core/skill_manager.py`。
5. **模型槽位配置**：向后兼容现有 `settings.json`，增加 `providers + slots`（llm / outline / quiz / grading / embedding / tts / search），共享层保持供应商中立。

---

## 2. OpenMAIC 业务能力清单

> 列说明：
> - **Axiom 适配度**：`★★★` 直接落地（底座已就绪，价值高）；`★★` 裁剪/借鉴落地；`★` 仅设计参考或暂不采用。
> - **Axiom 现有底座**：指可直接挂载或复用的模块/面板。

### 2.1 课程生成与内容生产

| 业务能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| 两阶段课堂生成：用户主题/材料 → 结构化大纲 → 逐场景生成 | `packages/@openmaic/generation/src/outline-generator.ts`、`scene-generator.ts`、`scene-builder.ts`、`outline-types.ts`、`scene-types.ts` | ★★★ | `core/planner_agent.py::PlannerAgent`（问题拆解 → 分步执行 → 质量评估）、`core/ai_manager.py::AIManager.ask`、`config/prompts.yaml`、`data/project_schema.py` | 新增“课程/课堂生成”模式：`PlannerAgent` 的拆解对象从“解题步骤”扩展为 `LessonOutline`；场景生成落到 `.mathlab` 项目（Notebook cell、几何对象、测验、插件配置、讲解脚本） |
| 场景类型：`slide` / `quiz` / `interactive` / `pbl` | `packages/@openmaic/dsl/src/stage.ts:22`（`SceneType`）；`lib/types/generation.ts:154` | ★★★ | 画板、Notebook、`ui/quiz_panel.py`、5 个内置插件、`ui/algo_vis_panel.py`、`ui/function_explorer_panel.py`、Jupyter | 定义 Axiom 场景类型（建议）：`explain`(讲解/推导) / `canvas`(几何画板) / `notebook`(Cell 实验) / `quiz`(测验) / `interactive`(插件/HTML 交互) / `pbl`(项目) / `summary`(总结) |
| 大纲生成的控制项：学习需求、语言、交互模式、任务引擎模式、媒体生成请求、测验配置、widget 配置 | `outline-types.ts`（`UserRequirements` / `SceneOutline` / `QuizConfig` / `WidgetOutline`） | ★★ | `core/student_model.py::StudentModel`（认知层级/掌握度/学习风格）、`core/pedagogical_engine.py::PedagogicalPromptBuilder` | 把 Axiom 的 Bloom/ZPD/UDL 约束注入大纲生成 prompt；`quizConfig` 映射到现有 `generate_math_quiz` 题型并扩展；暂不需要图片/视频媒体生成请求 |
| 生成重试、JSON 修复、场景校验、交互脚本校验、后处理 | `packages/@openmaic/generation/src/generation-retry.ts`、`json-repair.ts`、`interactive-script-validator.ts`、`interactive-post-processor.ts` | ★★ | `core/ai_engine_worker.py`、`core/error_manager.py`、`core/async_workers.py` | 借鉴“结构化输出校验 → 修复 → 重试”循环；Axiom 侧优先用 schema 约束 + `expression_guard` 安全解析，避免直接 eval |
| 异步生成任务、进度事件、可恢复运行 | `app/api/generate-classroom/`、`app/api/generation-runs/`、`lib/generation-run-client/*`、`lib/generation-run-client/failure-message.ts` | ★★ | `core/async_workers.py`（QRunnable + QThreadPool）、`QTimer.singleShot(0, _deferred_init)` | 生成任务放后台线程，按场景回报进度；新增取消与“上次生成未完成”提示；不可直接搬服务端 SSE，用 Qt Signal 替代 |
| 课程材料输入：文档/PDF/PPTX 解析（MinerU / MiniCPM-OCR 可选） | `app/api/parse-pdf/`、`lib/pdf/`、`lib/media-parse/`、`lib/import/`、`packages/@openmaic/importer/`、`docs` 中配置说明 | ★★ | 无 PDF/PPTX 解析；有 `core/prompts.yaml`、`memory_manager.py` | 先做纯文本/Markdown/PDF 文本抽取（可选用 Python 库）；公式密集材料可后续评估 OCR；与 B7 知识库共用入库管线 |

### 2.2 多智能体互动课堂

| 业务能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| Pi 导演循环：把每轮课堂对话分配给不同智能体（`call_agent`） | `lib/chat/pi/`（`director-loop.ts`、`director-compaction.ts`、`tool-schemas.ts`、`send.ts` 等） | ★★★ | `core/agent_registry.py`（5 个内置专家 + 可注册自定义 Agent）、`core/agent_message.py`（MessageBus/MessageRouter）、`core/planner_agent.py` | 新增课堂调度器（建议 `classroom_orchestrator`），用现有 `MessageRouter` 编排“教师 / 同学角色 / 助教”轮次；用 `MessageHistory` 维护会话记录 |
| 智能体注册表（内置角色、schema、选择策略、客户端配置） | `lib/orchestration/registry/`（`built-in.ts`、`schema.ts`、`agent-selection.ts`、`store.ts`） | ★★★ | `core/agent_registry.py`（`AgentInfo`、`register_agent`、`load_agent_from_file`、`route_and_execute`） | 把课堂角色（AI 教师、学伴/同学、苏格拉底导师、出题官、板书员）作为可配置 Agent 档；沿用现有 `--` 配置加载机制并补充角色字段 |
| 圆桌辩论 / 多角色讨论 / 学生可加入或被点名 | `lib/types/roundtable.ts`、`components/roundtable/`、`lib/live/`、README 多智能体互动章节 | ★★★ | 路线图“同学 Agent：Class Clown / Deep Thinker / Note Taker / Inquisitive Mind”尚未实现；现有消息总线已具备广播/订阅 | 按 README 路线图实现同学 Agent 人格化（拟 4 种性格）；在 AI 面板旁增加“课堂模式”切换（一对一辅导 / 课堂讨论 / 辩论 / 自习） |
| 共享白板：智能体实时绘图、写公式、画图表、写代码并高亮 | `lib/whiteboard/*`、`lib/action/engine.ts`、`lib/choreography/*`、`components/whiteboard/` | ★★★ | 几何画板 `core/geometry_engine.py`、`ui/canvas.py`、`core/ai_tools.py`（绘图/高亮工具）、`ui/algorithm_vis_panel`、ECharts 插件 | 白板动作映射到几何画板与 Notebook：`wb_draw_latex` → LaTeX 覆盖层/Notebook 公式 cell；`wb_draw_chart` → ECharts/函数绘图；`wb_draw_code` → Monaco 编辑器；Axiom 在数学精确绘图上强于 OpenMAIC，应保留几何引擎作为底座 |
| 课堂即时问答讲解技能 | `skills/classroom/classroom-explanation/SKILL.md` | ★★★ | `core/ai_tools.py`、`ui/ai_tools_panel.py` | 作为一个轻量教学技能包接入，与现有讲解/苏格拉底提示词合并 |
| 学生端交互证据采集（评论、白板观察、组件状态证据） | `lib/orchestration/summarizers/*`、`lib/chat/pi/interactive-state-evidence.ts`、`whiteboard-observation.ts` | ★★ | `core/student_model.py::record_interaction`（含知识点掌握度、参与度、学习风格） | 把“看板书/答题/操作 widget/追问”等事件统一走 `record_interaction`，形成“课堂事件 → 学习画像”闭环 |

### 2.3 测验、评估与 PBL

| 业务能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| 测验题型：单选 / 多选 / 简答；判分与解析 | `lib/quiz/grading.ts`（`gradeChoiceQuestions`、多选数组比较等）、`lib/quiz/runtime.ts`、`lib/types/stage.ts`（`QuizContent`） | ★★★ | `ui/quiz_panel.py::QuizCardWidget`（单选、填空，大小写不敏感字符串比较）；`core/ai_tools.py::generate_math_quiz`（`multiple_choice` / `fill_in_blank`，最多 4 选项）；校验 `_VALID_QUIZ_TYPES` | 升级为独立测验引擎：支持多选、简答、数值容差、公式等价（可用 SymPy 化简比较，走 `expression_guard.safe_sympify`）；判分结果结构化回写 `StudentModel` |
| AI 判分（含主观题/追问反馈） | `app/api/quiz-grade/`、README 测验组件说明 | ★★★ | `AIManager.ask`、`AIEngineWorker`、`predagogical_engine` 质量反馈 | 简答题判分走单独槽位模型（`grading`），输出 JSON（对/错/部分分/错因/下一步）；避免把判分结果当权威 runtime 指令注入 |
| 测验 AI 实时反馈与错题可视化解释 | 同上 + README「Quiz」 | ★★★ | `ui/quiz_panel.py::trigger_visual_explanation`（错题时用 `DRAW_TOOL_SCHEMA` 调 AI 在画板画图讲解） | 这是 Axiom 相对 OpenMAIC 的特色优势（数学可视化解释），保留并接入统一动作/工具循环 |
| PBL v3：四环节（讨论与决策、审阅计划、编写并测试代码、复盘与测验）、三 AI 伙伴分工 | `lib/pbl/v2/agents/`（instructor / planner / evaluator / simulator）、`lib/pbl/v2/operations/`、`skills/pbl/*`（10 个步骤技能）、`docs/vocational-task-engine` | ★★★ | `core/planner_agent.py`、`core/agent_message.py`、`core/sandbox.py`、`core/python_repl.py`、`core/jupyter_manager.py`、`core/algo_animator.py` | 做“数学建模 / Python 编程项目”模式：里程碑 → 微任务 → 学生提交文本/代码/文件 → AI 评估 → 沙箱执行验证；Axiom 现有子进程沙箱（父子双扫描 + 超时/内存/CPU）可直接承担“运行验证”环节 |
| 学习参与度与能力评估：学习者回合数、错误签名去重、重复错误计数、概念解锁、关闭性提问质量 | `lib/pbl/v2/types.ts`（`PBLEngagementSummary`、`PBLClosingQuality`、`PBLSubmission`）、`lib/pbl/v2/operations/kernel/*` | ★★ | `core/student_model.py`（互动历史最多 200 条、掌握度 EMA、薄弱点列表） | 借鉴事件账本（append-only）+ 汇总缓存思路；扩展 `StudentModel` 记录“错误签名 / 重复错误 / 概念解锁”，用于自适应难度调整 |
| 项目作品提交：文本 / 文件 / 链接；图片可送视觉评估 | `lib/pbl/v2/types.ts`（`PBLSubmissionKind`） | ★★ | 本地文件管理（`data/file_manager.py`）、`ProjectManager` | 桌面端以本地文件为主：代码文件、截图、`.mathlab` 片段；可后续支持图片理解模型 |

### 2.4 交互式场景、动作引擎与回放

| 业务能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| 21 种课堂动作类型 | `packages/@openmaic/dsl/src/action.ts`（`spotlight` / `laser` / `speech` / `wb_open` / `wb_draw_text` / `wb_draw_shape` / `wb_draw_chart` / `wb_draw_latex` / `wb_draw_table` / `wb_draw_line` / `wb_clear` / `wb_delete` / `wb_close` / `wb_draw_code` / `wb_edit_code` / `play_video` / `discussion` / `widget_highlight` / `widget_setState` / `widget_annotation` / `widget_reveal`） | ★★★ | `core/ai_tools.py`（`execute_geometry_draw` / `highlight_geometry_elements`，另有 `speak_at_location` 校验器残留未注册为工具）；`ui/_mixin_ai.py::execute_ai_action`（仅 `add_*` / `update_point` / `remove_object` / `clear` / `solve`）；`ui/canvas.py`、`ui/notebook_panel.py`、Monaco 编辑器 | 新增独立的“教学动作分发层”（建议 `core/teaching_actions.py`），不要继续膨胀 `execute_ai_action`（AGENTS T-21 已提示该函数圈复杂度 41 为全仓最差）；动作统一走校验器 + 白名单执行 |
| 动作编排与时间轴（同步/异步动作、持续时间、自动清理） | `lib/action/engine.ts`、`lib/choreography/`（`timeline.ts`、`descriptors/spotlight.ts`、`laser.ts`、`timing.ts`） | ★★ | 无动作时间轴；有 `core/algo_animator.py`、`core/animation.py`、Animation Studio 插件 | 借鉴“fire-and-forget（聚光/激光） vs 同步（语音/板书）”二分；Axiom 侧用 `QTimer`/信号做展示节奏，避免阻塞主线程 |
| 回放状态机（idle → playing → live、恢复、光标、派生状态） | `lib/playback/*`（`engine.ts`、`auto-resume.ts`、`cursor.ts`、`derived-state.ts`） | ★★ | 无回放引擎；`_mixin_ai.py` 有逐步讲解（`_trigger_next_step_lecture`） | P1 可做“讲解回放/逐步演示”：把一次课堂生成的动作序列存进 `.mathlab`，支持播放/暂停/跳步；与 Animation Studio 共用速度控制 |
| 深度交互场景：3D 可视化 / 模拟实验 / 知识小游戏 / 思维导图 / 在线编程 | `packages/@openmaic/generation/src/interactive-*.ts`、`lib/types/widgets.ts`（`WidgetType`、`gameType`、`visualizationType` 等）、`skills/agent-runtime/deep-interactive` | ★★ | 内置插件：3D Viewer（Three.js）、ECharts Viewer、Animation Studio、Calculus Tools、Matrix Tools；`ui/function_explorer_panel.py`、`ui/algo_vis_panel.py`、`ui/signal_lab_panel.py`、`ui/complex_panel.py`、`ui/fractal_gpu_panel.py`；Jupyter | 数学场景不必生成任意 HTML：优先让 AI 生成**受控插件配置**（如 3D 曲面参数、函数动画、ECharts option、算法可视化参数），复用现有面板；确需 HTML widget 时走 WebEngine 沙箱，并注意离线 CDN 限制（README 已知限制：KaTeX/marked/ECharts/three.js 走 CDN） |
| AI 教师主动操作界面（高亮、设状态、标注、揭示） | `lib/action/engine.ts`、`skills/agent-runtime/deep-interactive`、`lib/interactive/*` | ★★ | 部分具备：`highlight_geometry_elements` 工具、`_mixin_ai.py` 高亮逻辑 | 为 3D/ECharts/函数探索器/Notebook 增加“高亮/设置参数/显示答案”动作协议，纳入教学动作层 |

### 2.5 知识库、文档与联网调研

| 业务能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| 知识库：上传资料长期保存、文件夹、`@` 引用 | `app/api/materials/`、`app/api/folders/`、`lib/rag/ingest/`、`lib/types/material-chapters.ts`、README v1.3.0 动态 | ★★★ | 无课程资料库；有 `core/agent_memory.py`（项目级/用户级文件记忆）、`mathlab/data/`、`data/file_manager.py` | 本地资料库（建议 `mathlab/data/materials/` + 索引文件或 SQLite），面板支持导入、文件夹、`@引用` 到 AI 面板；遵守 AGENTS §4.6 配置写入约定（索引可用独立文件，不直写 settings.json） |
| 文档切块与检索（chunking + 词法索引，后续可换向量索引） | `lib/rag/chunking/`、`lib/rag/providers/in-memory-lexical-index.ts`、`lib/rag/index.ts` | ★★★ | `sklearn` 已是依赖；`core/skill_manager.py` 已用 `TfidfVectorizer` + cosine similarity | 先用 TF-IDF/BM25 本地检索（离线可用、无新增重依赖），接口预留向量检索 provider；按章节/知识点切块并保留来源定位 |
| 资料与大纲章节关联（material-chapters） | `lib/types/material-chapters.ts`、`lib/prompts/templates/material-chapters/` | ★★ | `config/prompts.yaml`、`core/context_assembler.py`（按需注入片段） | 生成课堂时按章节抽取证据片段注入 prompt，并记录引用来源；避免整本教材塞上下文 |
| 联网搜索（多 provider：Kimi、DeepSeek、Firecrawl、Tavily、Exa、Baidu、Bocha、Brave、MiniMax、SearXNG、Jina 等） | `lib/web-search/*`、`lib/types/web-search.ts`、`app/api/chat/` 内搜索调用 | ★★ | 无；`core/ai_manager.py` 仅 OpenAI 兼容客户端 | 作为可选“搜索槽位”接入；需新增统一检索接口与结果格式；Axiom 无网络模块，建议先在 `preferences_dialog` 配置搜索服务 |
| 网页抓取 `webFetch` / URL 安全守卫 | `lib/web-fetch/`、OpenMAIC `AGENTS.md`（“Server-side requests to user-supplied URLs go through the existing URL guard”） | ★★ | 无；Axiom `AGENTS.md` §8 对安全要求严格 | 若做抓取必须走 URL guard（拒绝内网/元数据地址/重定向等），并在测试中覆盖；默认关闭，需用户显式开启 |
| 深度调研 / 事实核查技能 | `skills/agent-runtime/deep-research/`、`fact-check/`、`lib/prompts/templates/web-search-query-rewrite/` | ★★ | 无 | 适配为“数学资料调研/竞赛题溯源/公式事实核查”技能；与知识库引用结合，回答必须带来源 |

### 2.6 技能体系、导出与分发

| 业务能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| 运行时教学技能库（25 个 `SKILL.md`） | `skills/agent-runtime/`：`curriculum-planner`、`deep-interactive`、`deep-research`、`fact-check`、`feynman-learning`、`k12-core-literacy-planning`、`learning-to-learn`、`lecture-style`、`long-form-sitting`、`page-clone`、`pptx-import`、`predict-observe-explain`、`pro-editing`、`slide-craft`、`slide-dsl`、`social-emotional-learning`、`spiral-curriculum`、`stage-design`、`stage-dsl`、`style-clone`、`teacher-style-clone`、`understanding-by-design`、`vocational`、`workshop-style`、`zone-of-proximal-development`、`build-personal-skill` | ★★★ | `core/skill_manager.py::SkillLibrary`（`mathlab/data/skills.json`，仅 `intent → code` 缓存，TF-IDF 检索）；`config/prompts.yaml`（`base_assistant` / `code_explainer` / `visual_quiz_tutor` / `socratic_tutor` / `snippets` / `pedagogical`） | 升级为“技能包”（建议 `mathlab/config/skills/<id>/SKILL.md`）：元数据（name/description/适用场景）+ 指令 + 可选工具白名单 + 可选约束文件；按需加载（匹配场景才注入 prompt，避免污染全局提示词）；保留现有 `intent→code` 技能作为“解题代码片段库”子类型 |
| PBL 步骤技能（10 个） | `skills/pbl/`（`pbl-project-opening`、`pbl-teach`、`pbl-decide`、`pbl-plan`、`pbl-code`、`pbl-check`、`pbl-repair`、`pbl-recap`、`pbl-tutor`、`pbl-explanation`） | ★★★ | 无 PBL | 与 B6 一起引入，按四环节裁剪（讨论与决策 / 审阅计划 / 编写并测试代码 / 复盘与测验），并保留修复（repair）技能 |
| 外部 Agent 工作台技能（OpenClaw / ClawHub 引导式 SOP） | `skills/openmaic/SKILL.md` + `references/` | ★ | 无 | 不接入聊天平台；仅借鉴其“先确认再执行 / 轮询任务 / 分步引导”的 SOP 写法，用于 Axiom 自身的技能模板规范 |
| 导出 PowerPoint（可编辑幻灯片、图片、图表、LaTeX 公式；互动场景占位页） | `lib/export/sdk-pptx.ts`、`latex-to-omml.ts`、`pptx-scene-placeholders.ts`、`packages/@openmaic/exporter`、`packages/pptxgenjs`（MIT） | ★★ | 无（有 matplotlib 绘图、Notebook、画板截图能力） | P1/P2：先做课程包 `.zip`（`.mathlab` + 导出 HTML/图 + 媒体）与离线 HTML；PPTX 导出需公式（LaTeX→MathML/OMML），注意 `packages/mathml2omml` 为 **LGPL-3.0-or-later**，不要直接混入 CASAL 主体，需独立进程/可选组件/许可评估 |
| 离线 HTML（单文件播放整堂课堂，内联外部资源） | `lib/export/use-export-html.ts`、`lib/export/inline-assets*.ts`、`lib/standalone-player/` | ★★ | WebEngine 页面已有主题桥 `utils/theme_bridge.py`；已知离线 CDN 问题 | 可做“课堂报告/讲义 HTML”导出：内联 KaTeX/图表/画板快照；评估是否需完整动作回放（P2） |
| 课堂 ZIP（课程结构 + 媒体，可迁移/备份） | `lib/export/classroom-zip-utils.ts`、`app/api/persistence` 相关导入导出 | ★★ | `.mathlab` JSON + 自动保存 | 扩展 `.mathlab` 为“课堂项目包”（或旁挂 zip），含源码/数据/讲义导出/知识库引用清单；注意现有 `.mathlab` canonical 只能通过 `project_schema.build_project()/normalize_project()` 扩展（AGENTS §4.7） |
| MP4 视频导出（独立渲染服务 Chromium + FFmpeg） | `render-service/`、`app/api/export-video/`、`lib/video-export/`、README 可选渲染服务 | ★ | Animation Studio（可做参数动画/变换动画）、`core/animation.py` | 暂不搬 Chromium 渲染服务；P2 可评估基于现有动画/截图 + 外部 ffmpeg 的轻量导出（作为可选依赖） |
| PPTX 导入（把现有幻灯片作为课堂素材） | `skills/agent-runtime/pptx-import/`、`packages/@openmaic/importer/` | ★ | 无 | 数学场景优先级低；可在知识库资料导入后作为 P2 补充 |

### 2.7 支撑能力

| 支撑能力 | OpenMAIC 实现位置 | Axiom 适配度 | Axiom 现有底座 | 落地建议 |
| :--- | :--- | :---: | :--- | :--- |
| 模型 providers + slots（按用途选模型、预设、回退、锁定、用户密钥） | `openmaic.example.yml`、`lib/ai/`、`lib/model-settings/`、`docs/configuration.zh-cn.mdx`（`providers` / `slots` / `lock` / `allowUserKeys` / `${VAR}`） | ★★★ | `settings.json`（`ai_api_key` / `ai_base_url` / `ai_model`）、`core/ai_manager.py::AIManager.reload_config`、`preferences_dialog`（4 家硬编码模板）；README 指出“10 家清单未接线” | 新增 `core/model_slots.py`（或扩展 `AIManager`）：`providers`（id/type/base_url/api_key_ref/models）+ `slots`（`llm` / `outline` / `quiz` / `grading` / `embedding` / `tts` / `search`）；向后兼容旧三字段，旧配置自动映射到默认 `llm`；密钥只存 `settings.json` 且保持为空才可提交（AGENTS §8.3）；共享层不得硬编码具体厂商（AGENTS/project 规范与 OpenMAIC 评审规范一致） |
| 供应商能力探测与模型列表 | `app/api/provider/probe-models/`、`app/api/verify-model/`、`app/api/verify-image-provider/` 等 | ★★ | `ai_manager.py` 无探测；`preferences_dialog` 模板 | 做“测试连接/拉取模型列表”按钮；兼容 OpenAI 协议即可覆盖多数网关 |
| 持久化存储抽象、课程库、文件夹、owner 隔离 | `packages/@openmaic/storage/`、`app/api/persistence/`、`lib/document-store/`、`lib/server/`、docs/hosting | ★★ | `data/project_schema.py`、`data/project.py`、`data/file_manager.py`、`ui/session_state.py`、`core/error_manager.py::AutoSaver` | 保留本地优先：做本地课程库目录（最近课程、标签/文件夹、回收站/备份），不引入 PostgreSQL/多用户服务端；`owner scoping` 在单机桌面场景对应“项目/用户目录隔离”（参考 `agent_memory.py` 的 project/user 双作用域） |
| 课程级撤销（覆盖手动编辑与 agent 修改） | README v1.4.2 动态；`lib/edit/`、`lib/store/` 相关 | ★★ | `core/undo_stack.py`（画布/命令撤销）、`ui/session_state.py` | 扩展撤销栈记录“课堂生成/技能应用/批量场景修改”为事务；注意与现有 `enable_undo` 配置一致 |
| 沙箱执行环境（PBL 运行验证、代码沙箱） | `lib/sandbox/*`、`app/api/sandbox/*`、docs 相关 | ★★ | Axiom 有更强底座：`core/sandbox.py`、`sandbox_script.py`、`sandbox_security.py`（**不得放宽白名单**）、`core/jupyter_manager.py`、`core/python_repl.py` | 直接以 Axiom 沙箱承担 PBL/交互实验执行；借鉴 OpenMAIC 的“发布前必须在离线沙箱验证通过”的门禁理念 |
| 国际化（11 语言） | `lib/i18n/`、README | ★ | `mathlab/locale/zh.json` / `en.json`（双语对称 472 键，CI 守卫） | 保持中英同步；新增面板/命令/配置项必须同步 `locale/*.json`（AGENTS §6、§9.8） |
| Prompt 模板分层与按需加载 | `lib/prompts/`（`templates/`、`snippets/`、`loader.ts`、README） | ★★★ | `config/prompts.yaml`、`core/prompt_manager.py`、`core/context_assembler.py` | 引入“技能/场景提示词目录 + 片段”结构；保持 Axiom “权威运行态与学习者输入分隔、特性规则不进全局 prompt”的卫生约定（与 OpenMAIC AGENTS 一致） |

---

## 3. Axiom 现状底座盘点（可挂载点）

| 层 | 现有模块/面板 | 对本方案的用途 |
| :--- | :--- | :--- |
| AI 调度 | `core/ai_manager.py`（`AIManager.ask`、`ReasoningCache`、`AIProvider`、`ResourceConfig`）、`core/ai_engine_worker.py`（`AIEngineWorker` 流式 + tool_calls 聚合）、`core/ai_facade.py` | 作为 B1-B7 的统一模型调用与流式基础；**工具结果回填**需补齐 |
| 多智能体 | `core/planner_agent.py::PlannerAgent`（拆解、分步、并行、质量评估）、`core/agent_registry.py`（内置 5 角色）、`core/agent_message.py`（`MessageBus` / `MessageRouter` / `MessageHistory`）、`core/agent_bridge.py` | B1 生成流水线复用 Planner；B2 课堂角色与消息总线复用；B6 三角色 PBL 复用 |
| 教学法与画像 | `core/pedagogical_engine.py`（`PedagogicalPromptBuilder`、`TeachingQualityEvaluator` 三维度）、`core/student_model.py`（`StudentModel` / `AdaptiveEngine` / `StudentModelManager`，`~/.mathlab/student_profiles/`） | B1/B3/B6 的学习者约束与反馈闭环；对齐 OpenMAIC `learning-to-learn` / `zone-of-proximal-development` / `understanding-by-design` 技能 |
| 工具系统 | `core/ai_tools.py`（6 个已注册工具：`execute_geometry_draw`、`highlight_geometry_elements`、`generate_math_quiz`、`transfer_to_agent`、`submit_teaching_plan`、`save_memory`；含 `validate_tool_call` 校验；有 `speak_at_location` 校验器但未注册） | B3/B4 的工具扩展基础；新工具先加校验器再注册，沿用“工具参数白名单”风格 |
| 计算引擎 | `core/geometry_engine.py`（DAG 几何）、`core/cas_provider.py`（SymPy）、`core/num_engine.py`、`core/cs_*.py`（C# 可选加速，缺失降级）、`core/expression_guard.py`（**唯一**安全表达式解析入口） | 数学交互场景的硬核底座；场景生成优先产出几何对象/函数/矩阵/算法可视化结果，而非泛泛文本 |
| 界面 | `ui/main_window.py` + 7 个 Mixin；`ui/ai_tools_panel.py`、`ui/quiz_panel.py`、`ui/notebook_panel.py`、`ui/canvas.py`、`ui/algo_vis_panel.py`、`ui/function_explorer_panel.py`、`ui/math_console.py`、`ui/jupyter_panel.py`、`ui/algo_vis_panel.py`；`ui/shell/*`、`ui/components/*`、`ui/qss/*.qss`（token 模板，零硬编码色值） | 新面板须遵守 AGENTS §5：`QDockWidget.setObjectName`、`t()` i18n、token/QSS 规范、`@pytest.mark.qt` 测试 |
| 插件 | `mathlab/plugins/`：`plugin_3d_viewer`、`echarts_viewer`、`matrix_tools`、`calculus_tools`、`animation_studio` | B5 交互场景的受控渲染目标；插件 API 仅 `core.extension_api.MathLabAPI`（AGENTS §4.5） |
| 执行与安全 | `core/sandbox.py` / `sandbox_script.py` / `sandbox_security.py`（父子双扫描，白名单不得放宽）、`core/jupyter_manager.py`、`core/python_repl.py`、`core/expression_guard.py`、`core/memory_manager.py`、`core/agent_memory.py`（文件式记忆） | B6/B7 的执行安全与记忆持久化；新工具/检索/文件写入均需过安全检查 |
| 数据 | `data/project_schema.py`（`.mathlab` canonical v2.0 唯一真源）、`data/project.py`、`data/file_manager.py`、`core/error_manager.py::AutoSaver`、`utils/config_manager.py`（`update_config` 为 settings.json 唯一持久化写入口） | 课堂/课程项目存储；新增字段必须先改 `build_project()`/`normalize_project()` |
| 配置与技能 | `settings.json`（`ai_api_key` 提交前必须为空）、`utils/config_manager.py`、`config/prompts.yaml`、`core/prompt_manager.py`、`core/skill_manager.py`、`utils/theme_tokens.py` | B8 技能包、S1 模型槽位、提示词分层；配置默认值在 `_DEFAULT_CONFIG` |

---

## 4. 重点业务落地方案

> 以下模块名/文件名均为**建议命名**，实现时按 Axiom 现有层次与 AGENTS 约定落位。

### 4.1 B1：两阶段“数学课堂”生成流水线（P0）

**目标**：用户输入主题（或附上资料），Axiom 生成一份可直接在窗口内学习的“数学课堂项目”（`.mathlab` 内新增 `lesson` 字段或独立 `.lesson` 段），包含讲解脚本、几何画板场景、Notebook 实验、测验、可选交互插件与 PBL 项目。

**OpenMAIC 参考**：
- 大纲阶段：`outline-generator.ts` + `outline-types.ts` → `SceneOutline[]`（`type` / `title` / `description` / `keyPoints` / `teachingObjective` / `estimatedDuration` / `quizConfig` / `widgetType` / `widgetOutline`）。
- 场景阶段：`scene-generator.ts` + `scene-builder.ts` + `scene-types.ts` → 四类内容（`slide` / `quiz` / `interactive` / `pbl`）。
- 约束与模式：`UserRequirements`（`requirement`、`webSearch`、`interactiveMode`、`taskEngineMode`）；`skills/agent-runtime/curriculum-planner` 负责多课堂系列。

**Axiom 落地路径**：
1. 在 `data/project_schema.py` 的 `build_project()` / `normalize_project()` 中增加可选 `lesson` 段（保持旧 `.mathlab` 可打开、幂等归一化）。
2. 新增 `core/lesson_generator.py`（建议）：
   - `generate_outline(topic, materials, student_model)` → 输出 `LessonOutline`（JSON schema 校验 + 一次修复重试）。
   - `generate_scenes(outline, ...)` → 逐场景生成；每场景产出 Axiom 可执行的“场景载荷”：
     - `explain`：讲解文本/步骤 + 公式（LaTeX）+ 可选教学动作序列；
     - `canvas`：几何绘图指令（复用 `execute_geometry_draw` 的命令集，可扩展点/线/圆/多边形/函数）；
     - `notebook`：Cell 列表（Markdown/代码/公式），适合导数、积分、数据拟合等实验；
     - `quiz`：`QuizContent`（交给 B3 引擎）；
     - `interactive`：受控插件配置（3D 参数曲面/函数动画/ECharts 图表/算法动画）；
     - `pbl`：项目里程碑（交给 B6）。
3. `PlannerAgent` 增加“课程模式”入口（不要重写现有解题流程）：大纲生成复用其拆解/质量评估思路；场景生成用 `AIManager.ask` 的后台 Worker。
4. 使用 `PedagogicalPromptBuilder` 注入 Bloom/ZPD/UDL/Socratic 约束；用 `TeachingQualityEvaluator` 做“场景质量门”（不通过则带反馈重试一次）。
5. 生成过程通过 `QThreadPool` / 现有 Worker 异步执行，在 AI 面板显示阶段进度（大纲 → 场景 i/n → 校验 → 完成），可取消。
6. 完成后写入当前项目并提示“已生成 N 个场景”；后续可打开课堂播放/学习模式（B4 回放）。

**验收**：
- 给定主题能稳定产出合法 `lesson` JSON（mock LLM 单测 + 真实 LLM 集成手测）；
- 旧 `.mathlab` 文件仍可打开（`normalize_project` 幂等测试）；
- 生成失败可重试/取消，不阻塞 UI；新增测试遵守 `@pytest.mark.qt` / `tests/unit` 规范。

### 4.2 B2：多智能体互动课堂（P0）

**目标**：在 Axiom 内提供“课堂模式”：AI 教师按场景授课，AI 同学角色参与提问/讨论/圆桌，用户可随时插话；所有角色共享当前画板/Notebook/测验状态。

**OpenMAIC 参考**：
- Pi 导演循环：`lib/chat/pi/director-loop.ts`、`prompts.ts`、`send.ts`、`tool-schemas.ts`；
- 角色注册表：`lib/orchestration/registry/built-in.ts`、`agent-selection.ts`；
- 圆桌/讨论：`lib/types/roundtable.ts`、组件 `components/roundtable/`；
- 动作：`DiscussionAction`（`type: 'discussion'`）与白板动作（见 B4）。

**Axiom 落地路径**：
1. 扩展 `core/agent_registry.py` 的 `AgentInfo`/内置档：新增课堂角色（AI 数学教师、苏格拉底导师、4 个同学人格：Class Clown / Deep Thinker / Note Taker / Inquisitive Mind——按 README 4.0 规划；出题/助教可复用现有 `quiz`/`general`）。
   - 角色只需“系统提示词 + 可选工具白名单 + 发言风格”，与现有注册机制兼容。
2. 新增 `core/classroom_orchestrator.py`（建议）：
   - 输入：当前场景/课堂状态摘要（由 `ContextAssembler` 风格按需拼接）、学习者输入、角色列表；
   - 每回合决定：由谁发言（教师讲解 / 同学提问 / 圆桌轮流 / 点名用户 / 工具动作），产出结构化事件（文本 + 动作 JSON）；
   - 用 `MessageBus` 记录 `TASK_REQUEST` / `TASK_RESULT` / `NOTIFICATION`，用 `MessageHistory` 留存对话；控制轮次上限与 token 预算，防止“无限互聊”。
3. 利用 `context_assembler.py` 做“按需注入”（当前画板 JSON、当前场景、学生画像、近期互动），不要把全量历史塞进 prompt；学习者输入用明确分隔符包裹（prompt hygiene）。
4. UI：在 `ui/ai_tools_panel.py` 增加模式切换/角色选择（`retranslate_ui` 同步文案、locale 双语 key）；可参考现代 App Shell 的 Sidebar/BottomPanel 栏目。

**风险控制**：角色间讨论必须限制轮数与输出长度；工具动作仍走 §4.4 的校验与白名单；不要让同学角色诱导执行未授权动作。

### 4.3 B3：测验与判分闭环（P0）

**目标**：支持单选/多选/简答/填空（数值、公式等价），AI 判分并给出错因与下一步学习建议；结果写入 `StudentModel`，驱动自适应难度。

**OpenMAIC 参考**：`lib/quiz/grading.ts`、`lib/quiz/runtime.ts`、`app/api/quiz-grade/`、`lib/types/stage.ts`（`QuizContent` / `QuizQuestion`）、README「Quiz」。

**Axiom 落地路径**：
1. 新建 `core/quiz_engine.py`（建议），统一题目 schema（对齐并扩展现有 `generate_math_quiz` 的 `question_type`、`options`、`correct_answer`、`knowledge_point`、`explanation`）：
   - `single` / `multiple`（选项集合比较，参考 `arraysEqual` 思路）；
   - `fill_blank`：字符串规范化比较 + 数值容差比较；
   - `short_answer` / 公式题：先尝试确定性判分（数值/`sympy` 等价，必须走 `expression_guard.safe_sympify`），再走 AI 判分（`grading` 模型槽位）输出结构化 JSON（`correct` / `partial` / `wrong` / `reason` / `hint`）。
2. 改造 `ui/quiz_panel.py`：保留现有 `QuizCardWidget` 风格与错题可视化解释（`trigger_visual_explanation`）；增加多选/短答组件与“判分结果卡片”；异步判分不得阻塞 UI。
3. 回写闭环：判分完成后调用 `student_model_manager.get_model(...).record_interaction(...)`（参考 `AIManager` 现有调用方式），记录知识点掌握度、成功/失败、认知需求；必要时由 `AdaptiveEngine` 调整下一题难度。
4. 工具链：扩展 `ai_tools.py` 的 `QUIZ_GENERATOR_SCHEMA`（在保持 `validate_tool_call` 边界检查的前提下增加多选/短答）；`generate_math_quiz` 输出仍经 `validate_tool_call` 校验。

**验收**：
- 每种题型有单元测试（`tests/unit/`），判分边界（大小写、空格、等价公式、数值误差、多选顺序）覆盖；
- 判分结果确实改变 `StudentModel` 状态（测试用临时存储目录，不写用户 `~/.mathlab`）；
- UI 改动补 `@pytest.mark.qt` 用例。

### 4.4 B4：教学动作引擎（P1）

**目标**：把 AI 讲解从“纯文本”升级为“可演示的课堂动作”：高亮图形/控件、在画板绘图、写公式/代码、画图表、切换插件状态、聚光/激光提示（桌面端可简化为高亮与脉冲动画）、语音朗读（可选）。

**OpenMAIC 参考**：`packages/@openmaic/dsl/src/action.ts`（21 种 `ActionType`）、`lib/action/engine.ts`、`lib/choreography/*`、`lib/api/stage-api*.ts`、`lib/types/action.ts`。

**Axiom 落地路径**：
1. 新增 `core/teaching_actions.py`（建议）：定义动作类型 schema、参数校验、白名单执行；按“即时动作（高亮/激光/聚光类，不等待）”与“同步动作（绘图/写公式/切换场景/朗读，等待完成）”分类；所有动作带 `action_id`、`scene_id`，可序列化存入 `lesson` 供回放。
2. 动作→Axiom 能力映射：

| OpenMAIC 动作 | Axiom 对应实现 |
| :--- | :--- |
| `spotlight` / `laser` | 画布/面板高亮动画（`canvas.py` 覆盖层或 `ui/animations.py`/`animated_widgets.py`） |
| `speech` | AI 面板文本流式输出；可选接入 TTS（S1 `tts` 槽位） |
| `wb_draw_latex` | Notebook 公式 cell / LaTeX 浮层（`mathlab/utils/latex.py`、`markdown_cell.py`） |
| `wb_draw_shape` / `wb_draw_line` | `execute_geometry_draw` 命令集 + `GeometryEngine`（优先复用，保证数学精确性） |
| `wb_draw_chart` | ECharts 插件 / matplotlib 函数绘图 / `ui/function_explorer_panel.py` |
| `wb_draw_text` / `wb_draw_table` | Notebook markdown/text cell 或右侧讲解面板 |
| `wb_draw_code` / `wb_edit_code` | `ui/code_editor.py` / AI 工具面板内 Monaco 编辑器（`ui/ai_tools_panel.py` 内含 `code_editor` 引用，AGENTS T-19 提到真实使用的是 `ai_tools_panel.code_editor`） |
| `wb_clear` / `wb_delete` / `wb_close` | 清理对应场景产物（遵循插件/绘图对象 cleanup 约定） |
| `widget_highlight` / `widget_setState` / `widget_annotation` / `widget_reveal` | 3D Viewer / ECharts / 函数探索器 / 算法可视化 / 插件参数控制（需各面板提供 QMetaObject 可调用槽或信号/命令） |
| `play_video` | P2；暂以图片/动画替代 |
| `discussion` | 触发 B2 课堂调度器发起角色讨论 |

3. 不要继续把动作塞进 `ui/_mixin_ai.py::execute_ai_action`（AGENTS T-21：圈复杂度 41 已锁定不得再升）；`execute_ai_action` 可保留兼容并委托给新动作层。
4. `speak_at_location` 校验器已存在但未注册成工具；评估是否正式注册（或并入 `speech` 动作），并补齐参数 schema 与注册。

**验收**：每个动作有参数校验拒绝非法输入的测试；动作执行在主线程安全更新控件（跨线程用 `QMetaObject.invokeMethod` / `QTimer.singleShot`，遵守 AGENTS §5.4）；新增面板/命令同步 i18n。

### 4.5 B5：深度交互数学场景（P1）

**目标**：AI 生成“可动手”的数学交互场景，而非仅讲解。优先复用 Axiom 已有的可控可视化能力，降低任意 HTML 生成带来的安全/离线风险。

**OpenMAIC 参考**：`skills/agent-runtime/deep-interactive/`、`packages/@openmaic/generation/src/interactive-script-validator.ts`、`interactive-post-processor.ts`、`lib/types/widgets.ts`（`simulation` / `gameType` / `drawing` / `visualizationType` / `procedureType` 等 `WidgetOutline` 字段）、README 深度交互模式。

**Axiom 落地路径**：
1. 定义受控 `interactive` 场景规格（建议）：
   - `visualization`：3D 曲面/隐函数/向量场 → 3D Viewer 插件参数；
   - `function_explore`：函数表达式 + 可调参数范围 → Function Explorer / Animation Studio 参数动画；
   - `chart`：数据 + ECharts option；
   - `algorithm`：算法名 + 输入数据 → `AlgoAnimator` / 算法可视化面板（现有 bubble/quick sort、BFS/DFS/Dijkstra、凸包、KMeans）；
   - `notebook`：可执行 Python cell + 预期观察问题（走沙箱）；
   - `html_widget`（兜底，可选）：受控 HTML 页面，必须通过 HTML/脚本校验与沙箱隔离。
2. `html_widget` 若启用：必须在生成后做静态校验（禁止网络外链/危险 API，参考 `interactive-script-validator.ts` 思路 + Axiom 安全评审），并处理离线资源内联（KaTeX/Three.js/ECharts 不得依赖外网 CDN，规避 README 已知离线空白问题）。
3. 交互操作事件回传 `StudentModel`（如调整参数次数、完成挑战），供自适应与课堂讨论使用。

### 4.6 B6：PBL 项目制学习（P1）

**目标**：提供“数学建模 / Python 编程项目”模式：AI 三角色（导师/规划师/程序员，对应 OpenMAIC PBL v3 伙伴）陪伴学生按里程碑完成项目；项目代码在 Axiom 本地沙箱验证，产出可运行结果与复盘报告。

**OpenMAIC 参考**：
- 数据与运行时：`lib/pbl/v2/types.ts`（`PBLProject` / `PBLMilestone` / `PBLMicrotask` / `PBLSubmission` / `PBLEvaluation` / `PBLEngagementSummary` / `PBLClosingQuality`）；
- Agents：`lib/pbl/v2/agents/instructor.ts`、`planner.ts`、`planner-core.ts`、`evaluator.ts`、`simulator.ts`、`tier-guidance.ts`；
- 运营内核：`lib/pbl/v2/operations/kernel/`（`progress.ts`、`proficiency.ts`、`engagement.ts`、`task-completion.ts`、`runtime-events.ts`）；
- 步骤技能：`skills/pbl/`（10 个）；文档：`docs/vocational-task-engine.zh-cn.mdx`（任务引擎思路）；
- 产品流程：README v1.7.0 四环节（讨论与决策 → 审阅计划 → 编写并测试代码 → 复盘与测验）。

**Axiom 落地路径**：
1. 新增 `core/pbl_manager.py`（建议）+ `data/pbl_schema.py`（复用/扩展 `project_schema.py` 的 canonical 模式，不另起多个写入方）：
   - 项目 → 里程碑 → 微任务状态机（进度、状态、提交物、评估记录）；append-only 事件账本 + 汇总缓存（借鉴 `PBLEngagementSummary`）。
2. 三个角色复用 `agent_registry` 注册 + `classroom_orchestrator` 调度；各步骤技能直接来自 `skills/pbl/*` 的适配版本。
3. 代码执行/验证：使用 `core/sandbox.py::SandboxManager`（保持 `sandbox_security` 白名单不放宽）或 `core/jupyter_manager.py` 会话内核；执行前提示用户确认，输出/图表回传评估器。
4. 作品提交：文本、代码文件、图表/截图；AI evaluator 生成结构化评估（是否达标、问题、下一步提示），并在里程碑结束生成复盘（对齐 `pbl-recap`）。
5. 过程数据写入 `StudentModel`（错误签名/重复错误/概念解锁），用于后续自适应。

**为什么 Axiom 适合**：Axiom 已具备“计算引擎 + 安全沙箱 + 多智能体消息总线 + 学生画像”，OpenMAIC PBL 的“离线沙箱验证后发布”理念可直接落地在本地桌面环境。

### 4.7 B7：知识库 / 资料库与检索（P1；联网调研 P2）

**目标**：用户导入教材/讲义/竞赛题/论文，入库长期保存并可在 AI 对话/课堂生成中用 `@` 引用；检索结果带来源，便于生成有依据的讲解与题目。

**OpenMAIC 参考**：`app/api/materials/`、`app/api/folders/`、`lib/rag/chunking/document.ts`、`lib/rag/ingest/document.ts`、`lib/rag/providers/in-memory-lexical-index.ts`、`lib/rag/index.ts`、`lib/types/material-chapters.ts`、`lib/prompts/templates/material-chapters/`。

**Axiom 落地路径**：
1. 存储：本地目录（默认项目级 `mathlab/data/materials/`，可配置库位置，避免写入只读安装目录）；每份资料保留原始文件 + 元数据（标题、类型、标签、章节、导入时间）+ 切块文本。
2. 解析：先支持 `.txt` / `.md` / `.py` / `.json`；PDF 文本抽取作为可选依赖（缺失时友好提示）；公式密集 PDF 的 OCR/结构化留待 P2（可参考 MinerU / MiniCPM-OCR 的外部服务思路，但需 URL/隐私约束）。
3. 检索：先用 `sklearn` TF-IDF（与 `skill_manager.py` 一致的依赖路径）做章节切块检索；接口抽象为 `Retriever`，后续可替换向量库；检索命中注入时带来源与片段范围。
4. 面板：新增知识库面板（`ui/knowledge_panel.py` 建议），支持导入/删除/文件夹/预览/在 AI 输入框 `@资料名`；遵循 `ui/qss` token 与 `t()` i18n。
5. 联网调研（P2）：抽象 `web_search` 槽位与统一结果结构；若实现网页抓取，必须引入 URL guard（参考 OpenMAIC `AGENTS.md` 要求：用户提供 URL 的服务端请求走已有 URL guard）并默认关闭；`deep-research` / `fact-check` 技能仅在有检索结果时启用，答案附来源。

### 4.8 B8：教学技能（SKILL.md）体系（P0/P1）

**目标**：把 OpenMAIC 的 25 个教学技能中有价值的部分引入 Axiom，变成可在课堂生成/AI 辅导中按需启用的“技能包”，替代当前只存 `intent → code` 的简单缓存。

**OpenMAIC 参考**：`skills/agent-runtime/*/SKILL.md`、`skills/classroom/classroom-explanation/SKILL.md`、`skills/pbl/*/SKILL.md`；其中部分技能附带 `outline-constraints.json`（结构化约束）与 `references/`（按需加载的参考文档）。

**首批建议引入（数学 + 学习科学相关）**：

| OpenMAIC 技能 | 在 Axiom 的用途 |
| :--- | :--- |
| `curriculum-planner` | 多节课/系列课程规划（章节 → 课堂系列） |
| `feynman-learning` | 费曼学习循环（先让学习者解释，暴露盲点） |
| `zone-of-proximal-development` | 诊断 → 针对性复习 → 支架 → 独立练习（与现有 `StudentModel` ZPD 天然契合） |
| `predict-observe-explain` | 数学实验/函数探索课的 POE 探究流程 |
| `spiral-curriculum` | 多阶段螺旋课程（概念在更高复杂度复现） |
| `understanding-by-design` | 以迁移性理解为目标逆向设计课堂 |
| `learning-to-learn` | 元认知与学习策略并行目标 |
| `deep-interactive` | 交互式课堂规划（与 B5 配合） |
| `deep-research` / `fact-check` | 联网调研/事实核查（与 B7 配合，P2） |
| `lecture-style` / `workshop-style` / `long-form-sitting` | 不同授课风格与时长分配 |
| `build-personal-skill` | 从历史课堂/对话构建个人教学技能（P2） |
| `classroom-explanation` | 课堂即时问答讲解 |
| `pbl-*`（10 个） | B6 PBL 各步骤 |

**Axiom 落地路径**：
1. 保留现有 `SkillLibrary` 作为“解题代码片段库”；新增技能包加载器（可放在 `core/skill_manager.py` 扩展或 `core/skill_pack.py`），目录建议 `mathlab/config/skills/<id>/SKILL.md`（与 `config/prompts.yaml` 同属配置资源，注意打包时同步进 spec 的 datas，参考 AGENTS 对 `prompts.yaml` 的打包约定）。
2. `SKILL.md` 解析：YAML frontmatter（`name` / `description`）+ 正文（指令）+ 可选 `constraints.json` / `references/`；按 `description` 与实际场景（课堂模式、出题、PBL 步骤、联网）匹配启用，不把全部技能注进全局 prompt。
3. 许可：从 OpenMAIC 复制的 `SKILL.md` 文本保留来源与 MIT 声明（在文件头或 `NOTICE` 中注明）；不要复制 LGPL 子包内容。
4. 测试：技能匹配/加载/禁用路径单测；解析失败降级为忽略。

### 4.9 S1：模型槽位与多提供商配置（P0/P1）

**目标**：用一份配置声明 `providers` 与 `slots`，让课堂大纲、场景生成、判分、嵌入/检索、TTS、搜索各用合适的模型，支持回退；同时保持与旧 `settings.json` 三字段兼容。

**OpenMAIC 参考**：`openmaic.example.yml`（`providers` / `preset` / `apiKey: ${VAR}` / `slots` / `lock` / `allowUserKeys` / 空值关闭能力）、`lib/ai/*`、`lib/model-settings/*`、`docs/configuration.zh-cn.mdx`、`docs/supported-models.zh-cn.mdx`。

**Axiom 落地路径**：
1. 在 `settings.json` 增加可选 `providers` / `slots`（默认值写入 `config_manager._DEFAULT_CONFIG`，沿用 `update_config()` 唯一写入口）；旧 `ai_api_key/ai_base_url/ai_model` 继续生效并自动映射为默认 `llm` 槽位。
2. 新增 `core/model_slots.py`（建议）或扩展 `AIManager`：
   - `provider`：`id` / `type`（openai-compatible 等）/ `base_url` / `api_key`（或环境变量引用）/ `models`；
   - `slot`：`llm`、`course.outline`、`course.content`、`quiz`、`grading`、`embedding`、`tts`、`search`（按需启用）；
   - `fallback` 回退模型；`lock` 是否允许 UI 覆盖（桌面单用户可按需简化）。
3. 共享层不硬编码具体模型/厂商（对齐 OpenMAIC 评审规范“Provider neutrality”与 Axiom 现有“OpenAI 兼容 + 自定义 base_url”设计）。
4. 偏好设置增加“测试连接 / 拉取模型列表”（可选），仍把密钥保存在 `settings.json` 且提交前须为空（AGENTS §8.3）；文档/测试不写入真实 key。

### 4.10 S2/S3：异步任务、课程库与撤销（P1）

- **异步生成**：沿用 `core/async_workers.py`（`QRunnable` + `QThreadPool`）与 `ai_engine_worker.py`；生成阶段化任务 + 取消标志 + 失败信息（参考 `generation-run-client/failure-message.ts` 的可读错误映射）。
- **本地课程库**：在项目文件之外增加索引（最近打开、标题、标签、文件夹），参考 `openmaic` 的课程库/文件夹概念但完全本地化；避免新增服务端依赖。
- **课程级撤销**：扩展 `core/undo_stack.py` 支持事务/组合命令（一次生成/一次技能应用作为可撤销单元）；保存前不破坏现有画布撤销行为。
- **自动保存**：沿用 `AutoSaver`/`config_manager.autosave_interval` 约定，不绕过 `update_config()`。

---

## 5. 建议的 Lesson/Scene 数据模型（草案，非现有实现）

> 仅作为设计参考；实际写入 `.mathlab` 时必须通过 `data/project_schema.py` 的 canonical 入口并兼容旧文件。

```json
{
  "lesson": {
    "id": "string",
    "title": "导数的几何意义",
    "language": "zh-CN",
    "goals": ["理解导数即切线斜率", "能求给定点处的切线方程"],
    "studentProfileRef": "default",
    "sourceRefs": [
      { "materialId": "mat_001", "chunkId": "c_12", "title": "人教版选择性必修二 §5.1" }
    ],
    "skills": ["curriculum-planner", "predict-observe-explain"],
    "scenes": [
      {
        "id": "scene_1",
        "type": "explain",
        "title": "从割线到切线",
        "objective": "通过动态观察理解极限过程",
        "estimatedSeconds": 180,
        "content": { "markdown": "...", "latex": ["f'(x_0)=\\lim_{h\\to 0}\\frac{f(x_0+h)-f(x_0)}{h}"] },
        "actions": [
          { "type": "speech", "text": "我们先看割线斜率的变化……" },
          { "type": "canvas_draw", "commands": [{ "type": "add_point", "x": 1, "y": 1, "name": "P" }] },
          { "type": "spotlight", "target": "canvas:secant_PQ" }
        ]
      },
      {
        "id": "scene_2",
        "type": "canvas",
        "title": "动手拖动 h",
        "content": { "functions": [{ "expr": "x^2", "domain": [-3, 3] }], "interactiveParams": ["h"] }
      },
      {
        "id": "scene_3",
        "type": "quiz",
        "title": "随堂检测",
        "content": {
          "questions": [
            {
              "id": "q1",
              "type": "single",
              "knowledge_point": "导数与切线",
              "question": "f(x)=x^2 在 x=1 处的切线斜率为？",
              "options": ["0", "1", "2", "4"],
              "answer": "2",
              "explanation": "f'(x)=2x，f'(1)=2"
            }
          ]
        }
      },
      {
        "id": "scene_4",
        "type": "pbl",
        "title": "项目：设计一个最短路径模型",
        "content": { "milestones": [], "roles": ["tutor", "planner", "coder"] }
      }
    ]
  }
}
```

**场景类型 ↔ Axiom 能力对应**

| Axiom 场景类型（建议） | 承载面板/引擎 | 对应 OpenMAIC 概念 |
| :--- | :--- | :--- |
| `explain` | AI 面板 + 画板 + Notebook 公式 | `slide`（讲解 + 动作） |
| `canvas` | `GeometryEngine` / `ui/canvas.py` | `slide` 白板 / 交互式几何 |
| `notebook` | `ui/notebook_panel.py` + 沙箱内核 | `slide` + `interactive(code)` |
| `quiz` | `ui/quiz_panel.py` + B3 | `quiz` |
| `interactive` | 5 个插件 / Function Explorer / AlgoVis / ECharts | `interactive` widget |
| `pbl` | B6 PBL 管理器 + 沙箱 | `pbl` |

---

## 6. 不需要 / 不建议直接搬的部分

| OpenMAIC 能力 | 不直接搬的理由 | Axiom 替代方案 |
| :--- | :--- | :--- |
| Next.js / React 应用与组件体系（`app/`、`components/`、`lib/hooks`、Tailwind/shadcn） | Axiom 是 PySide6 桌面前端，技术栈完全不同 | 业务逻辑以 Python 重写；面板用 Qt + `ui/qss` token 样式 |
| PostgreSQL 服务端持久化、`/api/persistence`、多租户 / ACCESS_CODE / 身份认证 | 桌面单用户本地优先，不部署常驻服务 | `.mathlab` 文件 + 本地课程库索引；`owner` 概念对应项目/用户目录隔离 |
| 服务端常驻生成进程、SSE 轮询、Vercel/Docker 部署 | 桌面应用无服务端进程 | 后台线程/Worker + Qt 信号；任务状态存内存或项目临时状态 |
| `render-service`（Chromium + FFmpeg 容器）与视频导出队列 | 体量与部署成本高，对数学桌面工作台非核心 | 先用动画截图/GIF 或可选外部 `ffmpeg`（P2） |
| 外部 Agent 工作台 / OpenClaw / ClawHub / 聊天平台集成 | 目标用户在本机窗口内使用，无聊天渠道需求 | 仅借鉴 SOP 写法；在本机内提供技能与脚本入口 |
| 图片/视频生成 provider 全量接入 | 数学教学更依赖精确绘图/公式/计算，生成式图片/视频价值有限且成本高 | 优先几何绘制、函数图、ECharts、3D 插件；媒体生成作为远期可选项 |
| 完整 11 语言 i18n | Axiom 当前中英双语且 CI 有对称守卫 | 继续维护 `zh.json` / `en.json` 同步；如需扩展再评估 |
| `packages/mathml2omml`（LGPL-3.0-or-later）直接并入 | Axiom 主体为 CASAL v1.0；LGPL 子包有独立许可义务，不能随意混入 | 若做 PPTX 公式导出，独立进程/可选依赖方式评估，或使用其他许可清晰的方案 |

---

## 7. 实施约束与风险（必须遵守）

### 7.1 Axiom 架构与质量约束（来自 `AGENTS.md`）

- **分层方向**：`ui → core/utils/data`；`core` 禁止 import `mathlab.ui.*`；插件只通过 `core.extension_api.MathLabAPI` 与 `core.plugin_base`（§4.1、§4.5）。
- **唯一引擎实例**：新引擎只在 `MainWindow._init_engines()` 创建，Mixin/面板通过 `self.<engine>` 或 API 使用（§4.3）。
- **配置写入**：`settings.json` 只能走 `utils/config_manager.update_config(patch)`；禁止直写 `open(settings.json, "w")`（§4.6 / T-11）。
- **工程文件**：新增 `.mathlab` 字段先改 `data/project_schema.py` 的 `build_project()` / `normalize_project()`（§4.7 / T-12）。
- **UI 约定**：新 Dock 使用 `setObjectName`；文案走 `t("namespace.key")` 并同步 `locale/zh.json` 与 `en.json`；不写硬编码颜色值（主题 token + `ui/qss/*.qss`）；不过度扩展超过 800 行的大文件，避免继续堆叠 `execute_ai_action`（§5 / T-20、T-21）。
- **线程**：禁止后台线程直接操作 QWidget；后台用 `QRunnable` + `QThreadPool` 或 `QThread` + 信号；长耗时初始化挂 `_deferred_init()`（§5.4、§5.5）。
- **测试**：UI 改动补 `@pytest.mark.qt`，关键链路补 `@pytest.mark.e2e`；只允许 5 个已注册 marker；新增测试用 `qtbot.waitUntil`，不写 `time.sleep`（§7）。
- **代码质量门**：`black --line-length=120`、`isort --profile black`、`flake8`、`mypy`、`pylint`、`bandit -ll`（逐字参数见 §3.4）。
- **依赖**：新增运行依赖必须同步 `requirements.txt`、`mathlab/requirements.txt`、`mathlab/setup.py` 三份清单（由 `TestDependencyParity` 守护）。

### 7.2 安全与合规

1. **沙箱白名单不得放宽**：任何 PBL/交互式代码执行都走现有 `core/sandbox.py` / `sandbox_script.py` 双扫描；不得新增 `eval` / `exec` / `__import__` / `os` / `subprocess` 等豁免（Axiom AGENTS §8.2）。
2. **表达式解析**：所有公式等价判断、SymPy 解析必须走 `core/expression_guard.py::safe_parse_expr` / `safe_sympify`，禁止直接 `sympy.sympify` / `parse_expr`（§8.5）。
3. **密钥**：`mathlab/settings.json` 含 `ai_api_key` 字段且被 Git 跟踪，提交前必须为空字符串；文档/测试夹具不得包含真实 Key、令牌、个人路径（§8.3）。
4. **联网抓取**：如引入 web fetch/search，必须实现 URL guard（拒绝内网/本地/元数据地址、协议限制、重定向校验）并默认关闭；OpenMAIC 评审规范亦要求用户 URL 请求走 URL guard。自动化测试覆盖绕过路径。
5. **Prompt 卫生**：把权威运行态（场景/画板 JSON/学生画像）与学习者输入用明确分隔符隔离；特性规则只放在对应技能/场景提示词里，不进入全局 prompt（与 OpenMAIC AGENTS “Runtime and prompt hygiene”一致）。
6. **许可证**：
   - OpenMAIC 根项目为 **MIT**：可借鉴/复用业务设计与代码片段，但复制时应保留版权与许可声明，建议在 Axiom 内增加 `THIRD_PARTY_NOTICES`（或文档注释）记录来源；
   - `packages/mathml2omml` 为 **LGPL-3.0-or-later**，`packages/pptxgenjs` 为 MIT 第三方；不要未经许可评估直接并入 Axiom 主体；
   - Axiom 为 **CASAL v1.0**，明确禁止将本仓库源码用于 AI/ML 训练；同时不得删除/替换既有版权头（AGENTS §8.1）。
7. **离线可用性**：Axiom README 已知 KaTeX/marked/ECharts/three.js 依赖 CDN、部分页面离线空白。交互式场景/导出 HTML 若引入这些库，应优先本地打包或内联资源，避免离线课堂失效。

### 7.3 风险与缓解

| 风险 | 影响 | 缓解 |
| :--- | :--- | :--- |
| Function Calling 未闭环 | 工具型业务（测验、动作、PBL）无法真正生效 | P0 先修 `tool_call_id` 回执与工具结果消息回填；补端到端单测 |
| 长耗时生成阻塞/超时 | 用户界面卡死或生成中断 | 后台 Worker + 分阶段进度 + 取消 + 重试；上下文预算控制；复用 `ReasoningCache` |
| LLM 生成非法 JSON / 场景 | 项目文件损坏或场景不可用 | JSON schema 校验 + 一次修复重试 + `normalize_project()` 归一化；坏场景跳过并提示 |
| 任意 HTML widget 带来安全/离线问题 | XSS 或空白页面 | 优先受控插件配置；HTML 兜底必须沙箱化、静态校验、内联依赖；默认禁用外链 |
| 多智能体讨论失控（轮次/成本） | token 费用与延迟不可控 | 轮次上限、角色发言长度、按需上下文、可随时中断 |
| 文档与代码漂移 | 误导后续开发 | 更新 `README.md`「当前状态」与 `mathlab/docs/`；遵循“先读后改、最小变更” |

---

## 8. 分期路线图

> 规模标记：S（约 1 周内）/ M（约 2–4 周）/ L（约 1–2 月），仅供排期参考。
> 可执行任务拆分（子任务、依赖、验收）见 `mathlab/docs/openmaic_task_breakdown.md`。

### P0（先做，打通底座与最小闭环）

| # | 交付物 | 涉及位置（建议） | 规模 | 验收要点 |
| :--- | :--- | :--- | :---: | :--- |
| 1 | AI Function Calling 闭环修复：回传 `tool_call_id`、工具结果写回消息上下文、失败重试 | `core/ai_engine_worker.py`、`core/memory_manager.py`、`ui/ai_tools_panel.py` | S-M | 工具调用回执链单测；AI 面板可连续调用 `execute_geometry_draw` / `generate_math_quiz` 并基于结果继续推理 |
| 2 | `lesson` 数据草案 + `project_schema` 扩展（向后兼容） | `data/project_schema.py`、`data/project.py` | S | 旧 `.mathlab` 可读；新字段归一化幂等测试 |
| 3 | 两阶段课堂生成器（大纲 → 场景；先支持 explain/canvas/notebook/quiz 四类） | `core/lesson_generator.py`、`core/planner_agent.py`、`config/prompts.yaml` | M-L | Mock LLM 单测生成合法 lesson；真实模型手测一个数学主题；生成过程可取消、进度可见、质量门生效 |
| 4 | 测验判分引擎 + `quiz_panel` 升级 + `StudentModel` 回写 | `core/quiz_engine.py`、`ui/quiz_panel.py`、`core/student_model.py`（调用） | M | 单选/多选/填空/简答判分测试；错题可视化解释保留；掌握度变化测试；UI 补 qt 测试 |
| 5 | 技能包加载器（首批 6-8 个数学相关 `SKILL.md`） | `core/skill_manager.py` 扩展、`mathlab/config/skills/`、打包 datas | M | 技能匹配/按需注入测试；不污染全局 prompt；保留 OpenMAIC MIT 来源声明 |
| 6 | 模型槽位配置（providers/slots，旧三字段兼容） | `core/model_slots.py` 或 `core/ai_manager.py`、`utils/config_manager.py`、`preferences_dialog.py` | M | 旧配置自动映射；槽位回退测试；共享层无厂商硬编码；密钥不入库/不入文档 |

### P1（课堂化与学习闭环）

| # | 交付物 | 涉及位置（建议） | 规模 | 验收要点 |
| :--- | :--- | :--- | :---: | :--- |
| 7 | 多智能体课堂模式（教师 + 同学人格 + 圆桌讨论） | `core/classroom_orchestrator.py`、`core/agent_registry.py`、`ui/ai_tools_panel.py` | L | 模式切换；角色轮次/长度上限；消息总线记录；UI 测试与 i18n 同步 |
| 8 | 教学动作引擎 + 场景回放 | `core/teaching_actions.py`、`ui/canvas.py`、插件面板接口 | L | 动作 schema/校验/白名单；至少覆盖高亮、绘图、公式、图表、widget 参数；跨线程更新安全 |
| 9 | 交互式场景（受控插件规格：3D/函数动画/ECharts/算法动画/Notebook 实验） | `core/lesson_generator.py` 场景分支、插件适配 | M-L | 每类场景有生成样例与测试；离线可用；不依赖外网 CDN |
| 10 | 知识库面板 + 本地检索 + `@引用` | `core/knowledge_base.py`、`ui/knowledge_panel.py`、`core/context_assembler.py` | L | 导入/删除/检索带来源；TF-IDF 离线可用；AI 输入 `@` 引用生效 |
| 11 | PBL 项目管理器（里程碑/微任务/提交/评估 + 沙箱验证） | `core/pbl_manager.py`、`data/pbl_schema.py`、`skills/pbl/*` 适配、`core/sandbox.py` 复用 | L | 一个数学建模/Python 项目全流程手测；沙箱验证不绕过安全扫描；过程数据写画像 |
| 12 | 本地课程库索引 + 课程级撤销 | `data/`、`core/undo_stack.py`、`ui/` | M | 最近课程/文件夹/标签；生成/批量修改可整体撤销 |
| 13 | 课程包导出（ZIP + 离线 HTML/讲义） | `core/lesson_exporter.py` | M | 导出包含 lesson JSON、Notebook/图表/画板快照；离线可打开 |

### P2（扩展生态与可选能力）

- 联网搜索 / 网页抓取（URL guard + 来源引用）+ `deep-research` / `fact-check` 技能；
- 轻量 TTS 讲解（`tts` 槽位，OpenAI 兼容或本地 TTS），ASR 按需；
- PPTX 导出（先评估 `mathml2omml` LGPL 许可策略）与 PPTX 导入；
- 轻量视频/GIF 导出（复用 Animation Studio + 可选外部 ffmpeg）；
- 个人技能构建（借鉴 `build-personal-skill`）；
- 更多教学风格技能（`lecture-style` / `workshop-style` / `long-form-sitting` 等）。

---

## 9. 参考索引

### 9.1 OpenMAIC 关键文件

| 主题 | 路径 |
| :--- | :--- |
| 项目总览与功能/架构 | `README-zh.md`（另见 `README.md`）、`CHANGELOG.md` |
| 生成流水线 | `packages/@openmaic/generation/src/`（`outline-generator.ts`、`outline-types.ts`、`scene-generator.ts`、`scene-types.ts`、`interactive-*.ts`、`generation-retry.ts`、`json-repair.ts`、`pbl/`） |
| 课程/场景 DSL | `packages/@openmaic/dsl/src/`（`stage.ts`、`action.ts`、`slides.ts`、`interactive.ts`、`pbl.ts`、`pbl-v3.ts`、`normalize.ts`、`validate.ts`） |
| 场景类型定义 | `lib/types/generation.ts:154`、`lib/types/stage.ts:22`（`slide`/`quiz`/`interactive`/`pbl`） |
| 动作引擎与编排 | `lib/action/engine.ts`、`lib/choreography/*`、`lib/types/action.ts`、`lib/api/stage-api*.ts` |
| 多智能体导演循环 | `lib/chat/pi/`（`director-loop.ts`、`prompts.ts`、`tool-schemas.ts`、`send.ts`、`README.md`） |
| 智能体注册表 | `lib/orchestration/registry/`、`lib/orchestration/summarizers/` |
| 测验与判分 | `lib/quiz/grading.ts`、`lib/quiz/runtime.ts`、`app/api/quiz-grade/` |
| PBL | `lib/pbl/v2/agents/`、`lib/pbl/v2/operations/kernel/`、`lib/pbl/v2/types.ts`、`skills/pbl/*` |
| 知识库 / RAG | `lib/rag/`、`app/api/materials/`、`app/api/folders/`、`lib/types/material-chapters.ts`、`lib/prompts/templates/material-chapters/` |
| 联网搜索 / 抓取 | `lib/web-search/`、`lib/web-fetch/`、`lib/prompts/templates/web-search-query-rewrite/` |
| 技能体系 | `skills/agent-runtime/*/SKILL.md`、`skills/classroom/classroom-explanation/SKILL.md`、`skills/pbl/*/SKILL.md`、`skills/openmaic/SKILL.md`、`skills/README.md` |
| 导出 | `lib/export/`、`packages/@openmaic/exporter/`、`render-service/`、`packages/mathml2omml/`（LGPL-3.0-or-later）、`packages/pptxgenjs/`（MIT） |
| 模型配置与文档 | `openmaic.example.yml`、`packages/docs/content/docs/configuration.zh-cn.mdx`、`supported-models.zh-cn.mdx`、`docs/vocational-task-engine.zh-cn.mdx` |
| 持久化/安全约定 | `packages/@openmaic/storage/`、`app/api/persistence/`、`AGENTS.md`（URL guard / owner scoping / provider neutrality / prompt hygiene） |

### 9.2 Axiom 关键文件

| 主题 | 路径 |
| :--- | :--- |
| 项目现状与架构约定 | `README.md`（「当前状态」）、`AGENTS.md` |
| 多智能体与工具 | `mathlab/core/planner_agent.py`、`core/agent_registry.py`、`core/agent_message.py`、`core/agent_memory.py`、`core/ai_tools.py`、`core/ai_manager.py`、`core/ai_engine_worker.py`、`core/ai_facade.py` |
| 教学法与学习画像 | `mathlab/core/pedagogical_engine.py`、`core/student_model.py`、`mathlab/docs/agent_memory.md`、`mathlab/docs/ai_manager_split.md` |
| 界面与插件 | `mathlab/ui/ai_tools_panel.py`、`ui/quiz_panel.py`、`ui/notebook_panel.py`、`ui/canvas.py`、`ui/code_editor.py`、`ui/_mixin_ai.py`、`ui/shell/*`、`ui/qss/*.qss`、`mathlab/plugins/*` |
| 计算、沙箱与表达式安全 | `mathlab/core/geometry_engine.py`、`core/cas_provider.py`、`core/num_engine.py`、`core/sandbox.py`、`core/sandbox_security.py`、`core/sandbox_script.py`、`core/expression_guard.py`、`core/jupyter_manager.py` |
| 数据与配置 | `mathlab/data/project_schema.py`、`data/project.py`、`data/file_manager.py`、`utils/config_manager.py`、`mathlab/settings.json`、`mathlab/config/prompts.yaml`、`mathlab/locale/zh.json` / `en.json`、`core/skill_manager.py` |
| 文档与测试约定 | `mathlab/docs/*.md`、`mathlab/tests/{unit,integration,e2e}/`、`mathlab/scripts/` |

---

*本文档为业务提取与方案设计稿；落地实现前请按 Axiom `AGENTS.md` 的“先读后改 / 最小变更 / 每轮自检”流程执行，并同步更新 `README.md` 与 `mathlab/locale/*.json`。*
