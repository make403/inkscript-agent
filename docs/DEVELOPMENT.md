# InkScript 墨剧工坊 · 开发指南

## 技术栈

Electron（主进程）· Fastify 5（本地后端）· better-sqlite3 · React 19 + Vite · electron-builder

## 目录结构

```text
electron/   主进程：窗口、IPC、工具运行时、文档导出、网络学习
server/     Fastify 后端：路由、Agent 路由、数据库与迁移、知识/记忆/训练服务（含 *.test.mjs）
renderer/   React 渲染层（src/App.jsx、src/styles.css）
skills/     内置 Skills（方法论公开版）
presets/    模式预设（YAML）
scripts/    打包与维护脚本
resources/  图标等资源（node.exe 等二进制不进版本库，见 .gitignore）
```

## 常用命令

```bash
npm run dev          # 并行启动 Vite 与 Electron
npm run build        # 构建渲染层到 renderer/dist
npm test             # node --test server/**/*.test.mjs
npm run package:dir  # 生成未打包目录
npm run package:win  # Windows 安装包
```

## 环境变量

| 变量 | 用途 |
|---|---|
| `INKSCRIPT_DATA_DIR` | 覆盖默认数据目录 |
| `INKSCRIPT_USER_DATA_DIR` | 覆盖 Electron userData |
| `INKSCRIPT_TOKEN` | 主进程注入后端的本地访问令牌（自动生成，一般无需手填） |
| `INKSCRIPT_ALLOW_INSECURE_TLS` | =1 时允许自签证书的模型接口（仅调试） |

## UI 设计系统

白色简洁体系，令牌定义在 `renderer/src/styles.css` 的 `:root`：
主面 `#ffffff`、次面 `#f7f7f5`、文字 `#1a1d1a`、描边 `#e5e6e3`，
单一强调色 `--accent:#2563eb`，选中态 `--selected-bg:#dbeafe` + `--selected-border:#a9cdfb`。
禁止硬偏移阴影、clip-path 裁剪与多色撞色；新组件只使用令牌变量。

## 路线图（巨石文件拆分）

`renderer/src/App.jsx`、`renderer/src/styles.css`、`electron/main.mjs` 仍为大文件。
后续拆分建议：App.jsx 按视图（chat/knowledge/experts/news/monitor/settings）拆组件，
styles.css 按层（tokens/base/layout/components/themes）拆分并以构建合并，
main.mjs 按职责拆分 IPC、工具运行时与交付流水线。拆分时保持类名与 IPC 协议不变。
