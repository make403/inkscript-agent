import { app, BrowserWindow, session } from "electron";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import {
  NEWS_LIMITS,
  SeenStore,
  dedupeNewsItems,
  runPool,
  titleKey
} from "./news-utils.mjs";

/*
 * 热点采集分两条线：
 * 1. Electron 隐藏窗口跑公开搜索，失败一个来源不影响整轮扫描；
 * 2. 用户登录的平台复用本机 Edge 的调试会话，避免在应用内保存账号密码。
 */
const partition = "persist:inkScript-learning";

// 跨次已见存储：与新闻缓存同在 userData 下的 JSON 文件（采集器在主进程，
// SQLite 由后端进程独占，故不直连 DB）。7 天内已见条目在返回前被过滤。
let seenStore = null;
function getSeenStore() {
  if (seenStore) return seenStore;
  const file = process.env.INKSCRIPT_LEARNING_SEEN_FILE
    || join(app.getPath("userData"), "learning-seen.json");
  seenStore = new SeenStore(file, { ttlDays: 7 }).load();
  return seenStore;
}
const activeWindows = new Set();
let edgeDebugPort = null;

const platformCatalog = {
  douyin: {
    name: "抖音",
    url: "https://www.douyin.com/",
    loginUrl: "https://www.douyin.com/user/self"
  },
  hongguo: {
    name: "红果短剧",
    url: "https://www.hongguo.com/",
    loginUrl: "https://www.hongguo.com/"
  },
  fanqie: {
    name: "番茄小说",
    url: "https://fanqienovel.com/",
    loginUrl: "https://fanqienovel.com/"
  },
  kuaishou: {
    name: "快手",
    url: "https://www.kuaishou.com/",
    loginUrl: "https://www.kuaishou.com/"
  },
  wechat: {
    name: "视频号",
    url: "https://channels.weixin.qq.com/",
    loginUrl: "https://channels.weixin.qq.com/"
  },
  bilibili: {
    name: "B站",
    url: "https://www.bilibili.com/",
    loginUrl: "https://passport.bilibili.com/login"
  },
  weibo: {
    name: "微博",
    url: "https://weibo.com/",
    loginUrl: "https://weibo.com/login.php"
  },
  mango: {
    name: "芒果TV",
    url: "https://www.mgtv.com/",
    loginUrl: "https://www.mgtv.com/login"
  },
  tencent: {
    name: "腾讯视频",
    url: "https://v.qq.com/",
    loginUrl: "https://v.qq.com/"
  },
  iqiyi: {
    name: "爱奇艺",
    url: "https://www.iqiyi.com/",
    loginUrl: "https://passport.iqiyi.com/apis/user/login.jsp"
  },
  youku: {
    name: "优酷",
    url: "https://www.youku.com/",
    loginUrl: "https://login.youku.com/"
  },
  xiaohongshu: {
    name: "小红书",
    url: "https://www.xiaohongshu.com/",
    loginUrl: "https://www.xiaohongshu.com/explore"
  }
};

const searchQueries = [
  "全网 热门短剧 排行 2026",
  "2026 爆款短剧 盘点 剧名",
  "红果短剧 热播榜 2026",
  "抖音短剧 热度榜 2026",
  "快手 星芒短剧 热播榜",
  "番茄小说 短剧 热门榜",
  "DataEye 短剧热力榜",
  "云合数据 短剧 排行榜",
  "微短剧 爆款 拆解 剧情 钩子",
  "短剧 题材 趋势 2026",
  "短剧 爆款原因 反转 留存",
  "短剧 爆款案例 剧情拆解",
  "视频号 短剧 热门",
  "微博 短剧 热搜 爆款"
];

const dramaNewsQueries = [
  "2026 热门短剧 排行榜",
  "热门短剧 榜单 热度",
  "红果短剧 热播榜 2026",
  "抖音短剧 热度榜 2026",
  "快手 星芒短剧 热播榜",
  "短剧 爆款 拆解 剧情",
  "短剧 题材 趋势 反转 钩子"
];

