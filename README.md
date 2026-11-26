# InkScript 墨剧工坊

**InkScript 墨剧工坊**是一款面向编剧的对话式短剧创作桌面 Agent：把立项、选型、分集大纲、正文写作、对标拆解与修复换皮、质量自检、热点资讯学习收进一个本地优先的工作台。数据存在你自己的磁盘上，模型用你自己的 API Key。

An open-source desktop AI agent for short-drama screenwriting — conversational creation workbench, local-first, with a knowledge base, expert presets, a skills system and industry-news learning. Built with Electron + Fastify + SQLite + React.

## 产品定位

- **给谁用**：短剧编剧、编剧组长、工作室主创，以及想把短剧创作流程工具化的个人与小团队。
- **解决什么**：想法到成稿之间环节多、口径散、质量靠人肉盯。InkScript 用「模式预设 + Skills 方法论 + 红线自检」把流程固定下来，让每一集都按同一套可复核的标准生产。
- **本地优先**：项目、知识库、会话与凭证都在本地；除你配置的模型 API 与新闻采集外，不依赖任何云端服务。

## 核心功能

- **对话创作工作台** — 一体化侧边栏 + 居中内容区 + 悬浮输入框；多模式会话（自动创作 / 手动立项 / 对标复刻 / 原型迭代 / 海外创作），流式生成、阶段交付、文档直出（docx / Markdown）。
- **知识库** — Markdown Vault 式管理，支持 Word / PDF / Excel / Markdown / TXT 导入并自动转换，创作时按需检索命中，长短期记忆分层（索引常驻、卡片按需读取）。
- **专家预设（专家板块）** — 6 个内置模式预设（复刻、迭代、国内自动、国内手动、海外自动、海外手动），每个预设内置角色、目标、工作流、输出规范与约束；可在设置中切换默认预设，也可扩展自己的预设。
- **风格 Skills（风格板块）** — 17 个内置技能（创作引擎、类型识别、选型防雷同、分集大纲、单集写作、红线检查、连贯性核验、本地化等），按阶段自动装配；支持导入 / 创建 / 启停自定义 Skill，导入自动按名称与内容哈希去重。
- **新闻学习** — 聚合公开搜索与已登录平台的短剧热点与行业资讯，自动拆解爆款机制并沉淀为知识；带标题归一化 + 模糊去重、跨次增量过滤，刷新出来的是新内容而不是老面孔。
- **运行监控** — 会话、任务队列、模型用量与运行记录可视化，工具调用全程留痕（审计日志）。
- **模型接入** — OpenAI 兼容 API（DeepSeek、OpenAI 及各类中转），凭证加密保存在本地，支持连通性测试与多模型切换。
- **本地工具** — 文件读写、Shell、Web 搜索、天气、时间等，关键操作受执行策略约束。
- **远程客户端模式** — 一台主机运行后端，局域网内其他设备以客户端方式连接同一工作区。

## 技术架构

```text
Electron Main（electron/）
  ├─ 启动本地 Fastify 后端、创建沙箱 BrowserWindow、preload IPC 代理 API
  ├─ web-learning：隐藏窗口公开搜索 + Edge 调试会话复用平台登录态做新闻采集
  └─ tool-runtime：本地工具执行与策略控制
Fastify Backend（server/）
  ├─ SQLite（better-sqlite3）：会话、消息、预设、Skills 登记、任务队列、审计
  ├─ preset-service：预设种子校验、默认预设唯一性、列表缓存
  ├─ skill-registry / skill-metadata：技能元数据解析、注册表缓存、导入去重
  └─ agent-router / creation-workflow：消息路由、Skills 装配、创作阶段状态机
React Renderer（renderer/）
  └─ 工作台、知识库、专家、风格、新闻、监控、设置
```

## 快速开始

环境：Node.js 20+（推荐 22/24），Windows 10/11 或 macOS。

```bash
git clone https://github.com/make403/inkscript-agent.git
cd inkscript-agent
npm install
npm run dev          # 开发模式（Vite 渲染层 + Electron）
npm run build        # 构建渲染层
npm test             # 后端与工具单元测试（node --test）
npm run package:win  # 打包 Windows 安装包（electron-builder）
```

首次启动会自动创建数据目录与 SQLite 数据库并写入种子数据。启动后先到「设置」里填模型 API（地址、Key、模型名）并做连通性测试，即可开始创作。详细步骤见 [使用手册](docs/USER_GUIDE.md)。

> Windows 上若 `npm install` 因原生模块编译失败（缺少 VS C++ 工具链），可先 `npm install --ignore-scripts`：better-sqlite3 自带预编译产物，不影响运行；Electron 的 dist 可用项目脚本或手动补齐。

## 目录结构

