const { contextBridge, ipcRenderer, webUtils } = require("electron");

contextBridge.exposeInMainWorld("inkScript", {
  bootstrap: () => ipcRenderer.invoke("runtime:bootstrap"),
  connection: {
    get: () => ipcRenderer.invoke("connection:get"),
    test: (input) => ipcRenderer.invoke("connection:test", input),
    save: (input) => ipcRenderer.invoke("connection:save", input)
  },
  models: {
    list: () => ipcRenderer.invoke("models:list"),
    save: (provider) => ipcRenderer.invoke("models:save", provider),
    select: (providerId) => ipcRenderer.invoke("models:select", providerId),
    test: (provider) => ipcRenderer.invoke("models:test", provider)
  },
  knowledge: {
    chooseFiles: () => ipcRenderer.invoke("knowledge:chooseFiles"),
    chooseFolder: () => ipcRenderer.invoke("knowledge:chooseFolder")
  },
  files: {
    getPathForFile: (file) => webUtils.getPathForFile(file),
    openPath: (path) => ipcRenderer.invoke("files:openPath", path)
  },
  system: {
    info: () => ipcRenderer.invoke("system:info"),
    openDirectory: (kind) => ipcRenderer.invoke("system:openDirectory", kind),
    backupNow: () => ipcRenderer.invoke("system:backupNow"),
    exportDiagnostics: () => ipcRenderer.invoke("system:exportDiagnostics")
  },
  output: {
    saveMessage: (input) => ipcRenderer.invoke("output:saveMessage", input)
  },
  skills: {
    chooseFiles: () => ipcRenderer.invoke("skills:chooseFiles")
  },
  learning: {
    list: () => ipcRenderer.invoke("learning:list"),
    save: (connector) => ipcRenderer.invoke("learning:save", connector),
    run: (id, workspaceId) => ipcRenderer.invoke("learning:run", { id, workspaceId }),
    discover: (workspaceId) => ipcRenderer.invoke("learning:discover", workspaceId),
    openLogin: (platform) => ipcRenderer.invoke("learning:openLogin", platform),
    state: () => ipcRenderer.invoke("learning:state"),
    platforms: () => ipcRenderer.invoke("learning:platforms"),
    loginStatus: () => ipcRenderer.invoke("learning:loginStatus")
  },
  news: {
    list: () => ipcRenderer.invoke("news:list"),
    refresh: () => ipcRenderer.invoke("news:refresh")
  },
  request: (path, options = {}) =>
    ipcRenderer.invoke("api:request", {
      path,
      method: options.method || "GET",
      body: options.body
    })
});