const searchEngines = [
  {
    id: "bing",
    url: (query) => `https://cn.bing.com/search?q=${encodeURIComponent(query)}&count=15&setlang=zh-cn`
  },
  {
    id: "baidu",
    url: (query) => `https://www.baidu.com/s?wd=${encodeURIComponent(query)}&rn=20`
  },
  {
    id: "sogou",
    url: (query) => `https://www.sogou.com/web?query=${encodeURIComponent(query)}`
  },
  {
    id: "so",
    url: (query) => `https://www.so.com/s?q=${encodeURIComponent(query)}`
  }
];

const browserUserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36";

const loginCookieNames = {
  douyin: ["sessionid", "sessionid_ss", "sid_tt", "passport_csrf_token", "LOGIN_STATUS"],
  hongguo: ["sessionid", "sessionid_ss", "sid_tt", "passport_csrf_token"],
  fanqie: ["sessionid", "sessionid_ss", "sid_tt", "passport_csrf_token"],
  kuaishou: ["kuaishou.server.web_st", "kuaishou.server.web_ph", "did"],
  wechat: ["sessionid", "wxuin", "wxbiz"],
  bilibili: ["SESSDATA", "DedeUserID"],
  weibo: ["SUB", "SUBP"],
  xiaohongshu: ["web_session", "a1"],
  mango: ["userId", "mgtv_user"],
  tencent: ["vuserid", "vusession"],
  iqiyi: ["P00001", "P00003"],
  youku: ["P_sck", "P_uid"]
};

const loginDomainHints = {
  douyin: ["douyin.com", "douyinvod.com"],
  hongguo: ["hongguo.com", "hongguoduanju.com"],
  fanqie: ["fanqienovel.com", "fanqie.com"],
  kuaishou: ["kuaishou.com"],
  wechat: ["weixin.qq.com", "channels.weixin.qq.com"],
  bilibili: ["bilibili.com"],
  weibo: ["weibo.com", "weibo.cn"],
  mango: ["mgtv.com"],
  tencent: ["qq.com"],
  iqiyi: ["iqiyi.com"],
  youku: ["youku.com"],
  xiaohongshu: ["xiaohongshu.com"]
};

function cookieDomainMatches(platformId, cookie) {
  const domain = String(cookie.domain || "").replace(/^\./, "").toLowerCase();
  const domains = loginDomainHints[platformId] || [];
  return domains.some((hint) => domain === hint || domain.endsWith(`.${hint}`));
}

function platformCookieMatches(platformId, cookie) {
  const names = loginCookieNames[platformId] || [];
  return cookieDomainMatches(platformId, cookie)
    && names.some((name) => cookie.name === name);
}

function platformHostMatches(platformId, value) {
  try {
    const host = new URL(value).hostname.replace(/^www\./, "").toLowerCase();
    const hints = loginDomainHints[platformId] || [];
    return hints.some((hint) => host === hint || host.endsWith(`.${hint}`));
  } catch {
    return false;
  }
}

function wait(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function createHiddenWindow() {
  const window = new BrowserWindow({
    width: 1360,
    height: 960,
    show: false,
    webPreferences: {
      partition,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      backgroundThrottling: false
    }
  });
  window.webContents.setUserAgent(browserUserAgent);
  activeWindows.add(window);
  window.on("closed", () => activeWindows.delete(window));
  return window;
}

async function loadWithTimeout(window, url, timeout = 25000) {
  let timer;
  try {
    await Promise.race([
      window.loadURL(url),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(`Page load timed out: ${url}`)), timeout);
      })
    ]);
  } finally {
    clearTimeout(timer);
  }
}

function usefulUrl(value) {
  try {
    const url = new URL(value);
    if (!["http:", "https:"].includes(url.protocol)) return false;
    if (url.hostname.endsWith("bing.com") && url.pathname.startsWith("/search")) return false;
    return !/(login|signin|passport|download|app\.htm)/i.test(url.pathname);
  } catch {
    return false;
  }
}

function resolveSearchUrl(value) {
  try {
    const url = new URL(value);
    if (!url.hostname.endsWith("bing.com") || !url.pathname.startsWith("/ck/a")) return value;
    const encoded = url.searchParams.get("u") || "";
    if (!encoded) return value;
    const payload = encoded.startsWith("a1") ? encoded.slice(2) : encoded;
    const resolved = Buffer.from(payload, "base64url").toString("utf8");
    return usefulUrl(resolved) ? resolved : value;
  } catch {
    return value;
  }
}

