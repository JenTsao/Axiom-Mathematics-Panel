# OpenMAIC 业务落地任务拆分（WBS）

> 来源：`mathlab/docs/openmaic_business_adoption.md`
> 生成日期：2026-12-19
> 说明：本文把该文档 §8 的分期路线图拆成可执行任务。任务编号与文档的 B1–B8、S1–S4 对应。
> 源码核对（2026-12-19）：`ai_engine_worker.py:206` 仅发出 `(name, args)`，无 `tool_call_id`；`ai_manager.py:276` 单次 worker，无工具结果回填后的续跑循环；`memory_manager.py:28` 的 `add_tool_message` 零调用；`project_schema.py` 无 `lesson` 字段；`config_manager._DEFAULT_CONFIG` 仅有 `ai_api_key` / `ai_base_url` / `ai_model` 三项 AI 配置。

## 1. 通用约束（每个任务均适用）

- 质量门逐字执行 `AGENTS.md` §3.4：`black`、`isort`、`flake8`、`mypy`、`pylint`、`bandit -ll`。
- 分层方向 `ui -> core -> utils`；`core` 禁止导入 `mathlab.ui.*`（§4.1）。
- 新引擎只在 `MainWindow._init_engines()` 创建（§4.3）。
- 配置写入只走 `utils/config_manager.update_config(patch)`（§4.6）。
- `.mathlab` 字段先改 `data/project_schema.py` 的 `build_project()` / `normalize_project()`（§4.7）。
- UI：Dock 设 `setObjectName`；文案走 `t()` 且 `locale/zh.json` 与 `en.json` 同步；色值只用主题 token 与 `ui/qss/*.qss`（§5、§6）。
- 线程：后台用 `QRunnable` / `QThread` + 信号，禁止后台线程直接操作 QWidget（§5.4）。
- 表达式解析只走 `core/expression_guard.py`（§8.5）；沙箱白名单不得放宽（§8.2）。
- 新增运行依赖同步三份清单（根 `requirements.txt`、`mathlab/requirements.txt`、`setup.py`）。
- 测试：单元测试进 `mathlab/tests/unit/`；UI 改动补 `@pytest.mark.qt`；只用已注册的 5 个 marker；不写 `time.sleep`。
- 复制 OpenMAIC（MIT）文本保留来源声明，汇总到 `THIRD_PARTY_NOTICES`；不得引入 `mathml2omml`（LGPL-3.0-or-later）。

## 2. P0：先做，打通底座与最小闭环

### P0-1 AI Function Calling 闭环（S-M，阻塞 B2–B6）

依赖：无。

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P0-1a | worker 缓冲区记录 `id`；信号携带 `call_id`；JSON 参数解析失败时上报结构化错误 | `core/ai_engine_worker.py` | `_accumulate_tool_call` / `_emit_tool_calls` 支持 id，信号签名更新 |
| P0-1b | `ask` 支持工具结果回填后的续跑循环：assistant tool_calls 消息 + tool 消息写回上下文，上限 5 轮，可取消 | `core/ai_manager.py` | 新增工具循环入口；单测 mock client 连续两轮调用 |
| P0-1c | 会话历史正确记录 tool 消息 | `core/memory_manager.py` | `add_tool_message` 实际接入；上下文裁剪保留配对完整 |
| P0-1d | 工具执行返回结构化结果；参数校验失败、执行失败、异常也回填 | `ui/ai_tools_panel.py` | `on_tool_call_received` 返回结果字典，由回调链交回 `AIManager` |
| P0-1e | 端到端单测与 Qt 测试 | `mathlab/tests/unit/`、`mathlab/tests/` | 分片聚合、连续调用、取消各有用例 |

验收：
- worker 单测覆盖分片与 `id` 聚合；记忆层单测覆盖 assistant/tool 消息配对。
- AI 面板连续调用 `execute_geometry_draw` / `generate_math_quiz` 后能基于工具结果继续作答。
- 最多 5 轮并发出上限提示；取消后无悬挂 worker。

### P0-2 `lesson` 数据草案 + `project_schema` 扩展（S）

依赖：无。

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P0-2a | schema 定义 `lesson`（id、title、language、goals、studentProfileRef、sourceRefs、skills、scenes）与场景载荷校验函数 | `data/project_schema.py` | 常量与 `normalize_lesson()`（幂等） |
| P0-2b | `build_project()` 接受可选 `lesson`；`normalize_project()` 归一化旧文件 | `data/project_schema.py` | 旧 `.mathlab` 仍可读 |
| P0-2c | 读写与自动保存路径验证 | `data/project.py`、`_mixin_file_io.py` | 回归测试 |
| P0-2d | 单测：新旧格式、幂等、坏场景跳过并保留告警 | `mathlab/tests/unit/` | 测试文件 |

