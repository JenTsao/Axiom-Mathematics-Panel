<!--
来源：OpenMAIC v1.7.0（https://github.com/THU-MAIC/OpenMAIC）
原文件：skills/agent-runtime/predict-observe-explain/SKILL.md
许可证：MIT License（Copyright (c) 2026 THU-MAIC），完整声明见仓库根目录 THIRD_PARTY_NOTICES
说明：按 Axiom（MathLab）的工具与交互形态改编，保留原有教学法设计。
-->
---
name: predict-observe-explain
title: "探究课（预测—观察—解释）"
description: "围绕可观察现象或数据设计预测—观察—解释（POE）探究课：学习者先写下预测与理由，再观察记录证据，最后用证据保留、修正或重建解释。适用于函数图像、几何变换、数值实验等探究任务；不用于无观察证据的直接讲授或答案揭示。"
scenes: [lesson_scene, lesson_outline, inquiry]
keywords: [探究, 预测, 观察, 解释, 实验, 猜想, 验证, 现象, POE, predict, observe, explain]
source: "OpenMAIC skills/agent-runtime/predict-observe-explain/SKILL.md"
license: "MIT"
---

# 探究课（预测—观察—解释）

围绕一个有明确条件、可观察的问题组织整课。学习者先留下预测与理由，再观察现象或材料，最后用具体证据说明自己保留、细化或修订了什么解释。

## 三个环节

1. **预测（Predict）**：在观察之前，请学习者写下预测与至少一条理由，并明确预测的对象与条件。预测正确也能完成探究，不为制造惊讶而强行推翻学习者的想法。
2. **观察（Observe）**：展示现象、图像、数据或运行结果。只提供可实际观察到的证据，不编造实验数据；引导学习者记录关键数值、趋势或反例。
3. **解释（Explain）**：请学习者用观察到的具体证据说明：原有解释保留、细化还是修正？哪条证据支持这一判断？仍有哪种解释无法区分？

## 设计检查

- 在场景计划中写清：哪些条件保持不变、哪些条件改变、观察材料从哪里来。
- 先教必要的术语、操作与安全知识；将要探究的结果与解释留到学习者完成相应行动之后。
- 预测与反馈之间必须插入实际观察与记录，不能退化成「先答题再看标准答案」。
- 材料不足以检验问题时，缩小问题或补齐材料，不由 AI 编造一次「实验」。
- 需要时参考 `references/poe-template.md` 组织页面提示。