function discoveryScore(item) {
  const text = `${item.title || ""} ${item.summary || ""}`;
  const strongTerms = [
    "短剧", "微短剧", "热播", "热度", "榜单", "排行", "爆款", "红果", "抖音", "快手",
    "番茄", "视频号", "DataEye", "云合", "反转", "钩子", "题材", "热度值"
  ];
  const genericPenalty = ["招聘", "加盟", "课程报名", "下载安装", "免责声明", "彩票", "DOU+", "投放"];
  let score = strongTerms.reduce((sum, term) => sum + (text.includes(term) ? 2 : 0), 0);
  score -= genericPenalty.reduce((sum, term) => sum + (text.includes(term) ? 6 : 0), 0);
  if (/榜|排行|TOP|Top|top/.test(item.title || "")) score += 3;
  if (/《.+》/.test(item.title || "")) score += 6;
  if (/20\d{2}/.test(item.title || "")) score += 2;
  if ((item.summary || "").length >= 80) score += 2;
  if (isGenericPlatformPage(item)) score -= 18;
  return score;
}

function cleanNewsSummary(value) {
  return String(value || "")
    .replace(/^[a-z0-9.-]+\s+https?:\/\/\S+\s*/i, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 260);
}

function inferNewsSource(item) {
  const title = String(item.title || "");
  const suffix = title.split(/\s+[|_-]\s+/).at(-1)?.trim();
  if (suffix && suffix.length <= 12 && /[\u4e00-\u9fff]/.test(suffix)) return suffix;
  try {
    const host = new URL(item.url).hostname.replace(/^www\./, "");
    const known = {
      "news.qq.com": "腾讯新闻",
      "mp.weixin.qq.com": "微信公众号",
      "163.com": "网易",
      "sohu.com": "搜狐",
      "toutiao.com": "今日头条",
      "sina.cn": "新浪",
      "sina.com.cn": "新浪"
    };
    for (const [key, label] of Object.entries(known)) {
      if (host === key || host.endsWith(`.${key}`)) return label;
    }
    return "公开资讯";
  } catch {
    return "公开资讯";
  }
}

function isDramaNewsItem(item) {
  if (!item?.title || !item?.url || isGenericPlatformPage(item)) return false;
  const text = `${item.title} ${item.summary || ""}`;
  if (/OpenAI|ChatGPT|Anthropic|人工智能行业|AI圈|大模型发布|模型融资/i.test(text)) return false;
  return /短剧|微短剧|热播|热度榜|爆款|追剧/.test(text);
}

function dramaNewsKind(item) {
  const text = `${item.title} ${item.summary || ""}`;
  return /拆解|爆款|趋势|原因|钩子|反转|留存|题材|复盘|为什么/.test(text)
    ? "insight"
    : "hot";
}

