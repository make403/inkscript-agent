// 新闻采集与去重工具：纯函数 + 轻量持久化 SeenStore
import fs from 'node:fs';
import path from 'node:path';

export const NEWS_LIMITS = {
  perPlatform: 20,
  candidatePool: 60,
  perHost: 5,
  hot: 30,
  insights: 30,
  queryConcurrency: 3,
  enrichConcurrency: 3,
};

// 跟踪参数：utm_*、spm、from、ref、source、share_* 等
const TRACKING_PARAMS = new Set(['spm', 'from', 'ref', 'source']);
function isTrackingParam(name) {
  const k = name.toLowerCase();
  return k.startsWith('utm_') || k.startsWith('share_') || TRACKING_PARAMS.has(k);
}

export function normalizeUrl(rawUrl) {
  if (typeof rawUrl !== 'string') return '';
  const trimmed = rawUrl.trim();
  let url;
  try {
    url = new URL(trimmed);
  } catch {
    return trimmed;
  }
  // 删除跟踪参数
  const keys = [...url.searchParams.keys()];
  for (const k of keys) {
    if (isTrackingParam(k)) url.searchParams.delete(k);
  }
  url.hash = '';
  url.host = url.host.toLowerCase();
  // 删尾斜杠（根路径除外）
  if (url.pathname.length > 1 && url.pathname.endsWith('/')) {
    url.pathname = url.pathname.replace(/\/+$/, '');
  }
  return url.toString();
}

// 全角标点转半角
function toHalfWidthPunct(s) {
  const map = {
    '，': ',', '。': '.', '！': '!', '？': '?', '：': ':', '；': ';',
    '（': '(', '）': ')', '【': '[', '】': ']',
    '“': '"', '”': '"', '‘': "'", '’': "'", '、': ',', '～': '~',
    '—': '-', '｜': '|',
  };
  // 注意：《》是中文书名号，不转半角，避免改坏展示标题。
  return s.replace(/[，。！？：；（）【】“”‘’、～—｜]/g, (c) => map[c] ?? c);
}

// 去掉来源后缀：最后一个分隔符后 2-16 字且不含长句
function stripSourceSuffix(title) {
  const seps = ['-', '|', '｜', '—'];
  let cut = -1;
  for (const sep of seps) {
    const idx = title.lastIndexOf(sep);
    if (idx > cut) cut = idx;
  }
  if (cut <= 0) return title;
  const suffix = title.slice(cut + 1).trim();
  const head = title.slice(0, cut).trim();
  if (suffix.length < 2 || suffix.length > 16) return title;
  // 含动词性长句特征（标点/空格过多）则不截断
  if (/[，,。.！!？?；;：:]/.test(suffix)) return title;
  if (head.length < 6) return title;
  return head;
}

export function normalizeTitle(title) {
  if (typeof title !== 'string') return '';
  let s = title.trim();
  // 去首尾括号段
  s = s.replace(/^[【\[][^】\]]*[】\]]\s*/, '');
  s = s.replace(/\s*[【\[][^】\]]*[】\]]$/, '');
  s = toHalfWidthPunct(s);
  s = stripSourceSuffix(s);
  s = s.replace(/\s+/g, ' ').trim();
  return s;
}

export function titleKey(title) {
  return normalizeTitle(title)
    .replace(/[\s\p{P}\p{S}]/gu, '')
    .toLowerCase();
}

export function bigramSet(text) {
  const s = typeof text === 'string' ? text : '';
  const set = new Set();
  if (s.length < 2) {
    if (s.length === 1) set.add(s);
    return set;
  }
  for (let i = 0; i < s.length - 1; i++) set.add(s.slice(i, i + 2));
  return set;
}

export function jaccardSimilarity(a, b) {
  const sa = bigramSet(a);
  const sb = bigramSet(b);
  if (sa.size === 0 && sb.size === 0) return 1;
  if (sa.size === 0 || sb.size === 0) return 0;
  let inter = 0;
  for (const x of sa) if (sb.has(x)) inter++;
  const union = sa.size + sb.size - inter;
  return union === 0 ? 0 : inter / union;
}

function itemScore(item) {
  return item?.score ?? item?.discoveryScore ?? 0;
}