验收：现有 `.mathlab` 样本打开无变化；写入再读回 `lesson` 结构一致；`normalize_project` 连续两次结果相同。

### P0-3 两阶段课堂生成器（M-L，依赖 P0-1、P0-2）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P0-3a | 生成器骨架：JSON schema 校验 + 一次修复重试 | `core/lesson_generator.py` | `validate_outline`、`validate_scene`、`generate_with_repair` |
| P0-3b | `generate_outline(topic, materials, student_model)`；注入 Bloom/ZPD/UDL | `core/lesson_generator.py`、`core/pedagogical_engine.py` | `LessonOutline` 输出 |
| P0-3c | `generate_scenes`：先支持 explain / canvas / notebook / quiz 四类；每类产出可执行场景载荷 | `core/lesson_generator.py` | 四类场景分支；canvas 复用几何绘图命令集 |
| P0-3d | 提示词模板：大纲、场景、修复 | `config/prompts.yaml` | 模板条目 |
| P0-3e | 后台任务：分阶段进度（大纲、场景 i/n、校验、完成）、取消标志、可读错误信息 | `core/lesson_generator.py`、`core/async_workers.py` | Worker 与信号 |
| P0-3f | 质量门：`TeachingQualityEvaluator` 不通过时带反馈重试一次 | `core/lesson_generator.py` | 质量门记录 |
| P0-3g | AI 面板入口与结果写入当前项目；中英文案 | `ui/ai_tools_panel.py`、`locale/*.json` | 按钮、进度条、i18n key |
| P0-3h | 测试：Mock LLM 生成合法 lesson；取消；坏 JSON 修复；qt 测试 | `mathlab/tests/unit/`、`mathlab/tests/` | 测试文件 |

验收：Mock LLM 下稳定产出通过 schema 的 `lesson`；真实模型手测一个数学主题；生成不阻塞 UI；取消后状态可恢复；未通过质量门的场景有记录。

### P0-4 测验判分引擎 + `quiz_panel` 升级 + `StudentModel` 回写（M，可与 P0-1 并行）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P0-4a | 统一题目 schema：`single` / `multiple` / `fill_blank` / `short_answer`，字段含 `knowledge_point`、`answer`、`explanation` | `core/quiz_engine.py` | 数据结构与校验函数 |
| P0-4b | 确定性判分：选项集合比较；字符串规范化；数值容差；公式等价用 `expression_guard.safe_sympify` | `core/quiz_engine.py` | `grade_question()` |
| P0-4c | AI 判分：使用 `grading` 槽位，输出 `correct` / `partial` / `wrong` + `reason` / `hint` 的 JSON；槽位未配置时回退默认模型 | `core/quiz_engine.py`、`core/ai_manager.py` | 异步判分接口 |
| P0-4d | `quiz_panel` 增加多选、短答组件与判分结果卡片；保留 `trigger_visual_explanation`；判分异步不阻塞 UI | `ui/quiz_panel.py` | 新组件与信号 |
| P0-4e | 回写闭环：调用 `student_model_manager.get_model(...).record_interaction(...)`；`AdaptiveEngine` 调整下一题难度 | `core/quiz_engine.py`、`core/student_model.py` | 回写适配 |
| P0-4f | 工具链：`QUIZ_GENERATOR_SCHEMA` 增加多选/短答，扩展 `validate_tool_call` 边界 | `core/ai_tools.py` | schema 与校验器 |
| P0-4g | 测试：各题型边界（大小写、空格、等价公式、数值误差、多选顺序）；回写用临时目录；qt 测试 | `mathlab/tests/unit/`、`mathlab/tests/` | 测试文件 |

验收：题型的确定性边界全覆盖；判分确实改变 `StudentModel` 状态且不写 `~/.mathlab`；错题可视化解释仍可用；UI 有 qt 测试。