function isGenericPlatformPage(item) {
  const title = String(item.title || "");
  const genericText = /官网|官方|下载|安装|百科|应用商店|apk|APP|软件|首页|注册|登录|平台介绍|是什么|怎么|DOU\+|投放|文库|辞典|词典|精选视频|相关搜索|最新相关信息|拼音|部首|笔画|字义|组词/;
  if (genericText.test(title)) return true;
  if (/^#|#.*#/.test(title)) return true;
  if (/短剧|微短剧/.test(title) && /20(?:1\d|2[0-5])/.test(title) && !/2026/.test(title)) return true;

  try {
    const url = new URL(item.url);
    const path = url.pathname.replace(/\/+$/, "");
    const genericHost = /(^|\.)(ai\.so\.com|wenku\.so\.com|dict\.revised\.moe\.edu\.tw)$/i.test(url.hostname);
    const genericSearchPage = path === "/s" && (url.searchParams.has("wd") || url.searchParams.has("q"));
    const genericVideoPage = path.includes("/h5/pages/video-recommend");
    if (genericHost || genericSearchPage || genericVideoPage) return true;
    const officialHomepage = !path && /(hongguo|fanqie|douyin|kuaishou|mgtv|v\.qq|iqiyi|youku)/i.test(url.hostname);
    return officialHomepage;
  } catch {
    return true;
  }
}

async function extractSearchResults(window) {
  return window.webContents.executeJavaScript(`
    (() => {
      const containers = document.querySelectorAll(
        "li.b_algo, .c-container, .result, .result-item, .vrwrap, .rb, .res-list, article"
      );
      const seen = new Set();
      const items = [];
      for (const container of containers) {
        const anchor = container.querySelector("h2 a, h3 a") || container.querySelector("a[href]");
        if (!anchor) continue;
        const heading = anchor.closest("h2, h3") || anchor.querySelector("h2, h3");
        const title = (heading?.innerText || anchor.innerText || "").replace(/\\s+/g, " ").trim();
        const href = anchor.href || "";
        if (!title || !href || seen.has(title)) continue;
        seen.add(title);
        const summary = (container.innerText || "")
          .replace(/\\s+/g, " ")
          .replace(title, "")
          .trim()
          .slice(0, 800);
        const imageElement = container.querySelector("img");
        const image = imageElement?.currentSrc || imageElement?.src || "";
        items.push({ title, url: href, summary, image, metrics: "公开搜索发现" });
      }
      return items.slice(0, 15);
    })()
  `);
}

async function searchOne(query, engine) {
  const window = createHiddenWindow();
  try {
    await loadWithTimeout(window, engine.url(query));
    await wait(900);
    const results = await extractSearchResults(window);
    return results.map((item) => ({
      ...item,
      url: resolveSearchUrl(item.url)
    }));
  } finally {
    if (!window.isDestroyed()) window.destroy();
  }
}

async function searchWithFallback(query, queryIndex) {
  for (let offset = 0; offset < searchEngines.length; offset += 1) {
    const engine = searchEngines[(queryIndex + offset) % searchEngines.length];
    try {
      const results = await searchOne(query, engine);
      if (results.length >= 2) return results;
    } catch {
      // Try the next public search source.
    }
    await wait(500);
  }
  return [];
}

async function extractArticle(window) {
  return window.webContents.executeJavaScript(`
    (() => {
      const metaDescription = document.querySelector('meta[name="description"]')?.content || "";
      const candidates = [
        document.querySelector("article"),
        document.querySelector("main"),
        document.querySelector('[class*="article-content"]'),
        document.querySelector('[class*="articleContent"]'),
        document.querySelector('[class*="content-body"]'),
        document.querySelector('[class*="rich_media_content"]'),
        document.querySelector('[class*="detail-content"]'),
        document.body
      ].filter(Boolean);
      const root = candidates.find((element) => (element.innerText || "").trim().length >= 180) || document.body;
      const clone = root.cloneNode(true);
      clone.querySelectorAll("script, style, nav, aside, footer, header, form, button, svg, noscript").forEach((element) => element.remove());
      const title = (
        document.querySelector("h1")?.innerText ||
        document.querySelector('meta[property="og:title"]')?.content ||
        document.title ||
        ""
      ).replace(/\\s+/g, " ").trim();
      const imageCandidates = [
        document.querySelector('meta[property="og:image"]')?.content,
        document.querySelector('meta[name="twitter:image"]')?.content,
        document.querySelector('meta[itemprop="image"]')?.content,
        ...[...document.images]
          .map((image) => image.currentSrc || image.src)
          .filter((value) => /^https?:\\/\\//i.test(value))
      ].filter(Boolean);
      let image = "";
      for (const candidate of imageCandidates) {
        try {
          const resolved = new URL(candidate, location.href).href;
          if (/^https?:\\/\\//i.test(resolved) && !/logo|icon|avatar|qrcode/i.test(resolved)) {
            image = resolved;
            break;
          }
        } catch {
          // Ignore invalid image URLs.
        }
      }
      const text = (clone.innerText || "")
        .replace(/\\u00a0/g, " ")
        .replace(/[ \\t]+/g, " ")
        .replace(/\\n{3,}/g, "\\n\\n")
        .trim()
        .slice(0, 6000);
      return {
        title,
        image,
        description: (metaDescription || text.slice(0, 260)).replace(/\\s+/g, " ").trim().slice(0, 400),
        text
      };
    })()
  `);
}

async function enrichItem(window, item) {
  try {
    await loadWithTimeout(window, item.url, 18000);
    await wait(600);
    const detail = await extractArticle(window);
    const detailTitle = cleanText(detail.title, 120);
    const title = detailTitle && !isGenericPlatformPage({ title: detailTitle, url: item.url })
      ? detailTitle
      : item.title;
    return {
      ...item,
      url: window.webContents.getURL() || item.url,
      title,
      summary: item.summary || detail.description,
      image: detail.image || item.image || "",
      analysisText: [item.summary, detail.text].filter(Boolean).join("\n").slice(0, 8000)
    };
  } catch {
    return {
      ...item,
      analysisText: item.summary
    };
  }
}

export function listLearningPlatforms() {
  return Object.entries(platformCatalog).map(([id, platform]) => ({ id, ...platform }));
}

function findEdgeExecutable() {
  if (process.platform === "darwin") {
    const candidates = [
      process.env.INKSCRIPT_EDGE_PATH,
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      process.env.HOME
        ? join(process.env.HOME, "Applications", "Microsoft Edge.app", "Contents", "MacOS", "Microsoft Edge")
        : ""
    ].filter(Boolean);
    return candidates.find((candidate) => existsSync(candidate)) || null;
  }
  const candidates = [
    process.env.INKSCRIPT_EDGE_PATH,
    process.env["ProgramFiles(x86)"]
      ? join(process.env["ProgramFiles(x86)"], "Microsoft", "Edge", "Application", "msedge.exe")
      : "",
    process.env.ProgramFiles
      ? join(process.env.ProgramFiles, "Microsoft", "Edge", "Application", "msedge.exe")
      : "",
    process.env.LOCALAPPDATA
      ? join(process.env.LOCALAPPDATA, "Microsoft", "Edge", "Application", "msedge.exe")
      : ""
  ].filter(Boolean);
  return candidates.find((candidate) => existsSync(candidate)) || null;
}

function edgeProfileDir() {
  const path = join(app.getPath("userData"), "edge-learning-profile");
  mkdirSync(path, { recursive: true });
  return path;
}

function readEdgeDebugPort() {
  const portFile = join(edgeProfileDir(), "DevToolsActivePort");
  if (!existsSync(portFile)) return null;
  try {
    const value = Number(readFileSync(portFile, "utf8").split(/\r?\n/)[0]);
    return Number.isInteger(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

async function getEdgeDebugInfo() {
  const port = readEdgeDebugPort();
  if (!port) return null;
  try {
    const response = await fetch(`http://127.0.0.1:${port}/json/version`, {
      signal: AbortSignal.timeout(1500)
    });
    if (!response.ok) return null;
    const info = await response.json();
    return {
      ...info,
      port
    };
  } catch {
    return null;
  }
}

async function edgeCdpCommand(method, params = {}) {
  const info = await getEdgeDebugInfo();
  if (!info?.webSocketDebuggerUrl) return null;
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(info.webSocketDebuggerUrl);
    const requestId = 1;
    const timer = setTimeout(() => {
      try {
        socket.close();
      } catch {}
      reject(new Error("Edge 调试协议响应超时"));
    }, 10000);
    socket.onopen = () => {
      socket.send(JSON.stringify({ id: requestId, method, params }));
    };
    socket.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        if (message.id !== requestId) return;
        clearTimeout(timer);
        try {
          socket.close();
        } catch {}
        if (message.error) reject(new Error(message.error.message || "Edge 调试协议调用失败"));
        else resolve(message.result || {});
      } catch (error) {
        clearTimeout(timer);
        reject(error);
      }
    };
    socket.onerror = () => {
      clearTimeout(timer);
      reject(new Error("无法连接 Edge 调试协议"));
    };
  });
}