```text
electron/    主进程：窗口、IPC、新闻采集（web-learning）、工具运行时、文档导出
server/      Fastify 后端：数据库与迁移、预设服务、技能注册表、会话路由、工作流
renderer/    React 渲染层（src/App.jsx + styles.css）
presets/     专家预设种子（YAML：id、名称、阶段、提示词）
skills/      内置 Skills（每个技能一个目录：skill.yaml + SKILL.md + 可选 tools/templates）
scripts/     打包、校验与运维脚本
docs/        使用手册与开发文档
resources/   图标等打包资源
```

## Skills 体系说明

- 每个 Skill 是一个目录：`skill.yaml` 声明 id、名称、阶段（stage）、触发词、输入输出；`SKILL.md` 写方法论正文（用途、适用 / 不适用场景、执行步骤、输出规范、自检清单）。
- 核心技能 `script-generation-rules`（短剧创作引擎）按模块组织：核心原则、工作流模式、故事结构、题材打法、人物与世界、对白与声线、钩子与节奏、质量清单，另附虚构合成示例。
- 会话中 Agent 按当前模式的阶段自动装配 Skills；你也可以在「风格」页启停单个 Skill、导入 `.skills` / `.md` 文件或新建自定义 Skill（同名或同内容会自动跳过并告知）。
- 预设（专家）决定「用哪套流程」，Skills 决定「每一步怎么做」，两者分工见手册。

## v1.1 新特性（二轮重构）

- **新闻学习重构**：去重从「标题 + URL 精确匹配」升级为标题归一化（去来源后缀与括号标签）、URL 规范化（去跟踪参数）与标题相似度模糊去重（bigram Jaccard ≥ 0.82，保留评分高者），热点与洞察两组互斥；单轮上限显著提升（每平台 20 条、候选池 60、每站点 5 条、每组 30 条）；查询改并发池执行；新增 7 天已见过滤，刷新优先出新内容（可强制绕过）。
- **专家服务层**：预设种子加载做 schema 校验与去重，「设为默认」事务化保证恰好一个默认预设，列表走缓存；6 个预设提示词全部按「角色 / 目标 / 工作流 / 输出规范 / 约束」分层重写。
- **风格注册表**：技能元数据统一由解析器读取（frontmatter 优先），导入按归一化名称 + 内容哈希去重并回报跳过数，列表走目录签名缓存；主要风格类 Skill 正文补齐适用 / 不适用场景与可执行步骤。

## v1.2 新特性（记忆重构）

- **混合检索**：长期记忆从「靠提示词让模型自己翻 Markdown」升级为程序化检索——卡片分块建 SQLite FTS5 索引做 BM25 关键词检索，配置了 embedding 模型时再加一路向量语义检索，两路用 RRF 融合，再乘重要性、时间衰减（半衰）与访问热度权重，每轮对话自动注入最相关的 3–5 张卡；没有向量配置时自动降级纯关键词检索，不影响使用。Markdown 仍是唯一事实源，索引随时可重建。
- **程序化评分与去重**：保存记忆不再靠模型自觉——候选内容按五维规则打分（长期性 / 可复用 / 可执行 / 独特 / 完整）决定落卡、进待处理队列还是丢弃，含密钥等敏感内容直接拦截；落卡前用内容哈希 + 标题归一 + 相似度三重判重，重复的更新原卡，新决策推翻旧决策时旧卡被标记取代、不再参与检索，不留自相矛盾的记忆。
- **衰减与整合**：长期没人用、重要性又低的卡片会被自动降权，高度相似的卡片会被整合，Hot-Index 改由程序按分数自动重建——记忆库越用越干净，而不是越攒越乱。

## 欢迎贡献

**欢迎各位大佬进行优化、修改与二次开发！** 这个项目还很年轻，新闻采集的覆盖与去重、Skills 的方法论沉淀、UI 的打磨、跨平台适配，都有大量可以变好的地方。无论是提 Issue 报问题、给建议，还是直接提 PR 改代码、补 Skill、写文档，都非常欢迎。

- 贡献方式与规范见 [CONTRIBUTING.md](CONTRIBUTING.md)：fork → 建分支 → 本地 `npm run build && npm test` 全过 → 提 PR。
- 本项目以 MIT 协议开源，Fork 与二次开发请保留协议与版权声明即可。

## 已知事项

- `xlsx` 依赖锁定在 SheetJS 官方 CDN 的 tarball（该库已不在 npm 发布新版），`npm install` 需要能访问 cdn.sheetjs.com；离线环境请预先缓存该包。
- 新闻学习中各平台的登录态采集依赖本机 Edge 调试会话，未登录的平台只走公开搜索。
- 目标市场的专属合规规则（分级、平台细则）未内置：海外模式使用通用国际安全框架并会明确提示，上线前需当地人工复核。

## License

[MIT](LICENSE)