### P0-5 技能包加载器（M，可与 P0-1 并行）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P0-5a | 技能包解析：frontmatter（name/description）+ 正文 + 可选 `constraints.json` / `references/`；解析失败降级忽略 | `core/skill_pack.py` 或扩展 `core/skill_manager.py` | 加载与检索接口 |
| P0-5b | 首批 6–8 个数学/学习科学技能：`curriculum-planner`、`feynman-learning`、`zone-of-proximal-development`、`predict-observe-explain`、`spiral-curriculum`、`understanding-by-design`、`learning-to-learn`、`classroom-explanation` | `mathlab/config/skills/<id>/SKILL.md` | 技能文件 |
| P0-5c | 按需注入：按场景与 `description` 匹配；不写入全局 prompt；现有 `intent -> code` 缓存保留为子类型 | `core/skill_pack.py`、`core/context_assembler.py` | 匹配与注入函数 |
| P0-5d | 来源声明：文件头注明 OpenMAIC 来源与 MIT；新增 `THIRD_PARTY_NOTICES` | `THIRD_PARTY_NOTICES`、技能文件 | 声明 |
| P0-5e | 打包：两份 spec 的 datas 同步加入 `config/skills` | `mathlab.spec`、`mathlab/build_spec.spec` | datas 条目 |
| P0-5f | 测试：加载、匹配、禁用、坏文件降级 | `mathlab/tests/unit/` | 测试文件 |

验收：技能按场景匹配注入；全局 prompt 不包含未匹配技能；`config/skills` 进入打包产物；来源声明齐全。

### P0-6 模型槽位配置（M，可与 P0-1 并行）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P0-6a | 槽位与提供商解析：`providers`（id/type/base_url/api_key/api_key_env/models）、`slots`（llm、course.outline、course.content、quiz、grading、embedding、tts、search）、`fallback`、`lock` | `core/model_slots.py` | 数据模型与解析器 |
| P0-6b | 配置默认项与持久化 | `utils/config_manager.py` | `_DEFAULT_CONFIG` 增键；只走 `update_config` |
| P0-6c | `AIManager` 按槽位解析客户端；旧 `ai_api_key` / `ai_base_url` / `ai_model` 自动映射到 `llm`；共享层零厂商硬编码 | `core/ai_manager.py`、`core/model_slots.py` | 槽位解析与回退 |
| P0-6d | 偏好设置：槽位编辑、测试连接、拉取模型列表 | `ui/preferences_dialog.py` | 配置页与 i18n |
| P0-6e | 测试：旧配置映射、槽位回退、空槽位降级、密钥不出现在日志/测试夹具 | `mathlab/tests/unit/` | 测试文件 |

验收：旧 `settings.json` 无需改动即可工作；槽位回退可验证；共享层无厂商名硬编码；提交前 `ai_api_key` 为空。

## 3. P1：课堂化与学习闭环

### P1-7 多智能体课堂模式（L，依赖 P0-1、P0-3）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-7a | 课堂角色注册：AI 数学教师、苏格拉底导师、4 个同学人格（Class Clown / Deep Thinker / Note Taker / Inquisitive Mind）；含系统提示词与可选工具白名单 | `core/agent_registry.py` | 角色档与加载字段 |
| P1-7b | 课堂调度器：每回合决定发言者（教师讲解、同学提问、圆桌轮流、点名用户、工具动作）；输出结构化事件（文本 + 动作 JSON） | `core/classroom_orchestrator.py` | 调度循环 |
| P1-7c | 消息与历史：在 `MessageBus` 记录任务与通知，在 `MessageHistory` 留存对话；限制轮次与发言长度 | `core/classroom_orchestrator.py`、`core/agent_message.py` | 轮次与预算控制 |
| P1-7d | 上下文：用 `ContextAssembler` 按需注入当前场景、画板、画像、近期互动；学习者输入用明确分隔符包裹 | `core/classroom_orchestrator.py`、`core/context_assembler.py` | 上下文装配 |
| P1-7e | UI：AI 面板模式切换（一对一辅导 / 课堂讨论 / 辩论 / 自习）与角色选择 | `ui/ai_tools_panel.py`、`locale/*.json` | 控件与 i18n |
| P1-7f | 测试：轮次上限、中断、消息记录、提示词分隔、qt 测试 | `mathlab/tests/unit/`、`mathlab/tests/` | 测试文件 |

验收：模式切换可用；角色讨论有轮次与长度上限；消息总线有记录；可随时中断；i18n 双语齐全。