async function waitForEdgeDebugInfo(timeoutMs = 12000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const info = await getEdgeDebugInfo();
    if (info) return info;
    await wait(400);
  }
  return null;
}

async function syncEdgeCookiesToSession() {
  const info = await getEdgeDebugInfo();
  if (!info) return { running: false, synced: 0 };
  let result = await edgeCdpCommand("Storage.getCookies").catch(() => null);
  if (!result?.cookies?.length) {
    result = await edgeCdpCommand("Network.getAllCookies").catch(() => null);
  }
  const cookies = Array.isArray(result?.cookies) ? result.cookies : [];
  const targetSession = session.fromPartition(partition);
  let synced = 0;
  for (const cookie of cookies) {
    try {
      const domain = String(cookie.domain || "").replace(/^\./, "");
      if (!domain) continue;
      const path = String(cookie.path || "/");
      const secure = Boolean(cookie.secure);
      const sameSite = ["Strict", "Lax", "None"].includes(cookie.sameSite)
        ? cookie.sameSite
        : undefined;
      await targetSession.cookies.set({
        url: `${secure ? "https" : "http"}://${domain}${path}`,
        name: String(cookie.name || ""),
        value: String(cookie.value || ""),
        domain: cookie.domain,
        path,
        secure,
        httpOnly: Boolean(cookie.httpOnly),
        ...(cookie.expires && cookie.expires > 0 ? { expirationDate: cookie.expires } : {}),
        ...(sameSite ? { sameSite } : {})
      });
      synced += 1;
    } catch {
      // Ignore cookies that Chromium refuses to import.
    }
  }
  return { running: true, synced };
}

