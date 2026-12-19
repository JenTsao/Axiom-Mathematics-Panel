<!--
来源：OpenMAIC v1.7.0（https://github.com/THU-MAIC/OpenMAIC）
原文件：skills/agent-runtime/spiral-curriculum/SKILL.md
许可证：MIT License（Copyright (c) 2026 THU-MAIC），完整声明见仓库根目录 THIRD_PARTY_NOTICES
说明：按 Axiom（MathLab）的工具与交互形态改编，保留原有教学法设计。
-->
---
name: spiral-curriculum
title: "螺旋式课程设计"
description: "用布鲁纳螺旋式课程设计单元或系列课：选定少数核心概念作为概念脊柱，让同一概念在后续课堂以更高复杂度、更抽象或更远迁移距离反复重访并发生结构性升阶。适用于系列课、单元整体设计；不适用于单节独立课或仅按章节线性覆盖的课程。"
scenes: [course_plan, series, lesson_outline]
keywords: [螺旋, 概念脊柱, 升阶, 重访, 单元设计, 系列课, 螺旋式, spiral, 布鲁纳]
source: "OpenMAIC skills/agent-runtime/spiral-curriculum/SKILL.md"
license: "MIT"
---

# 螺旋式课程设计

设计一组系列课，让少数核心概念在整个系列中反复回来，并且每次都发生结构性升阶。最小设计对象是「概念脊柱 + 每个概念的遭遇史」，不是某一节课的目录。

## 方法

1. **选定概念脊柱**：3–5 个贯穿系列的核心概念，写清每个概念最终要到达的理解水平。
2. **规划每次遭遇**：为每个概念列出它在各课出现的位置，以及这一次相比上一次「升阶」在哪个维度：复杂度、抽象度、关系密度、表征转换、迁移距离或边界意识。
3. **升阶操作符**：每节课至少用一个明确操作符驱动重访，例如从数值例子到符号证明、从单一表征到多表征转换、从标准情境到开放建模。
4. **假螺旋检查**：每次都问「这一次比上一次多了什么？」若答案只是重复或复习，改为线性覆盖或压缩合并。

## 约束

- 单节独立课不使用本技能（改用 curriculum-planner 的单课规划）。
- 先向用户确认概念脊柱与遭计划，再逐课展开内容。
- 与 curriculum-planner 配合时，由本技能决定每课在螺旋中的位置与升阶目标。
