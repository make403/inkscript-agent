import { useEffect, useMemo, useRef, useState } from "react";

/*
 * 渲染层只做界面状态和 IPC 调用。数据库、模型请求、Skill 读取都在主进程或后端完成，
 * 这样接入远程主机时不需要给 renderer 开放 Node 权限。
 */
const navigation = [
  ["chat", "对话"],
  ["knowledge", "知识库"],
  ["skills", "Skills"],
  ["runs", "运行记录"]
];

const navIcons = {
  chat: "chat",
  knowledge: "knowledge",
  presets: "preset",
  skills: "skills",
  learning: "news",
  monitor: "runs"
};

const globalNavigation = [
  ["chat", "工作台", "01", "执行现场"],
  ["knowledge", "知识库", "02", "第二大脑"],
  ["presets", "专家", "03", "调用阵容"],
  ["skills", "风格", "04", "输出声线"],
  ["learning", "新闻", "05", "热点短剧"],
  ["monitor", "监控", "06", "用量轨迹"]
];

const creationWorkflowStages = [
  ["requirements", "需求访谈"],
  ["selection", "选型与防雷同"],
  ["setup", "设定卡"],
  ["story_engine", "故事引擎"],
  ["outline", "分集大纲"],
  ["episodes", "剧本创作"],
  ["review", "审核与自检"],
  ["rewrite", "定向重写"],
  ["complete", "完成"]
];

const formCreationWorkflowStages = creationWorkflowStages.map(([id, name]) => (
  id === "requirements" ? [id, "表单参数"] : [id, name]
));

const benchmarkWorkflowStages = [
  ["source", "复刻导入"],
  ["analysis", "机制拆解"],
  ["differentiation", "差异锚点"],
  ["reskin_plan", "换皮方案"],
  ["outline", "新大纲"],
  ["episodes", "新剧本"],
  ["review", "骨架校验"],
  ["complete", "完成"]
];

const iterationWorkflowStages = [
  ["source", "原型导入"],
  ["checkup", "爆款体检卡"],
  ["plan", "迭代方案"],
  ["draft", "卡段迭代稿"],
  ["conservation", "守恒对账"],
  ["review", "过审复核"],
  ["complete", "迭代完成"]
];

const providerPresets = {
  deepseek: {
    id: "deepseek",
    name: "DeepSeek",
    baseUrl: "https://api.deepseek.com",
    model: "deepseek-chat",
    contextWindow: 1000000,
    maxOutputTokens: 32768,
    allowInsecureTls: false
  },
  minimax: {
    id: "minimax",
    name: "MiniMax",
    baseUrl: "https://api.minimax.chat",
    model: "MiniMax-Text-01",
    contextWindow: 1000000,
    maxOutputTokens: 32768,
    allowInsecureTls: false
  },
  custom: {
    id: "custom",
    name: "自定义兼容接口",
    baseUrl: "https://example.com/v1",
    model: "model-name",
    contextWindow: 128000,
    maxOutputTokens: 16384,
    allowInsecureTls: false
  }
};

function api(path, options = {}) {
  if (!window.inkScript) throw new Error("Desktop bridge unavailable");
  return window.inkScript.request(path, options);
}