async function openLearningLoginInEdge(platform) {
  const selected = platformCatalog[platform] || platformCatalog.douyin;
  const executable = findEdgeExecutable();
  if (!executable) throw new Error("未找到 Microsoft Edge，请确认系统已安装 Edge");
  const profile = edgeProfileDir();
  const child = spawn(
    executable,
    [
      `--user-data-dir=${profile}`,
      "--remote-debugging-port=0",
      "--no-first-run",
      "--new-window",
      selected.loginUrl || selected.url
    ],
    {
      detached: true,
      stdio: "ignore",
      windowsHide: false
    }
  );
  child.unref();
  const debugInfo = await waitForEdgeDebugInfo();
  if (!debugInfo) {
    throw new Error("Edge 已打开，但调试端口未就绪。请关闭 Edge 后重试，或确认安全软件未阻止本地调试端口");
  }
  edgeDebugPort = debugInfo.port;
  return {
    platform,
    name: selected.name,
    browser: "Microsoft Edge",
    profile,
    debugPort: edgeDebugPort
  };
}

export async function getLearningLoginStatus() {
  try {
    await syncEdgeCookiesToSession();
  } catch {
    // Login status can still be read from previously imported cookies.
  }
  const cookies = await session.fromPartition(partition).cookies.get({});
  return Object.entries(platformCatalog).map(([id, platform]) => {
    const platformCookies = cookies.filter((cookie) => cookieDomainMatches(id, cookie));
    const matchedCookies = platformCookies
      .filter((cookie) => platformCookieMatches(id, cookie))
      .map((cookie) => cookie.name)
      .filter((name, index, list) => list.indexOf(name) === index);
    return {
      id,
      name: platform.name,
      url: platform.url,
      loggedIn: matchedCookies.length > 0,
      matchedCookies,
      cookieCount: platformCookies.length,
      checkedAt: new Date().toISOString()
    };
  });
}

async function crawlPlatformSearch(platformId, url, limit = NEWS_LIMITS.perPlatform) {
  const platform = platformCatalog[platformId];
  if (!platform) return [];
  const window = createHiddenWindow();
  try {
    await loadWithTimeout(window, url, 25000);
    await wait(2200);
    const items = await window.webContents.executeJavaScript(`
      (() => {
        const links = [...document.querySelectorAll("a[href]")];
        const results = [];
        const seen = new Set();
        for (const anchor of links) {
          const href = anchor.href || "";
          if (!/^https?:\\/\\//i.test(href)) continue;
          if (!/(video|short-video|note|post|status|watch|detail)/i.test(href)) continue;
          const image = anchor.querySelector("img") || anchor.closest("article, li, div")?.querySelector("img");
          const container = anchor.closest("article, li, [class*='card'], [class*='item'], div") || anchor;
          const rawText = (container.innerText || anchor.innerText || "").replace(/\\s+/g, " ").trim();
          const title = (anchor.getAttribute("aria-label") || anchor.getAttribute("title") || rawText).slice(0, 160);
          if (title.length < 5 || seen.has(title)) continue;
          seen.add(title);
          results.push({
            title,
            url: href,
            summary: rawText.slice(0, 500),
            image: image?.currentSrc || image?.src || "",
            metrics: ${JSON.stringify(platform.name)}
          });
          if (results.length >= ${Math.max(1, Math.min(limit, 50))}) break;
        }
        return results;
      })()
    `);
    if (process.env.INKSCRIPT_DISCOVERY_DEBUG === "1") {
      const debug = await window.webContents.executeJavaScript(`
        ({
          url: location.href,
          title: document.title,
          anchors: document.querySelectorAll("a[href]").length,
          images: document.images.length,
          bodyText: (document.body?.innerText || "").slice(0, 300)
        })
      `);
      console.log(`[platform-debug] ${platform.name}`, debug);
    }
    return items.map((item) => ({ ...item, source: platform.name, kind: dramaNewsKind(item) }));
  } catch {
    return [];
  } finally {
    if (!window.isDestroyed()) window.destroy();
  }
}

