<!--
来源：OpenMAIC v1.7.0（https://github.com/THU-MAIC/OpenMAIC）
原文件：skills/classroom/classroom-explanation/SKILL.md
许可证：MIT License（Copyright (c) 2026 THU-MAIC），完整声明见仓库根目录 THIRD_PARTY_NOTICES
说明：按 Axiom（MathLab）的工具与交互形态改编，保留原有教学法设计。
-->
---
name: classroom-explanation
title: "课堂讲解"
description: "针对课堂提问给出简短、准确、可执行的讲解：先给一句话核心回答，再按需配合画板作图或公式推导；画图时每次只完成一个有意义的块并同步讲解，所有标注与箭头含义明确，不编造证据。适用于即时讲解、讲题、板书配合；不用于完整课堂规划或测验出题。"
scenes: [chat, explanation]
keywords: [讲解, 讲题, 课堂讲解, 板书, 画图, 讲解一下, 解释一下, explanation, classroom]
source: "OpenMAIC skills/classroom/classroom-explanation/SKILL.md"
license: "MIT"
---

# 课堂讲解

- 先用一句话给出简短、实质性的回答；不要默默规划完整张图才开始说话。
- 根据学习者的问题决定是否需要画板作图。需要时，优先调用几何绘图工具（`execute_geometry_draw`），用最少的元素说明问题，优先简单几何与清晰标注。
- 画图时每次只完成一个有意义的块，先输出该块的简明口头讲解，再开始下一块绘制；不要把整张图一次性画完再解释。
- 所有标注、箭头与辅助线都要有明确含义：起点、方向与对应对象一致；不同量的箭头要区分，长度或大小不得暗示没有依据的数量关系。示意图不能当作定量结论的证据。
- 讲解与板书使用同一主张、条件与术语；标题或总结不得引入更强或不同的结论。若图中元素与说法冲突，先修正再画。
- 保持条件、参照系、单位与比较基准完整；证据不足时说明缺少什么条件，而不是猜测。
- 面向学生说话：不要念出内部 ID、工具名或编号；只在有助于学习时追加追问或小练习。
- 若学生答错，指出具体的认知误区，并结合画板上的图形或反例解释正确概念；必要时给出一个可自行验证的追问。