export function dedupeNewsItems(items, { threshold = 0.82 } = {}) {
  if (!Array.isArray(items)) return [];
  const list = items.filter((x) => x && typeof x === 'object');
  const exact = new Map(); // key -> index in result
  const result = [];
  const keys = []; // 与 result 对齐的 titleKey

  for (const item of list) {
    const tk = titleKey(item.title ?? '');
    const nu = normalizeUrl(item.url ?? '');
    const exactKey = `${tk}\u0000${nu}`;
    if (exact.has(exactKey)) {
      const idx = exact.get(exactKey);
      if (itemScore(item) > itemScore(result[idx])) {
        result[idx] = { ...item };
      }
      continue;
    }
    // 模糊去重（短标题 bigram 样本太少易误杀，要求双方键长 >= 6）
    let fuzzyIdx = -1;
    for (let i = 0; i < result.length; i++) {
      if (tk.length >= 6 && keys[i].length >= 6 && jaccardSimilarity(tk, keys[i]) >= threshold) {
        fuzzyIdx = i;
        break;
      }
    }
    if (fuzzyIdx >= 0) {
      if (itemScore(item) > itemScore(result[fuzzyIdx])) {
        result[fuzzyIdx] = { ...item };
        keys[fuzzyIdx] = tk;
      }
      exact.set(exactKey, fuzzyIdx);
      continue;
    }
    exact.set(exactKey, result.length);
    result.push({ ...item });
    keys.push(tk);
  }
  return result;
}

export async function runPool(items, concurrency, worker) {
  const arr = Array.isArray(items) ? items : [];
  const n = arr.length;
  const results = new Array(n).fill(null);
  const limit = Math.max(1, Math.floor(concurrency) || 1);
  let next = 0;

  async function runner() {
    while (true) {
      const i = next++;
      if (i >= n) return;
      try {
        results[i] = await worker(arr[i], i);
      } catch {
        results[i] = null;
      }
    }
  }

  const runners = [];
  for (let k = 0; k < Math.min(limit, n); k++) runners.push(runner());
  await Promise.all(runners);
  return results;
}

export class SeenStore {
  constructor(filePath, { ttlDays = 7, now = () => Date.now() } = {}) {
    this.filePath = filePath;
    this.ttlMs = ttlDays * 24 * 60 * 60 * 1000;
    this.now = now;
    this.entries = new Map();
    this.loaded = false;
  }

  _isExpired(ts) {
    return this.now() - ts > this.ttlMs;
  }

  load() {
    this.loaded = true;
    try {
      const raw = fs.readFileSync(this.filePath, 'utf8');
      const data = JSON.parse(raw);
      if (data && data.version === 1 && data.entries && typeof data.entries === 'object') {
        for (const [k, v] of Object.entries(data.entries)) {
          if (typeof v === 'number' && !this._isExpired(v)) {
            this.entries.set(k, v);
          }
        }
      }
    } catch {
      // 文件不存在或损坏：忽略
    }
    return this;
  }

  _ensureLoaded() {
    if (!this.loaded) this.load();
  }

  isSeen(item) {
    this._ensureLoaded();
    const k = titleKey(item?.title ?? '');
    if (!k) return false;
    const ts = this.entries.get(k);
    if (ts === undefined) return false;
    if (this._isExpired(ts)) {
      this.entries.delete(k);
      return false;
    }
    return true;
  }

  filterUnseen(items, { force = false } = {}) {
    const arr = Array.isArray(items) ? items : [];
    if (force) return arr.slice();
    this._ensureLoaded();
    return arr.filter((it) => !this.isSeen(it));
  }

  mark(items) {
    this._ensureLoaded();
    const arr = Array.isArray(items) ? items : [];
    const t = this.now();
    for (const it of arr) {
      const k = titleKey(it?.title ?? '');
      if (k) this.entries.set(k, t);
    }
    this._persist();
    return this;
  }

  prune() {
    this._ensureLoaded();
    for (const [k, ts] of this.entries) {
      if (this._isExpired(ts)) this.entries.delete(k);
    }
    return this;
  }

  _persist() {
    const entries = {};
    for (const [k, v] of this.entries) entries[k] = v;
    const payload = JSON.stringify({ version: 1, entries });
    const dir = path.dirname(this.filePath);
    const tmp = path.join(dir, `.${path.basename(this.filePath)}.${process.pid}.${Date.now()}.tmp`);
    try {
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(tmp, payload, 'utf8');
      fs.renameSync(tmp, this.filePath);
    } catch {
      try { fs.rmSync(tmp, { force: true }); } catch { /* ignore */ }
    }
  }
}