export async function collectLoggedInPlatformNews(limitPerPlatform = NEWS_LIMITS.perPlatform) {
  const statuses = await getLearningLoginStatus();
  const logged = statuses.filter((item) => item.loggedIn);
  const crawlTargets = {
    douyin: `https://www.douyin.com/search/${encodeURIComponent("热门短剧")}?type=general`,
    kuaishou: `https://www.kuaishou.com/search/video?searchKey=${encodeURIComponent("短剧")}`,
    bilibili: `https://search.bilibili.com/all?keyword=${encodeURIComponent("短剧")}`,
    weibo: `https://s.weibo.com/weibo?q=${encodeURIComponent("短剧")}`
  };
  const fallbackQueries = {
    douyin: [
      "site:douyin.com/video 短剧 热门",
      "site:douyin.com/note 短剧",
      "抖音短剧 热门 官方账号"
    ],
    kuaishou: ["site:kuaishou.com 短剧 热门"],
    bilibili: ["site:bilibili.com 短剧 热门"],
    weibo: ["site:weibo.com 短剧 热搜"]
  };
  const results = [];
  for (const status of logged) {
    const url = crawlTargets[status.id];
    if (!url) continue;
    let platformResults = await crawlPlatformSearch(status.id, url, limitPerPlatform);
    if (!platformResults.length) {
      for (const query of fallbackQueries[status.id] || []) {
        const searchResults = await searchWithFallback(query, 0).catch(() => []);
        platformResults.push(...searchResults.map((item) => ({
          ...item,
          source: platformHostMatches(status.id, item.url) ? status.name : inferNewsSource(item),
          kind: dramaNewsKind(item)
        })));
        if (platformResults.length >= limitPerPlatform) break;
      }
    }
    platformResults = platformResults.slice(0, limitPerPlatform);
    if (process.env.INKSCRIPT_DISCOVERY_DEBUG === "1") {
      console.log(`[platform-news] ${status.name}: ${platformResults.length}`);
    }
    results.push(...platformResults);
  }
  return results;
}

export async function searchPublicWeb(query, limit = 10) {
  const results = await searchWithFallback(String(query || "").trim(), 0);
  return results.slice(0, Math.max(1, Math.min(Number(limit) || 10, 20))).map((item) => ({
    title: item.title,
    url: resolveSearchUrl(item.url),
    summary: item.summary
  }));
}