### P1-8 教学动作引擎与场景回放（L，依赖 P0-1）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-8a | 动作层骨架：动作 schema、参数校验、白名单执行；区分即时动作（高亮/激光/聚光）与同步动作（绘图/公式/图表/切换场景）；每个动作带 `action_id`、`scene_id` | `core/teaching_actions.py` | 注册表与校验器 |
| P1-8b | 执行器：画布高亮与脉冲、几何绘图（复用 `execute_geometry_draw` 命令集）、LaTeX 到 Notebook/公式浮层、图表到 ECharts/函数绘图、代码到编辑器、widget 参数操作 | `core/teaching_actions.py` 与各面板 | 各动作执行器 |
| P1-8c | 面板侧接口：3D Viewer / ECharts / 函数探索器 / 算法可视化 / Notebook 提供可调用槽或信号 | 插件与 `ui/` 面板 | 槽与信号 |
| P1-8d | 动作序列可序列化进 `lesson`；回放状态机（播放/暂停/跳步，idle/playing/paused） | `core/teaching_actions.py`、`ui/` 回放控件 | 回放模块 |
| P1-8e | `ui/_mixin_ai.py::execute_ai_action` 委托新层，不新增分支（复杂度棘轮 41 不升）；`speak_at_location` 正式注册或并入 `speech` | `ui/_mixin_ai.py`、`core/ai_tools.py` | 委托与工具注册 |
| P1-8f | 测试：每类动作的非法参数拒绝、跨线程更新安全、回放序列化 | `mathlab/tests/unit/`、`mathlab/tests/` | 测试文件 |

验收：至少覆盖高亮、绘图、公式、图表、widget 参数；非法参数全部拒绝；动作序列可存可取；后台结果经 `QMetaObject.invokeMethod` / `QTimer.singleShot` 回主线程。

### P1-9 受控交互式场景（M-L，依赖 P0-3）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-9a | 场景规格：`visualization`（3D 曲面/隐函数/向量场）、`function_explore`（表达式 + 参数范围）、`chart`（数据 + ECharts option）、`algorithm`（算法名 + 输入）、`notebook`（可执行 cell + 观察问题） | `data/project_schema.py`、`core/lesson_generator.py` | 规格 schema |
| P1-9b | 生成器分支：每类规格产出受控插件配置或 Notebook 载荷，不生成任意 HTML | `core/lesson_generator.py` | 场景分支 |
| P1-9c | 交互事件回传 `StudentModel`（调参次数、完成挑战） | `core/quiz_engine.py` 或新模块、`core/student_model.py` | 事件记录 |
| P1-9d | 测试：每类场景有生成样例与校验测试；离线可用，不依赖 CDN | `mathlab/tests/unit/` | 测试样例 |

验收：五类规格均可生成并由对应面板加载；无外网 CDN 依赖；事件能写入画像。`html_widget` 兜底不在此任务内，归 P2。

### P1-10 知识库面板与本地检索（L，独立可并行）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-10a | 本地资料库：原始文件 + 元数据（标题、类型、标签、章节、导入时间）+ 切块文本；默认库位置可配置，不写只读安装目录 | `core/knowledge_base.py` | 存储与索引文件 |
| P1-10b | 解析：先 `.txt` / `.md` / `.py` / `.json`；PDF 文本抽取作为可选依赖，缺失时友好提示 | `core/knowledge_base.py` | 解析器与降级 |
| P1-10c | 检索：`sklearn` TF-IDF 切块检索，接口抽象为 `Retriever`；命中带来源与片段范围 | `core/knowledge_base.py` | `Retriever` 接口与实现 |
| P1-10d | 注入：`context_assembler` 按需注入证据片段；AI 输入框支持 `@资料名`；课堂生成记录 `sourceRefs` | `core/context_assembler.py`、`ui/ai_tools_panel.py` | 引用解析 |
| P1-10e | 面板：导入、删除、文件夹、预览、`@引用`；主题 token、i18n、qt 测试 | `ui/knowledge_panel.py`、`locale/*.json` | 面板与测试 |

验收：导入、删除、检索带来源；离线检索可用；`@` 引用生效；不新增重依赖。

### P1-11 PBL 项目管理器（L，依赖 P0-5、P1-7、P0-1）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-11a | 数据结构与状态机：项目、里程碑、微任务、提交物、评估记录；append-only 事件账本 + 汇总缓存 | `data/pbl_schema.py`、`core/pbl_manager.py` | schema 与状态机 |
| P1-11b | 三 AI 角色（导师/规划师/评估者，复用注册表与调度器）与 10 个 pbl 步骤技能适配 | `core/pbl_manager.py`、`config/skills/pbl-*` | 角色与技能 |
| P1-11c | 沙箱验证：复用 `SandboxManager`，不放宽 `sandbox_security` 白名单；执行前用户确认 | `core/pbl_manager.py`、`core/sandbox.py` | 验证流程 |
| P1-11d | 提交与评估：文本/代码/图表提交，结构化评估（达标、问题、下一步），里程碑复盘 | `core/pbl_manager.py` | 评估器 |
| P1-11e | 过程数据写 `StudentModel`：错误签名、重复错误计数、概念解锁 | `core/pbl_manager.py`、`core/student_model.py` | 回写 |
| P1-11f | UI：PBL 面板与四环节流程（讨论与决策、审阅计划、编写并测试代码、复盘与测验） | `ui/`、`locale/*.json` | 面板与 i18n |
| P1-11g | 测试：状态机、事件账本、沙箱门禁、画像回写；一个完整数学建模/Python 项目手测 | `mathlab/tests/unit/`、`mathlab/tests/` | 测试文件 |