function Icon({ name }) {
  const paths = {
    chat: <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />,
    skills: <path d="m12 3 2.1 4.3L19 8l-3.5 3.4.8 4.8L12 14l-4.3 2.2.8-4.8L5 8l4.9-.7z" />,
    knowledge: <><ellipse cx="12" cy="5" rx="9" ry="3" /><path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5" /><path d="M3 12c0 1.7 4 3 9 3s9-1.3 9-3" /></>,
    models: <><path d="M12 2v4" /><path d="M12 18v4" /><path d="M4.9 4.9l2.8 2.8" /><path d="M16.3 16.3l2.8 2.8" /><circle cx="12" cy="12" r="4" /></>,
    runs: <path d="M3 12h4l3-8 4 16 3-8h4" />,
    plus: <><path d="M12 5v14" /><path d="M5 12h14" /></>,
    send: <><path d="m22 2-7 20-4-9-9-4z" /><path d="M22 2 11 13" /></>,
    info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5" /><path d="M12 8h.01" /></>,
    archive: <><path d="M21 8v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8" /><path d="M1 3h22v5H1z" /><path d="M10 12h4" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    workspace: <><path d="M3 7h5l2 2h11v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M3 7V5a2 2 0 0 1 2-2h4l2 2" /></>,
    pin: <><path d="m15 4 5 5-3 1-3 3-1 4-2-2-4 4-2-2 4-4-2-2 4-1 3-3z" /></>,
    close: <><path d="M18 6 6 18" /><path d="m6 6 12 12" /></>,
    preset: <><path d="M4 7h16" /><path d="M7 12h10" /><path d="M10 17h4" /></>,
    news: <><path d="M4 5h13v14H6a2 2 0 0 1-2-2z" /><path d="M17 8h2a1 1 0 0 1 1 1v9a2 2 0 0 1-2 2" /><path d="M7 9h6" /><path d="M7 13h6" /></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6" /></>,
    settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.86l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 .6 1.7 1.7 0 0 0-.4 1v.1a2 2 0 1 1-4 0v-.1A1.7 1.7 0 0 0 8.5 19.4a1.7 1.7 0 0 0-1.86.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-.6-1 1.7 1.7 0 0 0-1-.4h-.1a2 2 0 1 1 0-4H3A1.7 1.7 0 0 0 4.6 8a1.7 1.7 0 0 0-.34-1.86l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-.6 1.7 1.7 0 0 0 .4-1v-.1a2 2 0 1 1 4 0V3a1.7 1.7 0 0 0 1.1 1.6 1.7 1.7 0 0 0 1.86-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.7 1.7 0 0 0 19.4 9c.13.38.38.72.7 1 .3.27.66.4 1.1.4h.1a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.6 1.1z" /></>
  };
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

export default function App() {
  const [view, setView] = useState(
    () => new URLSearchParams(window.location.search).get("view") || "chat"
  );
  const [runtime, setRuntime] = useState(null);
  const [presets, setPresets] = useState([]);
  const [workspaces, setWorkspaces] = useState([]);
  const [currentWorkspaceId, setCurrentWorkspaceId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [conversationQuery, setConversationQuery] = useState("");
  const [activeId, setActiveId] = useState(null);
  const [activeConversation, setActiveConversation] = useState(null);
  const [skills, setSkills] = useState([]);
  const [knowledge, setKnowledge] = useState([]);
  const [audit, setAudit] = useState([]);
  const [models, setModels] = useState({ current: null, providers: [] });
  const [input, setInput] = useState("");
  const [attachments, setAttachments] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [conversationMenu, setConversationMenu] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState("presets");
  const [defaultPresetId, setDefaultPresetId] = useState("creation-mode");
  const [contextOpen, setContextOpen] = useState(true);
  const messageEnd = useRef(null);

  const activePreset = useMemo(
    () => presets.find((preset) => preset.id === activeConversation?.preset_id),
    [presets, activeConversation?.preset_id]
  );

  const currentModel = useMemo(
    () => models.providers.find((provider) => provider.id === models.current),
    [models]
  );

  const loadBase = async () => {
    const runtimeData = await window.inkScript.bootstrap();
    setRuntime(runtimeData);
    if (
      runtimeData.connection?.mode === "client"
      && runtimeData.connection?.connectionError
    ) {
      setError(`主机连接失败：${runtimeData.connection.connectionError}`);
      setSettingsTab("connection");
      return [];
    }

    const [presetData, workspaceData, skillData, knowledgeData, auditData, modelData] =
      await Promise.all([
        api("/api/presets"),
        api("/api/workspaces"),
        api("/api/skills"),
        api("/api/knowledge"),
        api("/api/audit"),
        window.inkScript.models.list()
      ]);
    const workspaceId = currentWorkspaceId
      || workspaceData.find((item) => item.id === "WS-DEFAULT")?.id
      || workspaceData[0]?.id
      || "WS-DEFAULT";
    const conversationData = await api(`/api/conversations?workspaceId=${encodeURIComponent(workspaceId)}`);
    setPresets(presetData);
    setDefaultPresetId(presetData.find((item) => item.default_enabled)?.id || "creation-mode");
    setWorkspaces(workspaceData);
    setCurrentWorkspaceId(workspaceId);
    setConversations(conversationData);
    setSkills(skillData);
    setKnowledge(knowledgeData);
    setAudit(auditData);
    setModels(modelData);
    setError("");
    return conversationData;
  };

  const loadConversation = async (id) => {
    if (!id) return;
    const conversation = await api(`/api/conversations/${id}`);
    setActiveConversation(conversation);
    setActiveId(id);
    return conversation;
  };

  useEffect(() => {
    loadBase()
      .then(async (items) => {
        if (items.length) return loadConversation(items[0].id);
        const preset = await api("/api/presets");
        const defaultPreset = preset.find((item) => item.default_enabled) || preset[0];
        if (defaultPreset) {
          const created = await api("/api/conversations", {
            method: "POST",
            body: { presetId: defaultPreset.id }
          });
          await loadBase();
          await loadConversation(created.id);
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (
      runtime?.connection?.mode !== "client"
      || !runtime?.connection?.connectionError
    ) {
      return undefined;
    }

    let cancelled = false;
    const retry = async () => {
      if (cancelled) return;
      try {
        const items = await loadBase();
        if (!cancelled && items.length && !activeId) {
          await loadConversation(items[0].id);
        }
      } catch (retryError) {
        if (!cancelled) setError(`主机连接失败，正在自动重连：${retryError.message}`);
      }
    };
    const timer = window.setInterval(retry, 5000);
    retry();
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [runtime?.connection?.mode, runtime?.connection?.connectionError]);

  useEffect(() => {
    if (!conversationMenu) return;
    const close = () => setConversationMenu(null);
    const escape = (event) => {
      if (event.key === "Escape") close();
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [conversationMenu]);

  useEffect(() => {
    const lastMessage = activeConversation?.messages?.at(-1);
    let hasForm = false;
    try {
      hasForm = Boolean(JSON.parse(lastMessage?.metadata_json || "{}").formSpec);
    } catch {
      hasForm = false;
    }
    if (hasForm) {
      document.querySelector(".creation-parameter-form")?.scrollIntoView({
        behavior: "smooth",
        block: "start"
      });
    } else {
      messageEnd.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [activeConversation?.messages?.length]);

  const refreshSideData = async () => {
    const params = new URLSearchParams();
    if (currentWorkspaceId) params.set("workspaceId", currentWorkspaceId);
    if (conversationQuery.trim()) params.set("q", conversationQuery.trim());
    const [conversationData, skillData, auditData] = await Promise.all([
      api(`/api/conversations?${params.toString()}`),
      api("/api/skills"),
      api("/api/audit")
    ]);
    setConversations(conversationData);
    setSkills(skillData);
    setAudit(auditData);
  };

  const setDefaultPreset = async (presetId) => {
    const previous = defaultPresetId;
    setDefaultPresetId(presetId);
    try {
      const presetData = await api(`/api/presets/${encodeURIComponent(presetId)}/default`, {
        method: "PATCH"
      });
      setPresets(presetData);
      setDefaultPresetId(presetData.find((item) => item.default_enabled)?.id || presetId);
    } catch (error) {
      setDefaultPresetId(previous);
      throw error;
    }
  };

  const switchConversationPreset = async (presetId) => {
    const previousConversation = activeConversation;
    if (activeConversation) {
      setActiveConversation({ ...activeConversation, preset_id: presetId });
    }
    try {
      await setDefaultPreset(presetId);
      if (activeId) {
        const updated = await api(`/api/conversations/${activeId}/preset`, {
          method: "PATCH",
          body: { presetId }
        });
        setActiveConversation((current) => ({
          ...(current || {}),
          ...updated,
          messages: current?.messages || []
        }));
        await refreshSideData();
      }
    } catch (error) {
      if (previousConversation) setActiveConversation(previousConversation);
      setError(error.message);
    }
  };

  const newConversation = async (presetId) => {
    setBusy(true);
    setError("");
    try {
      const created = await api("/api/conversations", {
        method: "POST",
        body: {
          presetId: presetId || defaultPresetId,
          workspaceId: currentWorkspaceId || "WS-DEFAULT"
        }
      });
      await refreshSideData();
      await loadConversation(created.id);
      setView("chat");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const switchWorkspace = async (workspaceId) => {
    setCurrentWorkspaceId(workspaceId);
    setActiveConversation(null);
    setActiveId(null);
    const params = new URLSearchParams({ workspaceId });
    if (conversationQuery.trim()) params.set("q", conversationQuery.trim());
    const items = await api(`/api/conversations?${params.toString()}`);
    setConversations(items);
    if (items[0]) await loadConversation(items[0].id);
  };

  const chooseWorkspaceFolder = async () => {
    if (runtime?.connection?.mode === "client") {
      setError("远程连接模式使用主机上的共享工作区，不能选择本机文件夹。");
      return;
    }
    const localPath = await window.inkScript.knowledge.chooseFolder();
    if (!localPath) return;
    const created = await api("/api/workspaces", {
      method: "POST",
      body: { path: localPath }
    });
    const workspaceData = await api("/api/workspaces");
    setWorkspaces(workspaceData);
    await switchWorkspace(created.id);
  };

  const searchConversations = async (value) => {
    setConversationQuery(value);
    const params = new URLSearchParams();
    if (currentWorkspaceId) params.set("workspaceId", currentWorkspaceId);
    if (value.trim()) params.set("q", value.trim());
    setConversations(await api(`/api/conversations?${params.toString()}`));
  };

  const archiveConversation = async (conversationId) => {
    await api(`/api/conversations/${conversationId}`, {
      method: "PATCH",
      body: { archived: true }
    });
    const items = await api(`/api/conversations?workspaceId=${encodeURIComponent(currentWorkspaceId)}`);
    setConversations(items);
    if (activeId === conversationId) {
      setActiveConversation(null);
      setActiveId(null);
      if (items[0]) await loadConversation(items[0].id);
    }
  };

  const pinConversation = async (conversation, pinned) => {
    await api(`/api/conversations/${conversation.id}`, {
      method: "PATCH",
      body: { pinned }
    });
    await refreshSideData();
  };

  const copyConversation = async (conversation) => {
    try {
      await api(`/api/conversations/${conversation.id}/copy`, { method: "POST" });
      setError("");
      setNotice(`已复制会话「${conversation.title}」，可在其他客户机会话列表空白处右键粘贴。`);
    } catch (copyError) {
      setError(copyError.message);
    }
  };

  const renameConversation = async (conversation) => {
    const title = window.prompt("重命名会话", conversation.title);
    if (title == null || !title.trim()) return;
    try {
      await api(`/api/conversations/${conversation.id}`, {
        method: "PATCH",
        body: { title: title.trim() }
      });
      await refreshSideData();
      if (activeId === conversation.id) {
        setActiveConversation((current) => current ? { ...current, title: title.trim() } : current);
      }
    } catch (renameError) {
      setError(renameError.message);
    }
  };

  const deleteConversation = async (conversation) => {
    if (!window.confirm(`确定删除会话「${conversation.title}」吗？此操作不可恢复。`)) return;
    try {
      await api(`/api/conversations/${conversation.id}`, { method: "DELETE" });
      const items = await api(`/api/conversations?workspaceId=${encodeURIComponent(currentWorkspaceId)}`);
      setConversations(items);
      if (activeId === conversation.id) {
        setActiveConversation(null);
        setActiveId(null);
        if (items[0]) await loadConversation(items[0].id);
      }
    } catch (deleteError) {
      setError(deleteError.message);
    }
  };

  const pasteConversation = async () => {
    try {
      const imported = await api("/api/conversations/paste", { method: "POST" });
      await refreshSideData();
      await loadConversation(imported.id);
      setError("");
      setNotice(`已从主机剪贴板粘贴会话「${imported.title}」。`);
    } catch (pasteError) {
      setError(pasteError.message);
    }
  };

  const openConversationMenu = (event, conversation = null) => {
    event.preventDefault();
    event.stopPropagation();
    setConversationMenu({
      x: Math.min(event.clientX, window.innerWidth - 180),
      y: Math.min(event.clientY, window.innerHeight - (conversation ? 250 : 70)),
      conversation
    });
  };

  const toggleKnowledgeMode = async () => {
    if (!activeConversation) return;
    const next = activeConversation.knowledge_mode === "clean" ? "knowledge" : "clean";
    await api(`/api/conversations/${activeConversation.id}`, {
      method: "PATCH",
      body: { knowledgeMode: next }
    });
    await loadConversation(activeConversation.id);
  };

  const sendMessage = async (override) => {
    // React 的 onClick 会传事件对象；sendMessage 只接受无参数或明确的字符串覆盖值。
    const content = String(typeof override === "string" ? override : input).trim();
    if (!content || !activeId || busy) return;
    if (typeof override !== "string") setInput("");
    setBusy(true);
    setError("");
    try {
      const updated = await api(`/api/conversations/${activeId}/messages`, {
        method: "POST",
        body: { content, filePaths: attachments.map((item) => item.path) }
      });
      setActiveConversation(updated);
      setAttachments([]);
      await refreshSideData();
    } catch (err) {
      setError(err.message);
      if (typeof override !== "string") setInput(content);
    } finally {
      setBusy(false);
    }
  };

  const toggleSkill = async (skill) => {
    try {
      await api(`/api/skills/${skill.id}`, {
        method: "PATCH",
        body: { enabled: !skill.enabled }
      });
      setSkills(await api("/api/skills"));
      setAudit(await api("/api/audit"));
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className={`app-shell ${view === "chat" ? "show-thread" : ""}`}>
      <aside className="sidebar">
        <div className="rail-brand">
          <strong>InkScript</strong>
          <span>墨剧工坊</span>
        </div>
        <nav className="rail-navigation">
          {globalNavigation.map(([id, label, , subtitle]) => (
            <button key={id} data-view={id} className={view === id ? "active" : ""} onClick={() => setView(id)}>
              <Icon name={navIcons[id] || "info"} />
              <span className="nav-label">
                <strong>{label}</strong>
                <small>{subtitle}</small>
              </span>
            </button>
          ))}
        </nav>

      {view === "chat" && <div className="sidebar-threads">
        <div className="workspace-row">
          <button
            className="workspace-switch"
            onClick={chooseWorkspaceFolder}
            disabled={runtime?.connection?.mode === "client"}
            title={runtime?.connection?.mode === "client" ? "远程模式使用主机共享工作区" : "选择本地文件夹作为工作区"}
          >
            <Icon name="workspace" />
            <span>
              <strong>{workspaces.find((item) => item.id === currentWorkspaceId)?.name || "选择工作区"}</strong>
              <small>{workspaces.find((item) => item.id === currentWorkspaceId)?.path || "点击选择本地电脑文件夹"}</small>
            </span>
          </button>
          <button
            className="square-button"
            onClick={chooseWorkspaceFolder}
            disabled={runtime?.connection?.mode === "client"}
            title={runtime?.connection?.mode === "client" ? "远程模式使用主机共享工作区" : "选择本地文件夹"}
          >
            <Icon name="plus" />
          </button>
        </div>

        <button className="new-thread-button" onClick={() => newConversation()} disabled={busy}>
          <Icon name="plus" />
          <span>新建对话</span>
          <kbd>⌘ N</kbd>
        </button>

        <label className="thread-search">
          <Icon name="search" />
          <input
            value={conversationQuery}
            onChange={(event) => searchConversations(event.target.value)}
            placeholder="搜索会话"
          />
        </label>

        <div
          className="thread-scroll"
          onContextMenu={(event) => {
            if (event.target === event.currentTarget || event.target.classList.contains("sidebar-empty")) {
              openConversationMenu(event, null);
            }
          }}
        >
          {conversations.map((conversation) => (
            <div
              key={conversation.id}
              className={`thread-tab ${activeId === conversation.id ? "active" : ""}`}
              onContextMenu={(event) => openConversationMenu(event, conversation)}
            >
              <button className="thread-open" onClick={() => loadConversation(conversation.id)}>
                <strong>{conversation.title}</strong>
                <span>{conversation.preset_name}</span>
              </button>
              <div className="thread-actions">
                <button
                  className={conversation.pinned_at ? "active" : ""}
                  onClick={() => pinConversation(conversation, !conversation.pinned_at)}
                  title={conversation.pinned_at ? "取消置顶" : "置顶"}
                >
                  <Icon name="pin" />
                </button>
                <button onClick={() => archiveConversation(conversation.id)} title="归档">
                  <Icon name="archive" />
                </button>
              </div>
            </div>
          ))}
          {conversations.length === 0 && <div className="sidebar-empty">没有匹配的会话</div>}
        </div>

        <div className="sidebar-preset-area">
          <label className="sidebar-preset-select">
            <Icon name="preset" />
            <span>
              <strong>Agent 预设</strong>
              <select
                value={activeConversation?.preset_id || defaultPresetId}
                onChange={(event) => switchConversationPreset(event.target.value)}
              >
                {presets.map((preset) => (
                  <option key={preset.id} value={preset.id}>{preset.name}</option>
                ))}
              </select>
            </span>
          </label>
        </div>
</div>}

        <div className="rail-footer">
          <button onClick={() => setSettingsOpen(true)}>
            <Icon name="settings" />
            <span>设置</span>
          </button>
        </div>
      </aside>

      {conversationMenu && (
        <div
          className="conversation-context-menu"
          style={{ left: conversationMenu.x, top: conversationMenu.y }}
          onMouseDown={(event) => event.stopPropagation()}
        >
          {conversationMenu.conversation ? (
            <>
              <button onClick={() => {
                pinConversation(conversationMenu.conversation, !conversationMenu.conversation.pinned_at);
                setConversationMenu(null);
              }}>
                {conversationMenu.conversation.pinned_at ? "取消置顶" : "置顶"}
              </button>
              <button onClick={() => {
                renameConversation(conversationMenu.conversation);
                setConversationMenu(null);
              }}>重命名</button>
              <button onClick={() => {
                copyConversation(conversationMenu.conversation);
                setConversationMenu(null);
              }}>复制</button>
              <button onClick={() => {
                archiveConversation(conversationMenu.conversation.id);
                setConversationMenu(null);
              }}>归档</button>
              <button className="danger" onClick={() => {
                deleteConversation(conversationMenu.conversation);
                setConversationMenu(null);
              }}>删除</button>
            </>
          ) : (
            <button onClick={() => {
              pasteConversation();
              setConversationMenu(null);
            }}>粘贴会话</button>
          )}
        </div>
      )}

      <main className="agent-main">
        <header className="agent-header">
          <div className="conversation-identity">
            <strong>
              {view === "chat" && (activeConversation?.title || "新对话")}
              {view === "knowledge" && "知识库"}
              {view === "presets" && "专家 / Agent 预设"}
              {view === "skills" && "风格 / Skills"}
              {view === "learning" && "新闻"}
              {view === "monitor" && "运行监控"}
            </strong>
            <span>{view === "chat" ? activePreset?.name || "创作模式" : "本地工作区"}</span>
          </div>
          <div className="header-actions">
            {view === "chat" && activeConversation && (
              <button className="knowledge-mode-button" onClick={toggleKnowledgeMode}>
                {activeConversation.knowledge_mode === "clean" ? "纯净模式" : "知识模式"}
              </button>
            )}
            <button
              className={`context-trigger ${contextOpen ? "active" : ""}`}
              onClick={() => setContextOpen(!contextOpen)}
              title="上下文"
            >
              <Icon name="info" />
            </button>
            <select
              className="model-select"
              value={models.current || ""}
              onChange={async (event) => {
                if (!event.target.value) return;
                const result = await window.inkScript.models.select(event.target.value);
                setModels((current) => ({ ...current, current: result.current }));
              }}
            >
              <option value="">选择模型</option>
              {models.providers.map((provider) => (
                <option key={provider.id} value={provider.id}>
                  {provider.name} · {provider.model}
                </option>
              ))}
            </select>
          </div>
        </header>

        {error && <div className="error-banner">{error}</div>}
        {notice && <div className="notice-banner">{notice}</div>}

        {view === "chat" && (
          <ChatView
            conversation={activeConversation}
            activePreset={activePreset}
            skills={skills}
            input={input}
            setInput={setInput}
            sendMessage={sendMessage}
            busy={busy}
            messageEnd={messageEnd}
            contextOpen={contextOpen}
            workspaceId={currentWorkspaceId}
            attachments={attachments}
            setAttachments={setAttachments}
            onOpenKnowledge={() => setView("knowledge")}
            onOpenPresets={() => {
              setSettingsTab("presets");
              setSettingsOpen(true);
            }}
          />
        )}
        {view === "knowledge" && <KnowledgeView workspaceId={currentWorkspaceId} />}
        {view === "presets" && (
          <PresetsView
            presets={presets}
            defaultPresetId={defaultPresetId}
            onSelect={setDefaultPreset}
            onStart={newConversation}
            onOpenSettings={() => {
              setSettingsTab("presets");
              setSettingsOpen(true);
            }}
          />
        )}
        {view === "skills" && <SkillsView skills={skills} onToggle={toggleSkill} onReload={loadBase} />}
        {view === "learning" && <NewsView />}
        {view === "monitor" && (
          <MonitorView
            conversation={activeConversation}
            models={models}
            skills={skills}
            logs={audit}
            onRefresh={activeId ? () => loadConversation(activeId) : null}
          />
        )}

        {settingsOpen && (
          <SettingsDialog
            initialTab={settingsTab}
            presets={presets}
            defaultPresetId={defaultPresetId}
            setDefaultPresetId={setDefaultPreset}
            models={models}
            setModels={setModels}
            skills={skills}
            onToggleSkill={toggleSkill}
            workspaceId={currentWorkspaceId}
            conversation={activeConversation}
            logs={audit}
            runtime={runtime}
            currentWorkspaceId={currentWorkspaceId}
            onStart={(presetId) => {
              setSettingsOpen(false);
              newConversation(presetId);
            }}
            onClose={() => setSettingsOpen(false)}
          />
        )}
      </main>
    </div>
  );
}

function ChatView({
  conversation,
  activePreset,
  skills,
  input,
  setInput,
  sendMessage,
  busy,
  messageEnd,
  contextOpen,
  workspaceId,
  attachments,
  setAttachments,
  onOpenKnowledge,
  onOpenPresets
}) {
  const messages = conversation?.messages || [];
  const isEmpty = messages.length <= 1;
  const lastAssistant = [...(conversation?.messages || [])].reverse().find((message) => message.role === "assistant");
  const selectedSkillIds = JSON.parse(lastAssistant?.skill_ids_json || "[]");
  const selectedSkills = skills.filter((skill) => selectedSkillIds.includes(skill.id));
  const persistentRequirements = useMemo(
    () => extractPersistentRequirements(messages),
    [messages]
  );
  const metadata = JSON.parse(lastAssistant?.metadata_json || "{}");
  const workflow = {
    stage: "requirements",
    ...parseJson(conversation?.workflow_json, {})
  };
  const activeWorkflowStages = activePreset?.id === "benchmark-mode"
    ? benchmarkWorkflowStages
    : activePreset?.id === "iteration-mode"
      ? iterationWorkflowStages
      : activePreset?.id?.startsWith("form-")
        ? formCreationWorkflowStages
        : creationWorkflowStages;
  const workflowIndex = activeWorkflowStages.findIndex(([id]) => id === workflow.stage);
  const workflowPercent = workflowIndex >= 0
    ? Math.round(((workflowIndex + 1) / activeWorkflowStages.length) * 100)
    : 0;
  const [mentionOpen, setMentionOpen] = useState(false);
  const [mentionFiles, setMentionFiles] = useState([]);
  const [dragging, setDragging] = useState(false);
  const [dropMessage, setDropMessage] = useState("");
  const [saveNotice, setSaveNotice] = useState("");
  const [pathMenu, setPathMenu] = useState(null);

  const loadMentionFiles = async (query) => {
    const result = await api(
      `/api/workspace/files?workspaceId=${encodeURIComponent(workspaceId || "WS-DEFAULT")}&q=${encodeURIComponent(query)}`
    );
    setMentionFiles(result);
  };

  const handleComposerChange = (value) => {
    setInput(value);
    const match = value.match(/@([^\s@]*)$/);
    if (!match) {
      setMentionOpen(false);
      return;
    }
    setMentionOpen(true);
    loadMentionFiles(match[1]).catch(() => setMentionFiles([]));
  };

  const selectMention = (file) => {
    setInput((value) => value.replace(/@([^\s@]*)$/, `@${file.name} `));
    if (!attachments.some((item) => item.path === file.path)) {
      setAttachments([...attachments, { name: file.name, path: file.path }]);
    }
    setMentionOpen(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    const dropped = [...event.dataTransfer.files]
      .map((file) => ({
        name: file.name,
        path: window.inkScript.files.getPathForFile(file)
      }))
      .filter((item) => item.path);
    if (!dropped.length) return;
    setAttachments((current) => {
      const known = new Set(current.map((item) => item.path));
      return [...current, ...dropped.filter((item) => !known.has(item.path))];
    });
    setDropMessage(`已添加 ${dropped.length} 个附件`);
  };

  const saveAssistantMessage = async (message) => {
    setSaveNotice("");
    try {
      const saved = await window.inkScript.output.saveMessage({
        content: message.content,
        defaultName: conversation?.title || "完整剧本"
      });
      if (saved?.ok) setSaveNotice(`已保存：${saved.path}`);
    } catch (error) {
      setSaveNotice(`保存失败：${error.message}`);
    }
  };

  const openLocalPath = async (value) => {
    try {
      await window.inkScript.files.openPath(value);
    } catch (error) {
      setDropMessage(`打开路径失败：${error.message}`);
    }
  };

  const openPathMenu = (event, value) => {
    event.preventDefault();
    event.stopPropagation();
    setPathMenu({
      x: Math.min(event.clientX, window.innerWidth - 150),
      y: Math.min(event.clientY, window.innerHeight - 60),
      path: value
    });
  };

  useEffect(() => {
    if (!pathMenu) return;
    const close = (event) => {
      if (event?.target?.closest?.(".path-context-menu")) return;
      setPathMenu(null);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [pathMenu]);

  return (
    <div className={`chat-layout ${contextOpen ? "with-context" : ""}`}>
      <section className="chat-panel">
        <div className="message-stream">
          {isEmpty ? (
            <div className="welcome-state">
              <div className="welcome-kicker">{activePreset?.name || "创作模式"}</div>
              <h2>今天想写什么？</h2>
              <div className="starter-grid">
                <button onClick={onOpenPresets}>
                  <Icon name="archive" />
                  <strong>复刻已有剧本</strong>
                  <span>分析结构，生成不复制原文的差异化方案</span>
                </button>
                <button onClick={() => document.querySelector(".composer textarea")?.focus()}>
                  <Icon name="send" />
                  <strong>从想法开始</strong>
                  <span>一句话输入题材，Agent 自动选择 Skills</span>
                </button>
                <button onClick={onOpenKnowledge}>
                  <Icon name="knowledge" />
                  <strong>导入知识文件</strong>
                  <span>Word、PDF、Excel 自动转换为知识库格式</span>
                </button>
              </div>
            </div>
          ) : messages.map((message) => {
            const skillIds = JSON.parse(message.skill_ids_json || "[]");
            const messageMetadata = JSON.parse(message.metadata_json || "{}");
            return (
              <article key={message.id} className={`message ${message.role}`}>
                <div className="message-avatar">{message.role === "user" ? "编" : "墨"}</div>
                <div className="message-body">
                <div className="message-heading">
                  <div className="message-role">{message.role === "user" ? "编剧" : "InkScript 墨剧工坊"}</div>
                  {message.role === "assistant" && message.content.trim() && (
                    <button
                      className="message-save-button"
                      onClick={() => saveAssistantMessage(message)}
                      title="保存为 Word、Markdown 或纯文本"
                    >
                      <Icon name="file" />
                      保存文档
                    </button>
                  )}
                </div>
                  <div className="message-text">{message.content}</div>
                  {messageMetadata.stageArtifact && (
                    <div className="message-artifact">
                      <strong>阶段文档已生成</strong>
                      <span>{messageMetadata.stageArtifact.fileName}</span>
                      <button
                        className="artifact-path-link"
                        onClick={() => openLocalPath(messageMetadata.stageArtifact.path)}
                        onContextMenu={(event) => openPathMenu(event, messageMetadata.stageArtifact.path)}
                      >
                        {messageMetadata.stageArtifact.path}
                      </button>
                      {messageMetadata.stageArtifact.deliveryWarning && (
                        <small>{messageMetadata.stageArtifact.deliveryWarning}</small>
                      )}
                    </div>
                  )}
                  {messageMetadata.stageArtifact?.pathPrompt && (
                    <div className="message-artifact path-prompt">
                      <strong>请确认文件保存路径</strong>
                      <span>{messageMetadata.stageArtifact.pathPrompt.message}</span>
                      <button
                        className="artifact-path-link"
                        onClick={() => openLocalPath(messageMetadata.stageArtifact.pathPrompt.defaultPath)}
                        onContextMenu={(event) => openPathMenu(event, messageMetadata.stageArtifact.pathPrompt.defaultPath)}
                      >
                        {messageMetadata.stageArtifact.pathPrompt.defaultPath}
                      </button>
                      <div className="form-actions">
                        <button className="secondary-button" onClick={() => sendMessage("使用默认路径")}>
                          使用默认路径
                        </button>
                        <small>或直接在对话框输入其他文件夹路径</small>
                      </div>
                    </div>
                  )}
                  {messageMetadata.stageArtifactError && (
                    <div className="message-artifact error">
                      <strong>阶段文档保存失败</strong>
                      <small>{messageMetadata.stageArtifactError}</small>
                    </div>
                  )}
                  {messageMetadata.finalArtifact && (
                    <div className="message-artifact final">
                      <strong>最终文档已生成</strong>
                      <span>{messageMetadata.finalArtifact.fileName}</span>
                      <button
                        className="artifact-path-link"
                        onClick={() => openLocalPath(messageMetadata.finalArtifact.path)}
                        onContextMenu={(event) => openPathMenu(event, messageMetadata.finalArtifact.path)}
                      >
                        {messageMetadata.finalArtifact.path}
                      </button>
                    </div>
                  )}
                  {messageMetadata.pathConfirmed && (
                    <div className="message-artifact path-confirmed">
                      <strong>保存路径已设置</strong>
                      <button
                        className="artifact-path-link"
                        onClick={() => openLocalPath(messageMetadata.outputRoot)}
                        onContextMenu={(event) => openPathMenu(event, messageMetadata.outputRoot)}
                      >
                        {messageMetadata.outputRoot}
                      </button>
                      {messageMetadata.movedArtifacts?.length > 0 && (
                        <small>已移动 {messageMetadata.movedArtifacts.length} 份本会话阶段文档</small>
                      )}
                      {messageMetadata.artifactMoveError && (
                        <small>{messageMetadata.artifactMoveError}</small>
                      )}
                    </div>
                  )}
                  {messageMetadata.formSpec && (
                    <CreationParameterForm
                      spec={messageMetadata.formSpec}
                      disabled={busy || message.id !== lastAssistant?.id}
                      onSubmit={(values) => sendMessage(formatCreationFormSubmission(messageMetadata.formSpec, values))}
                    />
                  )}
                  {skillIds.length > 0 && (
                    <div className="skill-chips">
                      {skillIds.map((id) => <span key={id}>{id}</span>)}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
          {busy && (
            <article className="message assistant">
              <div className="message-avatar">墨</div>
              <div className="message-body">
                <div className="message-role">InkScript 墨剧工坊</div>
                <div className="thinking">正在识别需求并选择 Skills…</div>
              </div>
            </article>
          )}
          <div ref={messageEnd} />
        </div>

        <div
          className={`composer-shell ${dragging ? "dragging" : ""}`}
          onDragEnter={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={(event) => {
            if (event.currentTarget === event.target) setDragging(false);
          }}
          onDrop={handleDrop}
        >
        {dragging && <div className="drop-overlay">释放文件以添加附件</div>}
        {attachments.length > 0 && (
          <div className="attachment-cards">
            {attachments.map((item) => (
              <div key={item.path}>
                <Icon name="file" />
                <span>{item.name}</span>
                {item.classification && <small>{item.classification}</small>}
                <button onClick={() => setAttachments(attachments.filter((file) => file.path !== item.path))}>
                  <Icon name="close" />
                </button>
              </div>
            ))}
          </div>
        )}
        {dropMessage && <div className="drop-message">{dropMessage}</div>}
        {saveNotice && <div className="drop-message">{saveNotice}</div>}
        {mentionOpen && (
          <div className="mention-menu">
            {mentionFiles.slice(0, 8).map((file) => (
              <button key={file.path} onClick={() => selectMention(file)}>
                <Icon name="file" />
                <span>
                  <strong>{file.name}</strong>
                  <small>{file.source === "knowledge" ? "知识库" : "工作区"} · {file.relativePath}</small>
                </span>
              </button>
            ))}
            {mentionFiles.length === 0 && <div>没有匹配文件</div>}
          </div>
        )}
        <div className="composer">
          <textarea
            value={input}
            onChange={(event) => handleComposerChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                sendMessage();
              }
            }}
            placeholder={activePreset?.id === "benchmark-mode"
              ? "拖入灵矩 txt，输入“阶段一＋阶段二”或“修复＋换皮”…"
              : activePreset?.id === "iteration-mode"
                ? "拖入原型剧本，输入“对此剧本进行迭代”…"
                : activePreset?.id?.startsWith("form-")
                  ? "输入“开始创作”打开参数表单，或直接输入故事想法…"
                  : "输入想法，Agent 将自动生成剧本…"}
          />
          <button className="send-button" onClick={() => sendMessage()} disabled={busy || !input.trim()} title="发送">
            <Icon name="send" />
          </button>
        </div>
        </div>
      </section>

      {contextOpen && <aside className="context-panel inspector-drawer">
        <div className="panel-label"><span>实时动态</span></div>
        <section className="signal-card">
          <small>当前预设</small>
          <strong>{activePreset?.name}</strong>
          <p>{activePreset?.description}</p>
        </section>
        <section>
          <div className="context-title">自动选择的 Skills</div>
          <div className="context-skills">
            {selectedSkills.length === 0 && <span className="muted">发送需求后显示</span>}
            {selectedSkills.map((skill) => (
              <div key={skill.id}>
                <strong>{skill.name}</strong>
                <span>{skill.id}</span>
              </div>
            ))}
          </div>
        </section>
        <section>
          <div className="context-title">知识库命中</div>
          <div className="knowledge-hits">
            {metadata.knowledgeHits?.length
              ? metadata.knowledgeHits.map((id) => <span key={id}>{id}</span>)
              : <span className="muted">没有直接匹配</span>}
          </div>
        </section>
        <section>
          <div className="context-title">会话固定要求</div>
          <div className="persistent-requirements">
            {persistentRequirements.length === 0 && <span className="muted">暂无固定要求</span>}
            {persistentRequirements.map((requirement, index) => (
              <article key={`${index}-${requirement}`}>
                <i>{String(index + 1).padStart(2, "0")}</i>
                <p>{requirement}</p>
              </article>
            ))}
          </div>
        </section>
        <GitPanel conversationId={conversation?.id} />
        <div className="activity-section">
          <h3>计划</h3>
          <p className="muted">Agent 创建计划后会显示在这里。</p>
        </div>
        <div className="activity-section">
          <h3>任务队列</h3>
          <p className="muted">没有排队任务。</p>
        </div>
        <div className="activity-section">
          <h3>子代理</h3>
          <p className="muted">审核角色将按阶段启动。</p>
        </div>
        <div className="activity-section">
          <h3>运行记录</h3>
          <p className="muted">工具调用和 Skill 调度将在这里展开。</p>
        </div>
        <section>
          <div className="context-title workflow-title">
            <span>创作进度</span>
            <strong>{workflowPercent}%</strong>
          </div>
          <div className="workflow-progress">
            {activeWorkflowStages.map(([id, label], index) => {
              const state = workflowIndex < 0
                ? "pending"
                : index < workflowIndex
                  ? "done"
                  : index === workflowIndex
                    ? "active"
                    : "pending";
              return (
                <div key={id} className={state}>
                  <i>{index + 1}</i>
                  <span>{label}</span>
                </div>
              );
            })}
          </div>
          <p className="workflow-hint">发送“确认”或“继续”进入下一阶段。</p>
        </section>
      </aside>}
      {pathMenu && (
        <div
          className="conversation-context-menu path-context-menu"
          style={{ left: pathMenu.x, top: pathMenu.y }}
          onMouseDown={(event) => event.stopPropagation()}
          onContextMenu={(event) => event.preventDefault()}
        >
          <button
            type="button"
            onMouseDown={(event) => {
              event.preventDefault();
              event.stopPropagation();
              const target = pathMenu.path;
              setPathMenu(null);
              openLocalPath(target);
            }}
          >
            打开路径
          </button>
        </div>
      )}
    </div>
  );
}

function GitPanel({ conversationId }) {
  const [git, setGit] = useState(null);
  const [message, setMessage] = useState("");
  const [diff, setDiff] = useState(null);
  const [pendingRollback, setPendingRollback] = useState(null);

  const loadGit = async () => {
    if (!conversationId) return;
    setGit(await api(`/api/conversations/${conversationId}/git`));
  };

  useEffect(() => {
    setGit(null);
    setDiff(null);
    loadGit().catch(() => {});
  }, [conversationId]);

  if (!conversationId) return null;

  const createCheckpoint = async () => {
    await api(`/api/conversations/${conversationId}/git/checkpoints`, {
      method: "POST",
      body: { message: message.trim() || "会话检查点" }
    });
    setMessage("");
    await loadGit();
  };

  const showDiff = async (checkpoint) => {
    const result = await api(
      `/api/conversations/${conversationId}/git/diff?checkpointId=${encodeURIComponent(checkpoint.id)}`
    );
    setDiff({ checkpoint, ...result });
  };

  const rollback = async () => {
    await api(`/api/conversations/${conversationId}/git/rollback`, {
      method: "POST",
      body: { checkpointId: pendingRollback.id }
    });
    setPendingRollback(null);
    setDiff(null);
    await loadGit();
  };

  return (
    <section>
      <div className="context-title">Git 检查点</div>
      <div className="git-status">
        <span>{git?.status?.branch || "—"}</span>
        <strong>{git?.status?.dirty ? `${git.status.changedFiles.length} 个文件已修改` : "工作区干净"}</strong>
      </div>
      <div className="git-create">
        <input value={message} onChange={(event) => setMessage(event.target.value)} placeholder="检查点说明" />
        <button onClick={createCheckpoint}>创建检查点</button>
      </div>
      <div className="checkpoint-list">
        {(git?.checkpoints || []).map((checkpoint) => (
          <article key={checkpoint.id}>
            <div>
              <strong>{checkpoint.message}</strong>
              <span>{checkpoint.commit_hash.slice(0, 8)} · {new Date(checkpoint.created_at).toLocaleString()}</span>
            </div>
            <div>
              <button onClick={() => showDiff(checkpoint)}>变更</button>
              <button className="danger-link" onClick={() => setPendingRollback(checkpoint)}>回滚</button>
            </div>
          </article>
        ))}
      </div>
      {diff && (
        <div className="git-diff">
          <strong>{diff.checkpoint.message}</strong>
          <pre>{diff.stat || "没有文件差异"}</pre>
        </div>
      )}
      {pendingRollback && (
        <div className="dialog-backdrop">
          <div className="dialog">
            <div className="dialog-head">
              <strong>确认回滚</strong>
              <button onClick={() => setPendingRollback(null)}><Icon name="close" /></button>
            </div>
            <p>工作区文件将恢复到检查点 `{pendingRollback.commit_hash.slice(0, 8)}`。检查点之后创建的未跟踪文件会被删除，`.inkScript` 目录会保留。</p>
            <div className="dialog-actions">
              <button className="secondary-button" onClick={() => setPendingRollback(null)}>取消</button>
              <button className="primary-button" onClick={rollback}>确认回滚</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function initialFormValues(spec) {
  return Object.fromEntries(
    (spec?.fields || []).map((field) => [
      field.id,
      field.defaultValue ?? (field.type === "multi" ? [] : "")
    ])
  );
}

function formatCreationFormSubmission(spec, values) {
  const lines = [
    "【创作参数表单】",
    `表单：${spec.title}`
  ];
  for (const field of spec.fields || []) {
    const value = values[field.id];
    const display = Array.isArray(value) ? value.join("、") : value;
    lines.push(`${field.label}：${display || "未填写"}`);
  }
  return lines.join("\n");
}

function MultiSelectControl({ field, value, onChange, disabled }) {
  const [query, setQuery] = useState("");
  const selected = Array.isArray(value) ? value : [];
  const options = field.options || [];
  const normalizedQuery = query.trim().toLowerCase();
  const filteredOptions = normalizedQuery
    ? options.filter((option) => String(option).toLowerCase().includes(normalizedQuery))
    : options;

  const toggleOption = (option) => {
    onChange(
      selected.includes(option)
        ? selected.filter((item) => item !== option)
        : [...selected, option]
    );
  };

  return (
    <details className={`multi-select-control ${disabled ? "disabled" : ""}`}>
      <summary
        onClick={(event) => {
          if (disabled) event.preventDefault();
        }}
      >
        <span>{selected.length > 0 ? `${selected.length} 项已选` : "点击选择（可多选）"}</span>
        <small>{options.length} 个选项</small>
      </summary>
      <div className="multi-select-menu">
        <div className="multi-select-toolbar">
          <input
            value={query}
            disabled={disabled}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="搜索选项"
          />
          {selected.length > 0 && (
            <button type="button" disabled={disabled} onClick={() => onChange([])}>清空</button>
          )}
        </div>
        <div className="multi-select-list">
          {filteredOptions.map((option) => {
            const checked = selected.includes(option);
            return (
              <label key={option} className={checked ? "active" : ""}>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={disabled}
                  onChange={() => toggleOption(option)}
                />
                <span>{option}</span>
              </label>
            );
          })}
          {filteredOptions.length === 0 && <div className="multi-select-empty">没有匹配选项</div>}
        </div>
        {selected.length > 0 && (
          <div className="multi-select-selected">
            {selected.map((option) => (
              <button
                key={option}
                type="button"
                disabled={disabled}
                onClick={() => toggleOption(option)}
              >
                <span>{option}</span>
                <Icon name="close" />
              </button>
            ))}
          </div>
        )}
      </div>
    </details>
  );
}

function CreationParameterForm({ spec, onSubmit, disabled }) {
  const [values, setValues] = useState(() => initialFormValues(spec));

  useEffect(() => {
    setValues(initialFormValues(spec));
  }, [spec.id]);

  const updateValue = (fieldId, value) => {
    setValues((current) => ({ ...current, [fieldId]: value }));
  };

  const missingRequired = (spec.fields || []).some((field) => {
    if (!field.required) return false;
    const value = values[field.id];
    return Array.isArray(value) ? value.length === 0 : !String(value ?? "").trim();
  });

  const sections = [];
  for (const field of spec.fields || []) {
    const section = field.section || "参数";
    let group = sections.find((item) => item.name === section);
    if (!group) {
      group = { name: section, fields: [] };
      sections.push(group);
    }
    group.fields.push(field);
  }

  const renderField = (field) => (
    <div key={field.id} className={`creation-form-field ${field.type === "multi" ? "wide" : ""}`}>
      <span>{field.label}{field.required ? " *" : ""}</span>
      {field.type === "select" && (
        <select
          value={values[field.id] ?? ""}
          disabled={disabled}
          onChange={(event) => updateValue(field.id, event.target.value)}
        >
          {(field.options || []).map((option) => (
            <option key={option} value={option}>{option}</option>
          ))}
        </select>
      )}
      {field.type === "text" && (
        <input
          value={values[field.id] ?? ""}
          disabled={disabled}
          onChange={(event) => updateValue(field.id, event.target.value)}
        />
      )}
      {field.type === "number" && (
        <input
          type="number"
          min={field.min}
          max={field.max}
          value={values[field.id] ?? ""}
          disabled={disabled}
          onChange={(event) => updateValue(field.id, event.target.value)}
        />
      )}
      {field.type === "multi" && (
        <MultiSelectControl
          field={field}
          value={values[field.id]}
          disabled={disabled}
          onChange={(value) => updateValue(field.id, value)}
        />
      )}
    </div>
  );

  return (
    <section className="creation-parameter-form">
      <header>
        <div>
          <strong>{spec.title}</strong>
          <p>{spec.description}</p>
        </div>
        <span>{(spec.fields || []).length} 项参数</span>
      </header>
      <div className="creation-form-sections">
        {sections.map((section, index) => (
          <details
            key={section.name}
            open={index === 0 || section.fields.some((field) => {
              if (!field.required) return false;
              const value = values[field.id];
              return Array.isArray(value) ? value.length === 0 : !String(value ?? "").trim();
            })}
          >
            <summary>
              {section.name}
              <small>
                {section.fields.some((field) => {
                  if (!field.required) return false;
                  const value = values[field.id];
                  return Array.isArray(value) ? value.length === 0 : !String(value ?? "").trim();
                })
                  ? "缺少必填"
                  : `${section.fields.length} 项`}
              </small>
            </summary>
            <div className="creation-form-grid">
              {section.fields.map(renderField)}
            </div>
          </details>
        ))}
      </div>
      <div className="creation-form-actions">
        <span>提交后自动锁定参数，并进入选型与剧本生成。</span>
        <button
          className="primary-button"
          type="button"
          disabled={disabled || missingRequired}
          onClick={() => onSubmit(values)}
        >
          提交参数
        </button>
      </div>
    </section>
  );
}

function SkillsView({ skills, onToggle, embedded = false, onReload }) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [query, setQuery] = useState("");
  const [form, setForm] = useState({
    name: "编写悬疑类型",
    triggers: "悬疑, 推理, 案件, 反转",
    stages: "selection, outline, draft, review",
    description: "# 悬疑编剧\n\n描述结构规则、钩子、反转、节奏和审核标准。"
  });
  const filteredSkills = skills.filter((skill) =>
    `${skill.name} ${skill.id} ${skill.manifest?.triggers?.join(" ") || ""}`
      .toLowerCase()
      .includes(query.trim().toLowerCase())
  );

  const createSkill = async () => {
    try {
      await api("/api/skills", {
        method: "POST",
        body: {
          name: form.name.trim(),
          triggers: form.triggers.split(/[,，]/).map((item) => item.trim()).filter(Boolean),
          stages: form.stages.split(/[,，]/).map((item) => item.trim()).filter(Boolean),
          description: form.description
        }
      });
      setDialogOpen(false);
      setMessage("Skill 已添加");
      await onReload?.();
    } catch (error) {
      setMessage(error.message);
    }
  };

  const importSkills = async () => {
    const paths = await window.inkScript.skills.chooseFiles();
    if (!paths.length) return;
    try {
      const result = await api("/api/skills/import", {
        method: "POST",
        body: { paths }
      });
      setMessage(`已导入 ${result.imported.length} 个 Skill`);
      await onReload?.();
    } catch (error) {
      setMessage(error.message);
    }
  };

  return (
    <section className={`collection-page styles-page ${embedded ? "embedded" : ""}`}>
      <header className="collection-hero-band">
        <div>
          <span className="section-kicker">VOICE / FORM / RHYTHM</span>
          <h1>让每一次输出，<br /><em>有自己的声音。</em></h1>
          <p>风格可以单独启用，也可以在创作流程中被 Agent 自动调用。</p>
        </div>
        <button className="giant-add" onClick={() => setDialogOpen(true)}>
          <Icon name="plus" />
          <span>新增风格</span>
        </button>
      </header>

      <div className="collection-toolbar-band">
        <label className="collection-search">
          <Icon name="search" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索风格…" />
        </label>
        <span>{filteredSkills.length} 种风格</span>
        <button className="secondary-button" onClick={importSkills}>导入 Skills</button>
      </div>

      {message && <div className="knowledge-message">{message}</div>}

      <div className="style-grid-new">
        {filteredSkills.map((skill, index) => (
          <article
            key={skill.id}
            className={`style-card-new ${skill.enabled ? "" : "disabled"}`}
            style={{ "--i": index }}
          >
            <div className="style-swatch" />
            <div className="record-top">
              <span className="record-avatar">{skill.name.slice(0, 1)}</span>
              <span className="record-status">{skill.enabled ? "ACTIVE" : "OFF"}</span>
            </div>
            <h2>{skill.name}</h2>
            <p>{skill.manifest?.triggers?.length ? skill.manifest.triggers.join("、") : `${skill.id} · ${skill.kind}`}</p>
            <div className="record-actions">
              <button className="call" onClick={() => onToggle(skill)}>
                {skill.enabled ? "停用风格" : "启用风格"}
              </button>
              <span className="record-version">v{skill.version}</span>
            </div>
          </article>
        ))}
        {filteredSkills.length === 0 && <div className="collection-empty">没有匹配的风格。</div>}
      </div>
      {dialogOpen && (
        <div className="dialog-backdrop">
          <div className="dialog skill-dialog">
            <div className="dialog-head">
              <strong>添加 Skill</strong>
              <button onClick={() => setDialogOpen(false)}><Icon name="close" /></button>
            </div>
            <label>Skill 文件名<input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="编写悬疑类型" /></label>
            <label>触发词<input value={form.triggers} onChange={(event) => setForm({ ...form, triggers: event.target.value })} /></label>
            <label>适用阶段<input value={form.stages} onChange={(event) => setForm({ ...form, stages: event.target.value })} /></label>
            <label>Skill 内容<textarea value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
            <div className="dialog-actions">
              <button className="secondary-button" onClick={() => setDialogOpen(false)}>取消</button>
              <button className="primary-button" onClick={createSkill}>创建 Skill</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function presetMethodTags(presetId) {
  if (presetId === "benchmark-mode") return ["修复规整", "完整换皮", "骨架校验", "文档直出"];
  if (presetId === "iteration-mode") return ["爆款体检", "靶位确认", "全本迭代", "守恒过审"];
  if (presetId === "form-overseas-creation-mode") {
    return ["表单参数", "市场与分级", "文化本地化", "剧本生成"];
  }
  if (presetId === "overseas-creation-mode") {
    return ["自动参数", "市场适配", "文化本地化", "剧本生成"];
  }
  if (presetId === "form-creation-mode") {
    return ["表单参数", "题材与走向", "钩子与反转", "剧本生成"];
  }
  return ["自动识别", "题材与走向", "钩子与反转", "剧本生成"];
}

function PresetsView({ presets, defaultPresetId, onSelect, onStart, onOpenSettings }) {
  const [query, setQuery] = useState("");
  const filtered = presets.filter((preset) =>
    `${preset.name} ${preset.description}`.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <section className="collection-page experts-page">
      <header className="collection-hero-band">
        <div>
          <span className="section-kicker">CALL THE RIGHT BRAIN</span>
          <h1>专家不是头像，<br /><em>是可调用的方法。</em></h1>
          <p>每个预设保存一套完整的创作角色、流程和输出边界。</p>
        </div>
        <button className="giant-add" onClick={onOpenSettings}>
          <Icon name="plus" />
          <span>管理专家</span>
        </button>
      </header>

      <div className="collection-toolbar-band">
        <label className="collection-search">
          <Icon name="search" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索专家…" />
        </label>
        <span>{filtered.length} 位专家</span>
      </div>

      <div className="expert-grid-new">
        {filtered.map((preset, index) => (
          <article
            key={preset.id}
            className={`expert-card ${defaultPresetId === preset.id ? "active" : ""}`}
            style={{ "--i": index }}
          >
            <span className="record-index">{String(index + 1).padStart(2, "0")}</span>
            <div className="record-top">
              <span className="record-avatar">{preset.name.slice(0, 1)}</span>
              <span className="record-status">{defaultPresetId === preset.id ? "CURRENT" : "ON CALL"}</span>
            </div>
            <h2>{preset.name}</h2>
            <p>{preset.description}</p>
            <div className="record-flow">
              {presetMethodTags(preset.id).map((tag) => <span key={tag}>{tag}</span>)}
            </div>
            <div className="record-actions">
              <button className="call" onClick={() => onStart(preset.id)}>
                使用此专家
              </button>
              <button
                className="secondary-button"
                onClick={() => onSelect(preset.id)}
                disabled={defaultPresetId === preset.id}
              >
                {defaultPresetId === preset.id ? "当前默认" : "设为默认"}
              </button>
            </div>
          </article>
        ))}
        {filtered.length === 0 && <div className="collection-empty">没有匹配的专家。</div>}
      </div>
    </section>
  );
}

function KnowledgeView({ workspaceId, embedded = false }) {
  const [tree, setTree] = useState([]);
  const [selectedPath, setSelectedPath] = useState("知识");
  const [preview, setPreview] = useState("");
  const [folderDialog, setFolderDialog] = useState(false);
  const [folderName, setFolderName] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const loadTree = async () => {
    setTree(await api(`/api/knowledge/tree?workspaceId=${encodeURIComponent(workspaceId || "WS-DEFAULT")}`));
  };

  useEffect(() => {
    loadTree().catch((err) => setMessage(err.message));
  }, [workspaceId]);

  const createFolder = async () => {
    if (!folderName.trim()) return;
    setBusy(true);
    try {
      await api("/api/knowledge/folders", {
        method: "POST",
        body: { workspaceId, parentPath: selectedPath, name: folderName.trim() }
      });
      setFolderName("");
      setFolderDialog(false);
      await loadTree();
      setMessage("目录已创建");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  };

  const uploadFiles = async () => {
    const paths = await window.inkScript.knowledge.chooseFiles();
    if (!paths.length) return;
    setBusy(true);
    setMessage(`正在转换 ${paths.length} 个文件…`);
    try {
      const result = await api("/api/knowledge/import", {
        method: "POST",
        body: {
          paths,
          workspaceId,
          targetPath: selectedPath || "知识",
          rightsStatus: "owned",
          allowedUse: "full"
        }
      });
      const success = result.results.filter((item) => item.status === "converted").length;
      const failed = result.results.length - success;
      setMessage(`转换完成：成功 ${success}，失败 ${failed}`);
      await loadTree();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  };

  const openDocument = async (item) => {
    if (item.name !== "converted.md") return;
    try {
      const result = await api(
        `/api/knowledge/document?workspaceId=${encodeURIComponent(workspaceId || "WS-DEFAULT")}&path=${encodeURIComponent(item.path)}`
      );
      setPreview(result.content);
    } catch (error) {
      setMessage(error.message);
    }
  };

  return (
    <section className={`knowledge-workspace ${embedded ? "embedded" : ""}`}>
      <header className="knowledge-toolbar">
        <div>
          <h1>知识库</h1>
          <p>内容、知识、项目、提示词、归档。</p>
        </div>
        <div className="toolbar-actions">
          <button className="secondary-button" onClick={() => setFolderDialog(true)}>
            <Icon name="plus" />新建目录
          </button>
          <button className="primary-button" onClick={uploadFiles} disabled={busy}>
            上传并转换
          </button>
        </div>
      </header>

      <div className="knowledge-main">
        <aside className="knowledge-tree-panel">
          <div className="tree-path">{selectedPath}</div>
          <div className="knowledge-tree">
            {tree.map((item) => (
              <KnowledgeNode
                key={item.path}
                item={item}
                selectedPath={selectedPath}
                onSelect={setSelectedPath}
                onOpen={openDocument}
              />
            ))}
          </div>
        </aside>

        <section className="knowledge-preview">
          <div className="preview-head">
            <strong>转换预览</strong>
            <span>{preview ? "converted.md" : "选择知识库中的 converted.md"}</span>
          </div>
          <pre>{preview || "上传或选择文档后显示转换结果。"}</pre>
        </section>
      </div>

      {message && <div className="knowledge-message">{message}</div>}

      {folderDialog && (
        <div className="dialog-backdrop">
          <div className="dialog">
            <div className="dialog-head">
              <strong>新建知识库目录</strong>
              <button onClick={() => setFolderDialog(false)}>关闭</button>
            </div>
            <label>
              目录名称
              <input
                autoFocus
                value={folderName}
                onChange={(event) => setFolderName(event.target.value)}
                onKeyDown={(event) => event.key === "Enter" && createFolder()}
              />
            </label>
            <p>父级目录：{selectedPath || "知识库根目录"}</p>
            <div className="dialog-actions">
              <button className="secondary-button" onClick={() => setFolderDialog(false)}>取消</button>
              <button className="primary-button" onClick={createFolder} disabled={busy}>创建</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function KnowledgeNode({ item, selectedPath, onSelect, onOpen, depth = 0 }) {
  const [expanded, setExpanded] = useState(item.name !== "归档" && depth < 1);
  if (item.type === "folder") {
    return (
      <div>
        <button
          className={selectedPath === item.path ? "active" : ""}
          style={{ paddingLeft: `${10 + depth * 14}px` }}
          onClick={() => {
            onSelect(item.path);
            setExpanded((current) => !current);
          }}
          aria-expanded={expanded}
        >
          <span>{expanded ? "−" : "+"}</span>
          <strong>{item.name}</strong>
        </button>
        {expanded && item.children?.map((child) => (
          <KnowledgeNode
            key={child.path}
            item={child}
            selectedPath={selectedPath}
            onSelect={onSelect}
            onOpen={onOpen}
            depth={depth + 1}
          />
        ))}
      </div>
    );
  }
  return (
    <button
      className={`file ${item.name === "converted.md" ? "converted" : ""}`}
      style={{ paddingLeft: `${10 + depth * 14}px` }}
      onClick={() => onOpen(item)}
      disabled={item.name !== "converted.md"}
    >
      <span>{item.extension.replace(".", "") || "file"}</span>
      <strong>{item.name}</strong>
    </button>
  );
}

function ConnectionSettings({ runtime }) {
  const [info, setInfo] = useState(null);
  const [form, setForm] = useState({
    mode: "host",
    host: "0.0.0.0",
    port: 43110,
    remoteUrl: "",
    token: ""
  });
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const current = await window.inkScript.connection.get();
    setInfo(current);
    setForm({
      mode: current.mode || "host",
      host: current.host || "0.0.0.0",
      port: current.port || 43110,
      remoteUrl: current.remoteUrl || "",
      token: current.token || ""
    });
    if (current.connectionError) setMessage(`主机连接失败：${current.connectionError}`);
  };

  useEffect(() => {
    load().catch((error) => setMessage(error.message));
  }, []);

  const test = async () => {
    setBusy(true);
    setMessage("正在测试服务器连接…");
    try {
      const target = form.mode === "client"
        ? form.remoteUrl
        : `http://127.0.0.1:${form.port}`;
      const result = await window.inkScript.connection.test({
        remoteUrl: target,
        token: form.token
      });
      setMessage(`连接成功：${result.url}`);
    } catch (error) {
      setMessage(`连接失败：${error.message}`);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    setBusy(true);
    setMessage("正在保存连接配置…");
    try {
      await window.inkScript.connection.save(form);
      setMessage("配置已保存，应用正在重启。");
    } catch (error) {
      setMessage(`保存失败：${error.message}`);
      setBusy(false);
    }
  };

  return (
    <div className="settings-section connection-settings">
      <div className="settings-section-head">
        <strong>连接与局域网</strong>
        <span>{runtime?.connection?.mode === "host" ? "当前为主机" : "当前为远程客户端"}</span>
      </div>

      {!info?.lockedMode && !info?.isClientBuild && (
        <div className="connection-mode-toggle">
          <button
            className={form.mode === "host" ? "active" : ""}
            onClick={() => setForm({ ...form, mode: "host" })}
          >
            主机模式
            <small>这台电脑运行后端，其他电脑连接</small>
          </button>
          <button
            className={form.mode === "client" ? "active" : ""}
            onClick={() => setForm({ ...form, mode: "client" })}
          >
            远程连接
            <small>连接局域网中的另一台InkScript 墨剧工坊主机</small>
          </button>
        </div>
      )}
      {(info?.lockedMode || info?.isClientBuild) && (
        <div className="connection-locked-card">
          <strong>客户端模式</strong>
          <span>当前安装包已锁定为远程连接，不提供模式切换。</span>
        </div>
      )}

      {form.mode === "host" ? (
        <div className="connection-panel">
          <div className="connection-copy">
            <strong>局域网访问地址</strong>
            <p>其他电脑安装InkScript 墨剧工坊后，在连接设置中填写下面的地址和访问密钥。</p>
          </div>
          <div className="connection-address-list">
            {(info?.lanUrls?.length ? info.lanUrls : ["等待获取局域网地址"]).map((url) => (
              <code key={url}>{url}</code>
            ))}
          </div>
          {info?.ports?.length > 1 && (
            <p className="connection-note">
              自动备用端口：{info.ports.join("、")}。客户端会逐个探测，当前端口不可用时自动切换。
            </p>
          )}
          <div className="field-grid">
            <label>
              监听端口
              <input
                type="number"
                min="1024"
                max="65535"
                value={form.port}
                onChange={(event) => setForm({ ...form, port: Number(event.target.value) })}
              />
            </label>
            <label>
              访问密钥
              <input value={form.token} onChange={(event) => setForm({ ...form, token: event.target.value })} />
            </label>
          </div>
          <p className="connection-note">
            主机模式和远程连接共用同一套数据库、知识库、项目与提示词。访问密钥用于阻止未授权设备连接。
          </p>
        </div>
      ) : (
        <div className="connection-panel">
          <label>
            主机服务器地址
            <input
              value={form.remoteUrl}
              onChange={(event) => setForm({ ...form, remoteUrl: event.target.value })}
              placeholder="http://127.0.0.1:43110"
            />
          </label>
          {!info?.lockedMode && !info?.isClientBuild && (
            <label>
              访问密钥
              <input
                value={form.token}
                onChange={(event) => setForm({ ...form, token: event.target.value })}
              />
            </label>
          )}
          <p className="connection-note">
            远程模式下，这台电脑不会启动本地后端，会直接使用主机上的会话、知识库和项目数据。
          </p>
          {(info?.lockedMode || info?.isClientBuild) && (
            <p className="connection-note">客户端密钥已安全配置，无需手动填写或查看。</p>
          )}
        </div>
      )}

      <div className="form-actions">
        <button className="secondary-button" onClick={test} disabled={busy}>测试连接</button>
        <button className="primary-button" onClick={save} disabled={busy}>保存并重启</button>
      </div>
      {message && <p className="connection-message">{message}</p>}
    </div>
  );
}

function TrainingCenter({ canReview = true }) {
  const [overview, setOverview] = useState(null);
  const [skillId, setSkillId] = useState("script-generation-rules");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState("");
  const [selectedSample, setSelectedSample] = useState(null);
  const [reviewNote, setReviewNote] = useState("");
  const [reviewSkillId, setReviewSkillId] = useState("script-generation-rules");
  const [reviewSampleType, setReviewSampleType] = useState("positive");

  const load = async () => {
    setOverview(await api("/api/training/overview"));
  };

  useEffect(() => {
    load().catch((error) => setMessage(error.message));
    const timer = setInterval(() => {
      load().catch(() => {});
    }, 30000);
    return () => clearInterval(timer);
  }, []);

  const openReview = async (sample) => {
    try {
      const detail = await api(`/api/training/samples/${sample.id}`);
      setSelectedSample(detail);
      setReviewSkillId(detail.skill_id);
      setReviewSampleType(detail.sample_type || "positive");
      setReviewNote("");
    } catch (error) {
      setMessage(error.message);
    }
  };

  const review = async (decision) => {
    if (!selectedSample) return;
    setBusy(selectedSample.id);
    try {
      await api(`/api/training/samples/${selectedSample.id}/review`, {
        method: "PATCH",
        body: {
          decision,
          reviewer: "主编",
          reviewNote,
          targetSkillId: reviewSkillId,
          sampleType: reviewSampleType
        }
      });
      setMessage(decision === "approved" ? "样本已审核通过" : "样本已驳回");
      setSelectedSample(null);
      await load();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy("");
    }
  };

  const publish = async () => {
    setBusy("publish");
    try {
      const result = await api("/api/training/releases", {
        method: "POST",
        body: {
          skillId,
          changelog: "主编审核通过后集中发布"
        }
      });
      setMessage(`已发布 ${skillId} ${result.release.version}`);
      await load();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy("");
    }
  };

  const staging = (overview?.staging || []).filter((sample) => sample.skill_id === skillId);
  const approved = (overview?.approved || []).filter((sample) => sample.skill_id === skillId);
  const releases = (overview?.releases || []).filter((release) => release.skill_id === skillId).slice(0, 6);
  const activeRelease = releases[0];
  const benchmarkCount = overview?.benchmarks?.find((item) => item.skill_id === skillId)?.count || 0;
  const pendingCount = staging.length;
  const unreleasedCount = approved.filter((item) => !item.release_version).length;

  return (
    <div className="settings-section training-center">
      <div className="settings-section-head">
        <strong>集中训练中心</strong>
        <span>客户机提交 → 主编审核 → Gold 数据集 → 版本发布 → 全客户机统一调用</span>
      </div>
      <div className="training-flow">
        <article><b>01</b><strong>自动收集</strong><span>客户机完成项目后自动进入主机暂存池</span></article>
        <article><b>02</b><strong>主编审核</strong><span>检查边界、质量、冲突并决定通过或驳回</span></article>
        <article><b>03</b><strong>回归闸门</strong><span>固定用例未通过时禁止发布</span></article>
        <article><b>04</b><strong>全端生效</strong><span>发布后所有客户机自动调用同一版本</span></article>
      </div>
      <div className="training-skill-tabs">
        {[
          ["script-generation-rules", "剧本生成规则"],
          ["short-drama-repair-reskin", "短剧修复换皮"]
        ].map(([id, label]) => (
          <button key={id} className={skillId === id ? "active" : ""} onClick={() => setSkillId(id)}>
            {label}
          </button>
        ))}
      </div>
      <div className="training-stats">
        <article><span>今日新增</span><strong>{overview?.todayCount || 0}</strong></article>
        <article><span>待审核</span><strong>{pendingCount}</strong></article>
        <article><span>已通过待发布</span><strong>{unreleasedCount}</strong></article>
        <article><span>当前版本</span><strong>{activeRelease?.version || "未发布"}</strong></article>
        <article><span>回归用例</span><strong>{benchmarkCount}</strong></article>
      </div>
      <div className="training-client-row">
        <strong>客户机来源</strong>
        {(overview?.clientBreakdown || []).map((item) => (
          <span key={item.client_id}>{item.client_id} · {item.count} 条 · 待审 {item.staging}</span>
        ))}
        <small>项目学习卡：{overview?.projectLearning || 0} 份</small>
      </div>
      {!canReview && (
        <p className="connection-note">训练样本由客户机提交，但审核和发布只能在工作台主机完成。</p>
      )}
      <div className="training-publish-row">
        <div>
          <strong>Gold 版本发布</strong>
          <span>只使用已审核通过且尚未发布的样本，发布后所有客户机自动读取同一版本。</span>
        </div>
        <button
          className="primary-button"
          disabled={!canReview || busy === "publish" || !approved.some((item) => !item.release_version)}
          onClick={publish}
        >
          {busy === "publish" ? "发布中…" : "发布新版本"}
        </button>
      </div>
      <div className="training-columns">
        <section>
          <div className="training-section-title">
            <strong>暂存池</strong>
            <span>点击“审核”查看完整 before / after / 推理过程</span>
          </div>
          <div className="training-sample-list">
            {staging.map((sample) => (
              <article key={sample.id}>
                <div className="training-sample-head">
                  <strong>{sample.title}</strong>
                  <span>
                    {sample.client_id} · {sample.sample_type === "negative" ? "负样本" : "正样本"} ·
                    评分 {sample.quality_score ?? "未记录"}
                  </span>
                </div>
                <p>{String(sample.before_text || "").slice(0, 180)}</p>
                <small>{sample.skill_id}</small>
                <div className="form-actions">
                  <button className="primary-button" disabled={!canReview} onClick={() => openReview(sample)}>审核</button>
                </div>
              </article>
            ))}
            {staging.length === 0 && <p>当前 Skill 没有待审核样本。</p>}
          </div>
        </section>
        <section>
          <div className="training-section-title">
            <strong>发布历史</strong>
            <span>{releases.length} 个版本</span>
          </div>
          <div className="training-release-list">
            {releases.map((release) => (
              <article key={release.id}>
                <strong>{release.version}</strong>
                <span>{release.sample_count} 个新样本 · 回归通过</span>
                <small>{release.changelog}</small>
              </article>
            ))}
            {releases.length === 0 && <p>尚未发布集中训练版本。</p>}
          </div>
        </section>
      </div>
      {message && <div className="knowledge-message">{message}</div>}
      {selectedSample && (
        <div className="dialog-backdrop" onMouseDown={(event) => event.target === event.currentTarget && setSelectedSample(null)}>
          <div className="dialog training-review-dialog">
            <div className="dialog-head">
              <div>
                <strong>审核训练样本</strong>
                <span>{selectedSample.title} · {selectedSample.client_id}</span>
              </div>
              <button onClick={() => setSelectedSample(null)}><Icon name="close" /></button>
            </div>
            <div className="training-review-meta">
              <span>来源项目：{selectedSample.source_project_id || "未记录"}</span>
              <span>质量评分：{selectedSample.quality_score ?? "未记录"}</span>
              <span>提交时间：{selectedSample.created_at?.slice(0, 16) || "未记录"}</span>
            </div>
            <label>
              Skill 归属
              <select value={reviewSkillId} onChange={(event) => setReviewSkillId(event.target.value)}>
                <option value="script-generation-rules">剧本生成规则</option>
                <option value="short-drama-repair-reskin">短剧修复换皮</option>
              </select>
            </label>
            <label>
              样本类型
              <select value={reviewSampleType} onChange={(event) => setReviewSampleType(event.target.value)}>
                <option value="positive">正样本（学习模仿）</option>
                <option value="negative">负样本（纠偏禁用）</option>
              </select>
            </label>
            <div className="training-review-block">
              <strong>输入 / 原始需求</strong>
              <pre>{selectedSample.before_text || "未记录"}</pre>
            </div>
            <div className="training-review-block">
              <strong>标准输出</strong>
              <pre>{selectedSample.after_text || "未记录"}</pre>
            </div>
            <div className="training-review-block">
              <strong>推理 / 学习依据</strong>
              <pre>{selectedSample.reasoning || "未记录"}</pre>
            </div>
            <label>
              审核备注
              <textarea
                value={reviewNote}
                onChange={(event) => setReviewNote(event.target.value)}
                placeholder="写清为什么通过或驳回，例如：冲突升级有效，但台词存在越档，已改为负样本。"
              />
            </label>
            <div className="dialog-actions">
              <button className="secondary-button" onClick={() => setSelectedSample(null)}>取消</button>
              <button className="secondary-button" disabled={busy === selectedSample.id} onClick={() => review("rejected")}>驳回</button>
              <button className="primary-button" disabled={busy === selectedSample.id} onClick={() => review("approved")}>通过并进入 Gold</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function SettingsDialog({
  initialTab,
  presets,
  defaultPresetId,
  setDefaultPresetId,
  models,
  setModels,
  skills,
  onToggleSkill,
  workspaceId,
  conversation,
  logs,
  runtime,
  currentWorkspaceId,
  onStart,
  onClose
}) {
  const [tab, setTab] = useState(initialTab || "presets");
  const [providerId, setProviderId] = useState(models.current || "deepseek");
  const existing = models.providers.find((provider) => provider.id === providerId);
  const [form, setForm] = useState({
    ...(providerPresets[providerId] || providerPresets.deepseek),
    apiKey: ""
  });
  const [localMessage, setLocalMessage] = useState("");
  const [testing, setTesting] = useState(false);
  const [archived, setArchived] = useState([]);
  const [settingsQuery, setSettingsQuery] = useState("");
  const [systemInfo, setSystemInfo] = useState(null);
  const [maintenanceMessage, setMaintenanceMessage] = useState("");
  const [maintenanceBusy, setMaintenanceBusy] = useState("");
  const settingsTabs = [
    { id: "presets", label: "Agent 预设", group: "创作", keywords: "专家 预设 默认 创作模式 对标 迭代" },
    { id: "connection", label: "连接与局域网", group: "系统", keywords: "主机 客户端 局域网 端口 远程 连接 密钥" },
    { id: "models", label: "模型与 API", group: "模型", keywords: "模型 API KEY Base URL 上下文 输出 服务商" },
    { id: "knowledge", label: "知识库", group: "知识", keywords: "知识库 文档 文件夹 导入 检索 长期记忆" },
    { id: "skills", label: "Skills", group: "创作", keywords: "技能 规则 换皮 剧本生成 启用 关闭" },
    { id: "training", label: "训练中心", group: "学习", keywords: "训练 样本 Gold 审核 回归 发布" },
    { id: "learning", label: "自主学习", group: "学习", keywords: "新闻 热点 平台 登录 自动学习" },
    { id: "archive", label: "归档会话", group: "会话", keywords: "归档 恢复 会话 历史" },
    { id: "runs", label: "运行轨迹", group: "系统", keywords: "监控 运行 记录 轨迹 日志 工具调用" },
    ...(runtime?.buildVariant === "test"
      ? [{ id: "maintenance", label: "数据与维护", group: "系统", keywords: "备份 恢复 数据目录 日志目录 诊断 导出 清理" }]
      : [])
  ];
  const normalizedSettingsQuery = settingsQuery.trim().toLowerCase();
  const visibleSettingsTabs = normalizedSettingsQuery
    ? settingsTabs.filter((item) => (
        `${item.label} ${item.group} ${item.keywords}`.toLowerCase().includes(normalizedSettingsQuery)
      ))
    : settingsTabs;
  const settingsTrajectory = useMemo(
    () => buildMonitorTrajectory(
      conversation?.messages || [],
      skills,
      logs,
      conversation?.id
    ),
    [conversation?.messages, skills, logs, conversation?.id]
  );

  useEffect(() => {
    if (initialTab) setTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    window.inkScript.system.info().then(setSystemInfo).catch(() => setSystemInfo(null));
  }, []);

  useEffect(() => {
    if (!normalizedSettingsQuery) return;
    if (visibleSettingsTabs.some((item) => item.id === tab)) return;
    if (visibleSettingsTabs[0]) setTab(visibleSettingsTabs[0].id);
  }, [normalizedSettingsQuery, tab]);

  const runMaintenance = async (key, action, successText) => {
    setMaintenanceBusy(key);
    setMaintenanceMessage("");
    try {
      const result = await action();
      setMaintenanceMessage(
        typeof successText === "function"
          ? successText(result)
          : `${successText}${result?.path ? `：${result.path}` : ""}`
      );
    } catch (error) {
      setMaintenanceMessage(`${successText}失败：${error.message}`);
    } finally {
      setMaintenanceBusy("");
    }
  };

  const loadArchived = async () => {
    const params = new URLSearchParams({ archived: "1" });
    if (currentWorkspaceId) params.set("workspaceId", currentWorkspaceId);
    setArchived(await api(`/api/conversations?${params.toString()}`));
  };

  useEffect(() => {
    loadArchived().catch(() => {});
  }, [currentWorkspaceId]);

  useEffect(() => {
    const preset = existing || providerPresets[providerId] || providerPresets.custom;
    setForm({ ...preset, apiKey: "" });
  }, [providerId, existing?.id]);

  const save = async () => {
    try {
      await window.inkScript.models.save(form);
      const result = await window.inkScript.models.list();
      setModels(result);
      setLocalMessage("API 已使用系统加密保存");
    } catch (error) {
      setLocalMessage(error.message);
    }
  };

  const testConnection = async () => {
    setTesting(true);
    setLocalMessage("正在测试模型连通性…");
    try {
      const result = await window.inkScript.models.test(form);
      setLocalMessage(`连接成功 · ${result.latencyMs}ms · ${result.model} · 返回：${result.sample}`);
    } catch (error) {
      if (/自签名证书/.test(error.message)) {
        setForm((current) => ({ ...current, allowInsecureTls: true }));
        setLocalMessage("检测到自签名证书，已自动勾选“允许自签名证书”，请再次测试并保存。");
      } else {
        setLocalMessage(`连接失败：${error.message}`);
      }
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="dialog-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="settings-dialog">
        <div className="dialog-head">
          <div>
            <strong>
              设置
              {runtime?.buildVariant === "test" && <em className="settings-test-badge">测试版</em>}
            </strong>
            <span>Agent 预设、模型、知识库、Skills 和归档会话 · v{runtime?.appVersion || "0.0.0"}</span>
          </div>
          <button onClick={onClose}><Icon name="close" /></button>
        </div>
        <div className="settings-layout">
          <nav className="settings-tabs">
            {runtime?.buildVariant === "test" && (
              <label className="settings-search">
                <Icon name="search" />
                <input
                  value={settingsQuery}
                  onChange={(event) => setSettingsQuery(event.target.value)}
                  placeholder="搜索设置"
                />
              </label>
            )}
            {visibleSettingsTabs.length === 0 && (
              <p className="settings-search-empty">没有匹配的设置</p>
            )}
            {visibleSettingsTabs.map((item) => (
              <button
                key={item.id}
                className={tab === item.id ? "active" : ""}
                onClick={() => setTab(item.id)}
              >
                {item.label}
              </button>
            ))}
          </nav>
          <section className="settings-content">
            {tab === "presets" && (
              <div className="settings-section">
                <div className="settings-section-head">
                  <strong>Agent 预设</strong>
                  <span>新建对话时默认使用</span>
                </div>
                <div className="preset-grid">
                  {presets.map((preset) => (
                    <article key={preset.id} className={defaultPresetId === preset.id ? "active" : ""}>
                      <Icon name="preset" />
                      <strong>{preset.name}</strong>
                      <p>{preset.description}</p>
                      <div className="preset-card-actions">
                        <button className="primary-button" onClick={() => onStart?.(preset.id)}>
                          使用此专家
                        </button>
                        <button
                          className="secondary-button"
                          onClick={() => setDefaultPresetId(preset.id)}
                          disabled={defaultPresetId === preset.id}
                        >
                          {defaultPresetId === preset.id ? "当前默认" : "设为默认"}
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              </div>
            )}

            {tab === "models" && (
              <div className="settings-section">
                <div className="model-layout">
                  <div className="provider-list">
                    {Object.values(providerPresets).map((provider) => (
                      <button key={provider.id} className={providerId === provider.id ? "active" : ""} onClick={() => setProviderId(provider.id)}>
                        <strong>{provider.name}</strong>
                        <span>{models.providers.find((item) => item.id === provider.id)?.model || provider.model}</span>
                      </button>
                    ))}
                  </div>
                  <div className="model-form">
                    <label>配置名称<input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
                    <label>API Base URL<input value={form.baseUrl} onChange={(event) => setForm({ ...form, baseUrl: event.target.value })} /></label>
                    <label>模型名称<input value={form.model} onChange={(event) => setForm({ ...form, model: event.target.value })} /></label>
                    <div className="field-grid">
                      <label>
                        上下文上限
                        <input
                          type="number"
                          min="8000"
                          step="1000"
                          value={form.contextWindow || 128000}
                          onChange={(event) => setForm({ ...form, contextWindow: Number(event.target.value) })}
                        />
                      </label>
                      <label>
                        最大输出
                        <input
                          type="number"
                          min="1024"
                          step="1024"
                          value={form.maxOutputTokens || 16384}
                          onChange={(event) => setForm({ ...form, maxOutputTokens: Number(event.target.value) })}
                        />
                      </label>
                    </div>
                    <label>API Key<input type="password" value={form.apiKey} onChange={(event) => setForm({ ...form, apiKey: event.target.value })} placeholder="使用系统加密保存" /></label>
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={Boolean(form.allowInsecureTls)}
                        onChange={(event) => setForm({ ...form, allowInsecureTls: event.target.checked })}
                      />
                      允许自签名证书
                    </label>
                    <div className="form-actions">
                      <button className="primary-button" onClick={save}>保存 API</button>
                      <button className="secondary-button" onClick={testConnection} disabled={testing}>
                        {testing ? "测试中…" : "测试连通性"}
                      </button>
                      {models.current && <button className="secondary-button" onClick={async () => {
                        const result = await window.inkScript.models.select(providerId);
                        setModels({ ...models, current: result.current });
                      }}>设为当前模型</button>}
                    </div>
                    {localMessage && <p>{localMessage}</p>}
                  </div>
                </div>
              </div>
            )}

            {tab === "connection" && <ConnectionSettings runtime={runtime} />}

            {tab === "knowledge" && <KnowledgeView workspaceId={workspaceId} embedded />}
            {tab === "skills" && (
              <SkillsView
                skills={skills}
                onToggle={onToggleSkill}
                onReload={async () => {
                  setSkills(await api("/api/skills"));
                  setAudit(await api("/api/audit"));
                }}
              />
            )}

            {tab === "training" && (
              <TrainingCenter canReview={runtime?.connection?.mode === "host"} />
            )}

            {tab === "learning" && <LearningView workspaceId={workspaceId} />}

            {tab === "archive" && (
              <div className="settings-section">
                <div className="settings-section-head">
                  <strong>已归档会话</strong>
                  <span>{archived.length} 条</span>
                </div>
                <div className="archive-list">
                  {archived.length === 0 && <p>当前工作区没有归档会话。</p>}
                  {archived.map((conversation) => (
                    <article key={conversation.id}>
                      <div>
                        <strong>{conversation.title}</strong>
                        <span>{conversation.preset_name} · {new Date(conversation.archived_at).toLocaleString()}</span>
                      </div>
                      <button
                        className="secondary-button"
                        onClick={async () => {
                          await api(`/api/conversations/${conversation.id}`, {
                            method: "PATCH",
                            body: { archived: false }
                          });
                          await loadArchived();
                        }}
                      >
                        恢复
                      </button>
                    </article>
                  ))}
                </div>
              </div>
            )}

            {tab === "runs" && (
              <div className="settings-section monitor-settings-section">
                <MonitorTrajectoryCard
                  trajectory={settingsTrajectory}
                  runCount={logs.filter((log) => log.target_id === conversation?.id).length}
                  embedded
                />
              </div>
            )}

            {runtime?.buildVariant === "test" && tab === "maintenance" && (
              <div className="settings-section maintenance-settings">
                <div className="settings-section-head">
                  <strong>数据与维护</strong>
                  <span>{runtime?.buildVariant === "test" ? "测试版功能" : "本地数据维护"}</span>
                </div>
                <div className="maintenance-grid">
                  <button
                    onClick={() => runMaintenance("data", () => window.inkScript.system.openDirectory("data"), "已打开数据目录")}
                  >
                    <Icon name="knowledge" />
                    <strong>打开数据目录</strong>
                    <span>数据库、知识库、训练数据</span>
                  </button>
                  <button
                    onClick={() => runMaintenance("logs", () => window.inkScript.system.openDirectory("logs"), "已打开日志目录")}
                  >
                    <Icon name="runs" />
                    <strong>打开日志目录</strong>
                    <span>启动日志和运行日志</span>
                  </button>
                  <button
                    onClick={() => runMaintenance("backup", () => window.inkScript.system.backupNow(), "数据备份完成")}
                    disabled={maintenanceBusy === "backup"}
                  >
                    <Icon name="archive" />
                    <strong>{maintenanceBusy === "backup" ? "正在备份…" : "立即备份数据"}</strong>
                    <span>把数据库和知识库复制到 backup 目录</span>
                  </button>
                  <button
                    onClick={() => runMaintenance("backup-open", () => window.inkScript.system.openDirectory("backups"), "已打开备份目录")}
                  >
                    <Icon name="workspace" />
                    <strong>打开备份目录</strong>
                    <span>查看本地备份</span>
                  </button>
                  <button
                    onClick={() => runMaintenance("diagnostics", () => window.inkScript.system.exportDiagnostics(), "诊断信息导出完成")}
                    disabled={maintenanceBusy === "diagnostics"}
                  >
                    <Icon name="file" />
                    <strong>{maintenanceBusy === "diagnostics" ? "正在导出…" : "导出诊断信息"}</strong>
                    <span>版本、平台、连接模式和路径，不含密钥</span>
                  </button>
                  <button
                    onClick={() => runMaintenance("diagnostics-open", () => window.inkScript.system.openDirectory("diagnostics"), "已打开诊断目录")}
                  >
                    <Icon name="info" />
                    <strong>打开诊断目录</strong>
                    <span>查看导出的诊断文件</span>
                  </button>
                </div>
                {maintenanceMessage && <p className="maintenance-message">{maintenanceMessage}</p>}
                <div className="maintenance-paths">
                  <div><span>数据目录</span><code>{systemInfo?.paths?.data || "读取中"}</code></div>
                  <div><span>日志目录</span><code>{systemInfo?.paths?.logs || "读取中"}</code></div>
                  <div><span>备份目录</span><code>{systemInfo?.paths?.backups || "读取中"}</code></div>
                </div>
              </div>
            )}
          </section>
        </div>
        <div className="runtime-card">
          <strong>运行环境</strong>
          <span>{runtime ? `${runtime.platform} · ${runtime.mode} · v${runtime.appVersion}` : "连接中"}</span>
        </div>
      </div>
    </div>
  );
}

function DramaNewsCard({ item, index, label }) {
  const [imageFailed, setImageFailed] = useState(false);
  const mark = Array.from(item.source || "短剧").slice(0, 2).join("");
  const showImage = Boolean(item.image) && !imageFailed;
  return (
    <a
      className="drama-news-item"
      style={{ "--i": index }}
      href={item.url}
      target="_blank"
      rel="noreferrer"
    >
      <div className={`drama-news-thumb ${showImage ? "has-image" : ""}`}>
        {showImage ? (
          <img
            src={item.image}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            onError={() => setImageFailed(true)}
          />
        ) : (
          <>
            <strong>{mark}</strong>
            <span>{label}</span>
          </>
        )}
      </div>
      <div className="drama-news-copy">
        <div className="drama-news-meta">
          <span>{item.source || "公开资讯"}</span>
          <small>最新发现</small>
        </div>
        <h3>{item.title}</h3>
        {item.summary && <p>{item.summary}</p>}
        <em>阅读原文</em>
      </div>
    </a>
  );
}

function DramaNewsColumn({ title, label, items, emptyText }) {
  return (
    <section className="drama-news-column">
      <header className="drama-news-column-head">
        <h2>{title}</h2>
        <span>{label}</span>
      </header>
      <div className="drama-news-list">
        {items.map((item, index) => (
          <DramaNewsCard key={item.url} item={item} index={index} label={label} />
        ))}
        {items.length === 0 && <div className="drama-news-empty">{emptyText}</div>}
      </div>
    </section>
  );
}

function NewsView() {
  const [feed, setFeed] = useState({ hot: [], insights: [], fetchedAt: null });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadFeed = async (force = false) => {
    setBusy(true);
    setError("");
    try {
      const data = force
        ? await window.inkScript.news.refresh()
        : await window.inkScript.news.list();
      setFeed({
        hot: data.hot || [],
        insights: data.insights || [],
        fetchedAt: data.fetchedAt || null
      });
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    loadFeed(false).catch(() => {});
  }, []);

  return (
    <section className="drama-news-workspace">
      <header className="drama-news-hero">
        <div>
          <span>热点短剧 · 实时更新</span>
          <h1>热点短剧<br /><em>正在发生。</em></h1>
          <p>只收录热门短剧、平台榜单、题材趋势和爆款拆解。</p>
        </div>
        <div className="drama-news-actions">
          <button onClick={() => loadFeed(true)} disabled={busy}>
            {busy ? "抓取中…" : "刷新爬取"}
          </button>
          <small>{feed.fetchedAt ? `更新于 ${new Date(feed.fetchedAt).toLocaleString("zh-CN")}` : "等待首次抓取"}</small>
        </div>
      </header>

      {error && <div className="drama-news-error">{error}</div>}

      <div className="drama-news-columns">
        <DramaNewsColumn
          title="热门短剧"
          label="HOT"
          items={feed.hot}
          emptyText="暂无热门短剧结果。"
        />
        <DramaNewsColumn
          title="爆款拆解"
          label="INSIGHT"
          items={feed.insights}
          emptyText="暂无趋势和拆解内容。"
        />
      </div>
    </section>
  );
}

function LearningView({ workspaceId }) {
  const [connectors, setConnectors] = useState([]);
  const [platforms, setPlatforms] = useState([]);
  const [loginStatus, setLoginStatus] = useState([]);
  const [checkingLogin, setCheckingLogin] = useState(false);
  const [learningState, setLearningState] = useState({});
  const [selectedId, setSelectedId] = useState("douyin");
  const [message, setMessage] = useState("");
  const [scanning, setScanning] = useState(false);
  const [form, setForm] = useState({
    id: "douyin",
    platform: "抖音",
    apiUrl: "",
    apiKey: "",
    authType: "bearer",
    itemsPath: "data.list",
    titleField: "title",
    summaryField: "summary",
    scoreField: "rank",
    fullTextField: "full_text",
    enabled: true
  });
  const [manualTitle, setManualTitle] = useState("");
  const [manualText, setManualText] = useState("");

  const load = async () => {
    const [items, platformItems, state, statusItems] = await Promise.all([
      window.inkScript.learning.list(),
      window.inkScript.learning.platforms(),
      window.inkScript.learning.state(),
      window.inkScript.learning.loginStatus()
    ]);
    setConnectors(items);
    setPlatforms(platformItems);
    setLoginStatus(statusItems);
    setLearningState(state);
    setScanning(Boolean(state.running));
    const existing = items.find((item) => item.id === selectedId);
    if (existing) setForm({ ...existing, apiKey: "" });
  };

  useEffect(() => {
    load().catch((error) => setMessage(error.message));
  }, []);

  useEffect(() => {
    const timer = setInterval(() => {
      window.inkScript.learning.state()
        .then((state) => {
          setLearningState(state);
          if (!state.running) setScanning(false);
        })
        .catch(() => {});
    }, 12000);
    return () => clearInterval(timer);
  }, []);

  const choosePlatform = (platform) => {
    const existing = connectors.find((item) => item.id === platform.id);
    setSelectedId(platform.id);
    setForm(existing
      ? { ...existing, apiKey: "" }
      : {
          ...platform,
          apiKey: "",
          authType: "bearer",
          titleField: "title",
          summaryField: "summary",
          scoreField: "rank",
          fullTextField: "full_text",
          enabled: true
        });
  };

  const scanPublicWeb = async () => {
    setScanning(true);
    setMessage("正在扫描公开平台并整理热门短剧…");
    try {
      const result = await window.inkScript.learning.discover(workspaceId);
      setLearningState(await window.inkScript.learning.state());
      setMessage(`扫描完成，发现 ${result.discoveredCount || 0} 条，生成 ${result.imported.length} 张分析卡`);
    } catch (error) {
      setMessage(error.message);
      setLearningState(await window.inkScript.learning.state());
    } finally {
      setScanning(false);
    }
  };

  const openLogin = async (platformId) => {
    try {
      const result = await window.inkScript.learning.openLogin(platformId);
      setMessage(`已使用 Microsoft Edge 打开${result.name}，请扫码登录，完成后点击“刷新登录状态”`);
      for (const delay of [5000, 15000, 30000]) {
        setTimeout(() => {
          window.inkScript.learning.loginStatus()
            .then(setLoginStatus)
            .catch(() => {});
        }, delay);
      }
    } catch (error) {
      setMessage(error.message);
    }
  };

  const refreshLoginStatus = async () => {
    setCheckingLogin(true);
    try {
      const statusItems = await window.inkScript.learning.loginStatus();
      setLoginStatus(statusItems);
      const loggedIn = statusItems.filter((item) => item.loggedIn);
      setMessage(loggedIn.length
        ? `已检测到登录：${loggedIn.map((item) => item.name).join("、")}`
        : "当前没有检测到已登录的平台账户");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setCheckingLogin(false);
    }
  };

  const save = async () => {
    try {
      await window.inkScript.learning.save({ ...form, workspaceId });
      setMessage("平台 API 配置已加密保存");
      await load();
    } catch (error) {
      setMessage(error.message);
    }
  };

  const run = async () => {
    setMessage("正在拉取并分析榜单…");
    try {
      const result = await window.inkScript.learning.run(form.id, workspaceId);
      setMessage(`分析完成，已生成 ${result.imported.length} 份爆款研究文档`);
    } catch (error) {
      setMessage(error.message);
    }
  };

  return (
    <div className="settings-section">
      <div className="settings-section-head">
        <strong>全网热门短剧</strong>
        <span>{learningState.lastScanAt ? `上次扫描 ${new Date(learningState.lastScanAt).toLocaleString()}` : "等待首次扫描"}</span>
      </div>

      <div className="learning-command">
        <div className="learning-command-copy">
          <span className="learning-kicker">AUTO RESEARCH</span>
          <h2>爆款追踪</h2>
          <p>自动检索公开榜单、新闻与拆解内容，提取题材、钩子、冲突、反转和留存机制，写入知识库。</p>
        </div>
        <button className="primary-button learning-scan-button" onClick={scanPublicWeb} disabled={scanning}>
          <Icon name="search" />
          {scanning ? "扫描中…" : "立即全网扫描"}
        </button>
      </div>

      <div className="learning-stats">
        <article>
          <span>发现来源</span>
          <strong>{learningState.lastDiscoveredCount || 0}</strong>
          <small>公开网页与榜单</small>
        </article>
        <article>
          <span>知识卡</span>
          <strong>{learningState.lastResultCount || 0}</strong>
          <small>写入长期记忆</small>
        </article>
        <article>
          <span>自动周期</span>
          <strong>6h</strong>
          <small>启动后自动运行</small>
        </article>
      </div>

      {message && <div className="learning-message">{message}</div>}

      <div className="learning-section">
        <div className="learning-section-title">
          <div>
            <strong>平台账户</strong>
            <span>可选登录，用于访问登录后可见的榜单与页面</span>
          </div>
          <button className="secondary-button compact-button" onClick={refreshLoginStatus} disabled={checkingLogin}>
            {checkingLogin ? "检测中…" : "刷新登录状态"}
          </button>
        </div>
        <div className="platform-login-grid">
          {platforms.map((platform) => {
            const status = loginStatus.find((item) => item.id === platform.id);
            return (
              <button key={platform.id} onClick={() => openLogin(platform.id)}>
                <span>{platform.name}</span>
                <small className={status?.loggedIn ? "login-on" : "login-off"}>
                  {status?.loggedIn ? "已登录" : "未登录"} · 网页登录
                </small>
              </button>
            );
          })}
        </div>
      </div>

      <div className="learning-section">
        <div className="learning-section-title">
          <div>
            <strong>最近发现</strong>
            <span>{learningState.lastItems?.length ? `${learningState.lastItems.length} 条公开来源` : "完成扫描后显示"}</span>
          </div>
        </div>
        <div className="learning-feed">
          {(learningState.lastItems || []).map((item, index) => (
            <a key={`${item.url}-${index}`} href={item.url} target="_blank" rel="noreferrer">
              <span>{String(index + 1).padStart(2, "0")}</span>
              <div>
                <strong>{item.title}</strong>
                <p>{item.summary || "已发现公开页面，详细机制已写入知识库分析卡。"}</p>
              </div>
              <small>{item.discoveryScore >= 12 ? "高相关" : "相关"}</small>
            </a>
          ))}
          {!learningState.lastItems?.length && (
            <div className="learning-empty">
              <Icon name="search" />
              <strong>尚未扫描</strong>
              <span>点击“立即全网扫描”开始建立第一批爆款知识。</span>
            </div>
          )}
        </div>
      </div>

      <details className="learning-details">
        <summary>手动导入剧本或剧情文本</summary>
        <div className="manual-learning">
          <div>
            <strong>粘贴剧本自动理解</strong>
            <span>只保存结构化分析卡，不上传或公开原稿。</span>
          </div>
          <input value={manualTitle} onChange={(event) => setManualTitle(event.target.value)} placeholder="作品名称" />
          <textarea value={manualText} onChange={(event) => setManualText(event.target.value)} placeholder="粘贴完整剧本、分集大纲或剧情文本…" />
          <button
            className="primary-button"
            onClick={async () => {
              if (!manualText.trim()) return;
              setMessage("正在理解剧本并写入知识库…");
              try {
                const result = await api("/api/learning/analyze", {
                  method: "POST",
                  body: {
                    workspaceId,
                    platform: "手动导入",
                    items: [{
                      title: manualTitle.trim() || "手动导入热门短剧",
                      summary: manualText.slice(0, 800),
                      fullText: manualText,
                      metrics: "手动导入",
                      rightsStatus: "user_provided",
                      allowedUse: "full"
                    }]
                  }
                });
                setMessage(`理解完成，生成 ${result.imported.length} 张知识卡`);
                setManualText("");
              } catch (error) {
                setMessage(error.message);
              }
            }}
          >
            理解剧本并写入知识库
          </button>
        </div>
      </details>

      <details className="learning-details">
        <summary>高级配置：自有数据接口</summary>
        <div className="learning-layout advanced">
          <div className="provider-list">
            {[
              { id: "douyin", platform: "抖音" },
              { id: "hongguo", platform: "红果" },
              { id: "fanqie", platform: "番茄小说" },
              { id: "kuaishou", platform: "快手" },
              { id: "wechat-video", platform: "视频号" },
              { id: "bilibili", platform: "B站" },
              { id: "other", platform: "其他平台" }
            ].map((platform) => (
              <button key={platform.id} className={selectedId === platform.id ? "active" : ""} onClick={() => choosePlatform({ ...platform, apiUrl: "", itemsPath: "data.list" })}>
                <strong>{platform.platform}</strong>
                <span>{connectors.find((item) => item.id === platform.id)?.hasApiKey ? "接口已配置" : "可选"}</span>
              </button>
            ))}
          </div>
          <div className="model-form">
            <label>API URL<input value={form.apiUrl} onChange={(event) => setForm({ ...form, apiUrl: event.target.value })} placeholder="仅自有接口需要" /></label>
            <label>API Key<input type="password" value={form.apiKey} onChange={(event) => setForm({ ...form, apiKey: event.target.value })} placeholder={form.hasApiKey ? "已保存，留空保持不变" : "仅自有接口需要"} /></label>
            <label>鉴权方式
              <select value={form.authType} onChange={(event) => setForm({ ...form, authType: event.target.value })}>
                <option value="bearer">Bearer Token</option>
                <option value="x-api-key">X-API-Key</option>
                <option value="none">无鉴权</option>
              </select>
            </label>
            <label>榜单数组路径<input value={form.itemsPath} onChange={(event) => setForm({ ...form, itemsPath: event.target.value })} placeholder="data.list" /></label>
            <div className="field-grid">
              <label>标题字段<input value={form.titleField} onChange={(event) => setForm({ ...form, titleField: event.target.value })} /></label>
              <label>简介字段<input value={form.summaryField} onChange={(event) => setForm({ ...form, summaryField: event.target.value })} /></label>
              <label>热度字段<input value={form.scoreField} onChange={(event) => setForm({ ...form, scoreField: event.target.value })} /></label>
            </div>
            <label className="checkbox-row">
              <input type="checkbox" checked={form.enabled} onChange={(event) => setForm({ ...form, enabled: event.target.checked })} />
              启用自动分析
            </label>
            <div className="form-actions">
              <button className="secondary-button" onClick={save}>保存配置</button>
              <button className="primary-button" onClick={run}>运行接口</button>
            </div>
          </div>
        </div>
      </details>
    </div>
  );
}

function parseJson(value, fallback = {}) {
  try {
    return JSON.parse(value || "");
  } catch {
    return fallback;
  }
}

function extractPersistentRequirements(messages) {
  const ignored = /^(继续|确认|对|开始|好了|已上传|保留|再换|B|方案一|方案二|\d+)$/i;
  const instructionPattern = /(需要|要|不要|不能|必须|全部|所有|每句|每集|改成|换成|更改|修改|保留|统一|输出|对话|人名|地名|店名|职业|道具|家具|衣服|颜色|风格|格式|不加|不要加|删除|增加|添加|按照|参考|例如|比如)/;
  const seen = new Set();
  return (messages || [])
    .filter((message) => message.role === "user")
    .map((message) => String(message.content || "").trim())
    .filter((content) => (
      content.length >= 5
      && content.length <= 1500
      && !ignored.test(content)
      && instructionPattern.test(content)
    ))
    .filter((content) => {
      if (seen.has(content)) return false;
      seen.add(content);
      return true;
    })
    .slice(-16);
}

function estimateTokens(value) {
  const text = String(value || "");
  const cjk = (text.match(/[\u3400-\u9fff]/g) || []).length;
  const latin = text
    .replace(/[\u3400-\u9fff]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .length;
  return Math.max(0, Math.ceil(cjk * 1.05 + latin * 1.3));
}

function formatTokenCount(value) {
  const number = Number(value) || 0;
  if (number >= 1000000) return `${(number / 1000000).toFixed(1)}M`;
  if (number >= 10000) return `${(number / 1000).toFixed(1)}K`;
  return number.toLocaleString("zh-CN");
}

function messageUsage(message) {
  const metadata = parseJson(message?.metadata_json, {});
  const usage = metadata.usage || metadata.tokenUsage || {};
  const promptCacheRead = Number(
    usage.cacheReadTokens
    ?? usage.cache_read_input_tokens
    ?? usage.prompt_cache_hit_tokens
    ?? 0
  );
  const promptTotal = Number(usage.inputTokens ?? usage.input_tokens ?? usage.prompt_tokens ?? 0);
  const uncachedInput = Number(
    usage.uncachedInputTokens
    ?? usage.prompt_cache_miss_tokens
    ?? Math.max(0, promptTotal - promptCacheRead)
  );
  return {
    uncachedInputTokens: Number.isFinite(uncachedInput) ? uncachedInput : 0,
    outputTokens: Number(usage.outputTokens ?? usage.output_tokens ?? usage.completion_tokens ?? 0),
    cacheReadTokens: Number.isFinite(promptCacheRead) ? promptCacheRead : 0
  };
}

function buildMonitorTrajectory(messages, skills, logs, conversationId) {
  const skillMap = new Map(skills.map((skill) => [skill.id, skill.name]));
  const conversationLogs = logs.filter((log) => log.target_id === conversationId);
  const turns = [];
  for (const message of messages) {
    if (message.role === "user") {
      turns.push({
        id: message.id,
        prompt: message.content,
        answer: "",
        tools: []
      });
      continue;
    }
    if (message.role !== "assistant" || !turns.length) continue;
    const turn = turns.at(-1);
    turn.answer = message.content;
    const selectedSkills = parseJson(message.skill_ids_json, []);
    const metadata = parseJson(message.metadata_json, {});
    turn.tools.push(
      ...selectedSkills.map((skillId) => ({
        id: `skill-${message.id}-${skillId}`,
        label: skillMap.get(skillId) || skillId
      }))
    );
    turn.tools.push(
      ...conversationLogs
        .filter((log) => log.action === "conversation.message" && log.created_at <= message.created_at)
        .slice(-2)
        .map((log) => ({
          id: `log-${message.id}-${log.id}`,
          label: "conversation.message"
        }))
    );
    turn.tools.push(
      ...(Array.isArray(metadata.toolCalls) ? metadata.toolCalls : []).map((tool, index) => ({
        id: `tool-${message.id}-${index}`,
        label: `工具：${tool.name || "unknown"}${tool.ok === false ? "（失败）" : ""}`
      }))
    );
  }
  return turns.slice(-14).reverse();
}

function MonitorTrajectoryCard({ trajectory, runCount, embedded = false }) {
  return (
    <article className={`monitor-card monitor-trajectory-card ${embedded ? "embedded" : ""}`}>
      <div className="monitor-card-head">
        <h3>运行轨迹</h3>
        <span>{trajectory.length} 个回合 · {runCount} 条运行事件</span>
      </div>
      <div className="monitor-trajectory">
        {trajectory.map((turn) => (
          <div key={turn.id} className="monitor-turn">
            <div className="monitor-turn-head"><i /> <strong>{turn.prompt.slice(0, 90) || "空输入"}</strong></div>
            {turn.answer && <p>{turn.answer.slice(0, 140)}</p>}
            {turn.tools.length > 0 && (
              <div className="monitor-turn-tools">
                {turn.tools.slice(-8).map((tool) => <span key={tool.id}>{tool.label}</span>)}
              </div>
            )}
          </div>
        ))}
        {trajectory.length === 0 && <div className="monitor-trajectory-empty">当前会话还没有运行轨迹。</div>}
      </div>
    </article>
  );
}

function MonitorView({ conversation, models, skills, logs, onRefresh }) {
  const messages = conversation?.messages || [];
  const currentModel = models.providers.find((provider) => provider.id === models.current);
  const [effort, setEffort] = useState(
    () => window.localStorage.getItem("inkScript:reasoning-effort") || "medium"
  );
  const [savedEffort, setSavedEffort] = useState(effort);
  const [refreshing, setRefreshing] = useState(false);

  const usage = useMemo(() => {
    let input = 0;
    let fallbackInput = 0;
    let output = 0;
    let cache = 0;
    let hasRealUsage = false;
    for (const message of messages) {
      const real = messageUsage(message);
      const estimated = estimateTokens(message.content);
      if (real.uncachedInputTokens || real.outputTokens || real.cacheReadTokens) {
        hasRealUsage = true;
      }
      if (message.role === "user") {
        fallbackInput += estimated;
      } else if (message.role === "assistant") {
        input += real.uncachedInputTokens;
        output += real.outputTokens || estimated;
        cache += real.cacheReadTokens;
      }
    }
    if (!hasRealUsage) input = fallbackInput;
    const billed = input + cache;
    return {
      input,
      output,
      cache,
      total: billed + output,
      cacheHit: billed ? Math.min(100, Math.round((cache / billed) * 100)) : 0,
      hasRealUsage
    };
  }, [messages, currentModel?.contextWindow]);

  const context = useMemo(() => {
    const lastAssistant = [...messages].reverse().find((message) => message.role === "assistant");
    const selectedSkills = parseJson(lastAssistant?.skill_ids_json, []);
    const systemTokens = 640;
    const toolsTokens = Math.min(2400, selectedSkills.length * 180);
    const messageTokens = messages.reduce((sum, message) => sum + estimateTokens(message.content), 0);
    const usedTokens = systemTokens + toolsTokens + messageTokens;
    const windowTokens = Number(currentModel?.contextWindow || 128000);
    const percent = Math.min(100, Math.round((usedTokens / windowTokens) * 100));
    return {
      systemTokens,
      toolsTokens,
      messageTokens,
      usedTokens,
      windowTokens,
      percent
    };
  }, [messages, currentModel?.contextWindow]);

  const trajectory = useMemo(
    () => buildMonitorTrajectory(messages, skills, logs, conversation?.id),
    [messages, skills, logs, conversation?.id]
  );

  const refresh = async () => {
    if (!onRefresh || refreshing) return;
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  if (!conversation) {
    return (
      <section className="monitor-workspace">
        <div className="monitor-empty">
          <strong>暂无会话数据</strong>
          <span>先打开一个会话，再查看 Token、上下文和运行轨迹。</span>
        </div>
      </section>
    );
  }

  return (
    <section className="monitor-workspace">
      <header className="monitor-hero">
        <div>
          <span className="monitor-kicker">USAGE / TRAJECTORY / EFFORT</span>
          <h1>看得见每一次<br /><em>思考的成本。</em></h1>
          <p>{conversation.title} · {currentModel?.name || "未选择模型"}</p>
        </div>
        <button className="monitor-refresh" onClick={refresh} disabled={refreshing}>
          {refreshing ? "刷新中…" : "刷新"}
        </button>
      </header>

      <div className="monitor-grid">
        <article className="monitor-card monitor-token-card">
          <div className="monitor-card-head">
            <h3>TOKEN 用量</h3>
            <span>{usage.hasRealUsage ? "真实运行数据" : "本地估算"}</span>
          </div>
          <div className="monitor-token-grid">
            <div><strong>{formatTokenCount(usage.input)}</strong><span>输入</span></div>
            <div><strong>{formatTokenCount(usage.output)}</strong><span>输出</span></div>
            <div><strong>{formatTokenCount(usage.cache)}</strong><span>缓存读取</span></div>
            <div><strong>{formatTokenCount(usage.total)}</strong><span>总计</span></div>
          </div>
          <div className="monitor-cache-row">
            <span>缓存命中率</span>
            <div><i style={{ width: `${usage.cacheHit}%` }} /></div>
            <strong>{usage.cacheHit}%</strong>
          </div>
        </article>

        <article className="monitor-card monitor-context-card">
          <div className="monitor-card-head">
            <h3>上下文占用</h3>
            <span>实时估算</span>
          </div>
          <div className="monitor-context-summary">
            <span>已用 {context.percent}%</span>
            <strong>~{formatTokenCount(context.usedTokens)} / {formatTokenCount(context.windowTokens)}</strong>
          </div>
          <div className="monitor-context-bar">
            <i className="system" style={{ width: `${Math.max(2, (context.systemTokens / context.windowTokens) * 100)}%` }} />
            <i className="tools" style={{ width: `${Math.max(2, (context.toolsTokens / context.windowTokens) * 100)}%` }} />
            <i className="messages" style={{ width: `${Math.max(2, (context.messageTokens / context.windowTokens) * 100)}%` }} />
          </div>
          <div className="monitor-context-rows">
            <div><i className="system" /><span>系统提示</span><strong>~{formatTokenCount(context.systemTokens)}</strong></div>
            <div><i className="tools" /><span>Skills</span><strong>~{formatTokenCount(context.toolsTokens)}</strong></div>
            <div><i className="messages" /><span>对话</span><strong>~{formatTokenCount(context.messageTokens)}</strong></div>
          </div>
        </article>

        <article className="monitor-card monitor-effort-card">
          <div className="monitor-card-head">
            <h3>思考强度</h3>
            <span>reasoning effort</span>
          </div>
          <div className="monitor-effort-control">
            <select value={effort} onChange={(event) => setEffort(event.target.value)}>
              <option value="low">低</option>
              <option value="medium">中</option>
              <option value="high">高</option>
              <option value="xhigh">超高</option>
            </select>
            <button
              onClick={() => {
                window.localStorage.setItem("inkScript:reasoning-effort", effort);
                setSavedEffort(effort);
              }}
            >
              应用
            </button>
          </div>
          <p className="monitor-hint">
            当前偏好：{savedEffort}。仅影响后续会话设置，不修改已经生成的内容。
          </p>
        </article>
      </div>

      <MonitorTrajectoryCard
        trajectory={trajectory}
        runCount={logs.filter((log) => log.target_id === conversation.id).length}
      />
    </section>
  );
}

function RunsView({ logs, embedded = false }) {
  return (
    <section className={`page-panel ${embedded ? "embedded" : ""}`}>
      <div className="page-heading">
        <div>
          <h1>运行记录</h1>
          <p>记录 Agent 识别的模式、调用 Skills 和会话操作。</p>
        </div>
        <span>{logs.length} 条</span>
      </div>
      <div className="run-list">
        {logs.map((log) => (
          <article key={log.id}>
            <span>{new Date(log.created_at).toLocaleTimeString()}</span>
            <strong>{log.actor}</strong>
            <span>{log.action}</span>
            <code>{log.target_id || "-"}</code>
          </article>
        ))}
      </div>
    </section>
  );
}