export async function discoverPublicDramaItems(options = {}) {
  const debug = process.env.INKSCRIPT_DISCOVERY_DEBUG === "1";
  // 并发池跑全部 query（并发由 NEWS_LIMITS.queryConcurrency 控制），
  // 单个来源失败不影响整轮；池内做轻节流代替原来每条串行等 0.7-1.2 秒。
  const batches = await runPool(searchQueries, NEWS_LIMITS.queryConcurrency, async (query, index) => {
    await wait(120 + Math.round(Math.random() * 120));
    const batch = await searchWithFallback(query, index).catch(() => []);
    if (debug) console.log(`[learning-search] ${query}: ${batch.length}`);
    return batch;
  });

  const ranked = dedupeNewsItems(
    batches.flat().filter((item) => item && item.title?.length >= 4 && usefulUrl(item.url))
  )
    .map((item) => ({ ...item, discoveryScore: discoveryScore(item) }))
    .filter((item) => item.discoveryScore >= 5)
    .filter((item) => !isGenericPlatformPage(item))
    .sort((a, b) => b.discoveryScore - a.discoveryScore);

  if (debug) {
    console.log("[learning-ranked]", ranked.slice(0, 30).map((item) => ({
      score: item.discoveryScore,
      title: item.title,
      url: item.url
    })));
  }

  const hostCounts = new Map();
  const candidates = ranked.filter((item) => {
    let host = "";
    try { host = new URL(item.url).hostname; } catch { return false; }
    const count = hostCounts.get(host) || 0;
    if (count >= NEWS_LIMITS.perHost) return false;
    hostCounts.set(host, count + 1);
    return true;
  }).slice(0, NEWS_LIMITS.candidatePool);

  // 跨次去重：7 天内已发现过的条目不再重复进入分析（force 可绕过）。
  const seen = getSeenStore();
  const fresh = seen.filterUnseen(candidates, { force: Boolean(options.force) });

  const windows = Array.from({ length: NEWS_LIMITS.enrichConcurrency }, () => createHiddenWindow());
  try {
    const enriched = new Array(fresh.length);
    let cursor = 0;
    await Promise.all(windows.map(async (window) => {
      while (cursor < fresh.length) {
        const index = cursor;
        cursor += 1;
        enriched[index] = await enrichItem(window, fresh[index]);
      }
    }));
    const items = enriched.filter(Boolean);
    seen.mark(items);
    return items;
  } finally {
    windows.forEach((window) => {
      if (!window.isDestroyed()) window.destroy();
    });
  }
}

export async function collectDramaNews(options = {}) {
  // 并发池执行全部新闻 query，不再串行逐条等待。
  const batches = await runPool(dramaNewsQueries, NEWS_LIMITS.queryConcurrency, async (query, index) => {
    await wait(120 + Math.round(Math.random() * 120));
    return searchWithFallback(query, index).catch(() => []);
  });
  const platformItems = await collectLoggedInPlatformNews(NEWS_LIMITS.perPlatform).catch(() => []);

  const ranked = dedupeNewsItems(
    [...batches.flat(), ...platformItems].filter(isDramaNewsItem)
  )
    .map((item) => {
      const title = String(item.title).replace(/\s+/g, " ").trim();
      return {
        ...item,
        title,
        url: item.url,
        summary: cleanNewsSummary(item.summary),
        source: item.source || inferNewsSource(item),
        kind: dramaNewsKind(item),
        image: item.image || "",
        score: discoveryScore(item)
      };
    })
    .filter((item) => item.score >= 5)
    .sort((a, b) => b.score - a.score);

  // 跨次去重：过滤 7 天内已推送过的条目，刷新应出新面孔（force 绕过）。
  const seen = getSeenStore();
  const candidates = seen
    .filterUnseen(ranked, { force: Boolean(options.force) })
    .slice(0, NEWS_LIMITS.candidatePool);

  const windows = Array.from({ length: NEWS_LIMITS.enrichConcurrency }, () => createHiddenWindow());
  let enriched = candidates;
  try {
    enriched = new Array(candidates.length);
    let cursor = 0;
    await Promise.all(windows.map(async (window) => {
      while (cursor < candidates.length) {
        const index = cursor;
        cursor += 1;
        const item = await enrichItem(window, candidates[index]);
        enriched[index] = {
          ...candidates[index],
          title: item.title || candidates[index].title,
          url: item.url || candidates[index].url,
          summary: candidates[index].summary || item.summary,
          image: item.image || candidates[index].image || ""
        };
      }
    }));
  } finally {
    windows.forEach((window) => {
      if (!window.isDestroyed()) window.destroy();
    });
  }

  // enrich 后标题可能变化，再跑一遍去重；hot 与 insights 互斥：
  // 先占 hot 的标题键，insights 不再重复收录。
  const finalItems = dedupeNewsItems(enriched.filter(Boolean));
  const hot = finalItems.filter((item) => item.kind === "hot").slice(0, NEWS_LIMITS.hot);
  const hotKeys = new Set(hot.map((item) => titleKey(item.title)));
  const insights = finalItems
    .filter((item) => item.kind === "insight" && !hotKeys.has(titleKey(item.title)))
    .slice(0, NEWS_LIMITS.insights);
  seen.mark([...hot, ...insights]);
  return {
    hot,
    insights,
    fetchedAt: new Date().toISOString()
  };
}

export async function createLearningLoginWindow(platform) {
  return openLearningLoginInEdge(platform);
}
