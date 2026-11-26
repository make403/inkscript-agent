# Runtime Resources

正式打包时，将目标平台的 Node.js 运行时放入：

```text
resources/node/node.exe
```

Electron Main 会优先使用内置 Node 启动本地后端，避免 SQLite 原生模块与 Electron ABI 不一致。

开发环境不要求该文件，Electron Main 会使用当前 npm 启动所用的 Node。

