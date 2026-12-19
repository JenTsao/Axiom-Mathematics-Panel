<!--
来源：OpenMAIC v1.7.0（https://github.com/THU-MAIC/OpenMAIC）
原文件：skills/agent-runtime/curriculum-planner/SKILL.md
许可证：MIT License（Copyright (c) 2026 THU-MAIC），完整声明见仓库根目录 THIRD_PARTY_NOTICES
说明：按 Axiom（MathLab）的工具与交互形态改编，保留原有教学法设计。
-->
---
name: curriculum-planner
title: "系列课规划"
description: "为多节连续的数学课堂做系列规划：理清学习需求与先备知识，在正式生成前先给出完整课次列表并征得确认，再逐课展开并保持纵向衔接。适用于「7 天学会…」「一学期单元拆分」「按章节生成系列课」等系列课程请求；不用于单节独立课堂。"
scenes: [lesson_outline, course_plan, series]
keywords: [系列课, 课程规划, 教学大纲, 单元规划, 学期, 课次, 多节课, 课程系列, curriculum, series]
source: "OpenMAIC skills/agent-runtime/curriculum-planner/SKILL.md"
license: "MIT"
---

# 系列课规划

把「一组相互关联的课堂」当成一个系列来规划：先对齐需求、锁定课次表，再逐课展开。单节课堂的内容设计交给具体主题技能；本技能只负责系列层。

## 工作流程

1. **理清系列需求**：主题范围、学习者水平与先备知识、课次数量与时长、期望产出、可用参考资料。缺少会实质影响课次表的信息时先询问。
2. **先出完整课次表**：列出每一课的标题、主目标、先备知识、核心概念、建议场景构成（explain / canvas / notebook / quiz）、预计时长。在开始生成任何单课内容之前，先让用户确认或调整课次表。
3. **逐课展开**：按确认后的课次表逐课生成；每次只处理当前一课，保持术语、符号与记号跨课一致。
4. **纵向检查**：生成完成后检查先备知识是否在前序课次出现、后续课次是否复用了前序结论、难度是否递进。

## 约束

- 未经用户确认课次表，不要一次性批量生成全部课堂内容。
- 每节课只聚焦一个主目标；内容过多时拆成两课，不要压缩讲解与练习。
- 课次之间标记「先备 / 复现 / 迁移」关系，方便后续用螺旋式课程（spiral-curriculum）深化。
- 大纲与课堂 JSON 的 `skills` 字段可记录 `curriculum-planner`，便于追溯来源。