验收：一个数学建模或 Python 项目可走完全流程；代码验证不绕过安全扫描；事件账本不可改写；过程数据进入画像。

### P1-12 本地课程库与课程级撤销（M，依赖 P0-2）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-12a | 课程库索引：最近打开、标题、标签、文件夹、回收站/备份；完全本地 | `data/` | 索引模块 |
| P1-12b | 课程级撤销：`undo_stack` 支持事务/组合命令，一次生成或一次批量修改作为一个撤销单元 | `core/undo_stack.py` | 事务接口 |
| P1-12c | 与 `enable_undo` 配置一致；保存前不破坏现有画布撤销 | `core/undo_stack.py`、`ui/` | 回归验证 |
| P1-12d | UI 与 i18n；单测与 qt 测试 | `ui/`、`locale/*.json` | 面板与测试 |

验收：课程可按标签/文件夹筛选；生成与批量修改可整体撤销；画布撤销行为不回归。

### P1-13 课程包导出（M，依赖 P0-2、P0-3）

| 子任务 | 内容 | 位置 | 产出 |
| :--- | :--- | :--- | :--- |
| P1-13a | ZIP 导出：`lesson` JSON、Notebook、图表与画板快照、知识库引用清单 | `core/lesson_exporter.py` | 导出器 |
| P1-13b | 离线 HTML / 讲义：内联 KaTeX / 图表等资源，不依赖外网 CDN | `core/lesson_exporter.py`、`resources/` | 渲染与内联 |
| P1-13c | 测试：导出内容清单、离线打开、无外链 | `mathlab/tests/unit/` | 测试文件 |

验收：导出包可离线打开；包含 `lesson` JSON 与引用清单；不包含真实密钥。

## 4. P2：扩展生态与可选能力

| 编号 | 内容 | 前置评估/约束 |
| :--- | :--- | :--- |
| P2-1 | 联网搜索槽位与结果格式标准化 | 默认关闭，配置在偏好设置 |
| P2-2 | 网页抓取 `web_fetch` + URL guard | 拒绝内网/本地/元数据地址、协议限制、重定向校验；默认关闭；测试覆盖绕过路径 |
| P2-3 | `deep-research` / `fact-check` 技能接入 | 仅在启用检索时启用；回答必须附来源 |
| P2-4 | TTS 讲解（`tts` 槽位） | 密钥存储遵守 §8.3 |
| P2-5 | PPTX 导出 | 先做许可评估：不得直接并入 `mathml2omml`（LGPL），需独立进程/可选组件或其他许可方案 |
| P2-6 | PPTX 导入 | 低优先级 |
| P2-7 | 轻量 GIF/视频导出 | 复用 Animation Studio + 可选外部 ffmpeg，不搬 Chromium 渲染服务 |
| P2-8 | `html_widget` 兜底场景 | 静态校验（禁外链/危险 API）+ 沙箱隔离 + 资源内联；默认禁用 |
| P2-9 | 个人技能构建（`build-personal-skill`）与更多教学风格技能 | 复用 P0-5 技能包机制 |

## 5. 依赖关系与执行顺序

关键路径：
1. P0-1（Function Calling 闭环）与 P0-2（`lesson` schema）先行。
2. P0-4、P0-5、P0-6 可与 P0-1 并行。
3. P0-3（课堂生成器）依赖 P0-1、P0-2；完成后解锁 P1-7、P1-8、P1-9、P1-13。
4. P1-10 独立，可全程并行。
5. P1-11 依赖 P0-5、P1-7、P0-1，安排在 P1 后段。
6. P1-12 只依赖 P0-2，可与 P1-7 之后的任一阶段并行。
7. P2 全部在对应 P0/P1 能力稳定后评估。

并行线：
- 线 A（AI 工具与生成）：P0-1、P0-3、P1-7、P1-8、P1-9。
- 线 B（学习闭环）：P0-4、P1-11。
- 线 C（知识库）：P1-10、P2-1 至 P2-3。
- 线 D（平台支撑）：P0-2、P0-5、P0-6、P1-12、P1-13、P2-4 至 P2-7。
