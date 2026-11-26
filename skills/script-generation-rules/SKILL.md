# 短剧创作引擎（ScriptCraft Engine）

面向竖屏短剧的完整创作方法论：从立项选型、故事结构、人物设定，到分集写作、
对白声口、钩子节奏与交付自检。本引擎是 InkScript 墨剧工坊的默认底层规则，
所有非复刻类剧本生产会话在开始前先读本文件，再按任务加载对应模块。

## 模块地图

| 模块 | 文件 | 什么时候读 |
|---|---|---|
| 核心原则与生产口径 | `modules/core-principles.md` | 每次生产前必读：硬性参数、流程与判定标准 |
| 工作模式与流程 | `modules/workflow-modes.md` | 判定当前任务属于生成 / 拆解 / 修改 / 反哺 / 复盘哪种模式时 |
| 故事结构设计 | `modules/story-structure.md` | 搭主线、排转折、做大纲时 |
| 类型打法手册 | `modules/genre-playbook.md` | 选定题材类型后，取该类型的爽点与避雷口径 |
| 人物与世界设定 | `modules/character-and-world.md` | 写人设卡、关系网与背景设定时 |
| 对白与声口 | `modules/dialogue-and-voice.md` | 写分集对白、区分人物语言时 |
| 钩子、节奏与情绪强度 | `modules/hooks-and-rhythm.md` | 排集末钩子、付费卡点与情绪曲线时 |
| 质量自检与合规红线 | `modules/quality-checklist.md` | 每阶段交付前逐项自检时 |

## 配套资产

- `templates/`：选型卡、设定卡、大纲、分集、自检等空白模板。
- `tools/`：连续性、付费点、声口、场景等维度的扫描与校验脚本（Python）。
- `examples/`：全新合成的教学示例（一集样稿 + 一份结构拆解示范），仅用于理解格式与口径，
  不构成任何真实作品的拆解。

## 使用顺序

1. 先判定模式与题材（workflow-modes、genre-playbook）。
2. 用 core-principles 的口径锁定集数、时长、付费点等硬参数。
3. 按结构 → 人物 → 大纲 → 分集的顺序生产，每阶段对照 quality-checklist 自检后再交付。
