import { createHash } from 'node:crypto';

/**
 * 计算文本的 sha256 十六进制摘要。
 * @param {string} text
 * @returns {string}
 */
export function contentHash(text) {
  return createHash('sha256').update(String(text ?? ''), 'utf8').digest('hex');
}

// 常见中英文标点集合（用于标题归一与相似度清洗）
const PUNCT_RE = /[\s\u3000!-\/:-@\[-`{-~，。、；：？！“”‘’（）【】《》〈〉…—～·「」『』〔〕｛｝]/g;

/**
 * 标题归一键：去首尾空白、转小写、去全部空白与常见标点、
 * 去来源后缀（-xxx、|xxx）与开头【xxx】标签。
 * @param {string} title
 * @returns {string}
 */
export function normalizeTitleKey(title) {
  let s = String(title ?? '').trim().toLowerCase();
  // 去开头【xxx】标签（可多个）
  s = s.replace(/^(【[^】]*】)+/g, '');
  // 去来源后缀： -xxx 或 |xxx（取首个分隔符前内容）
  s = s.replace(/\s*[-|｜]\s*[^-|｜]*$/g, '');
  // 去全部空白与标点
  s = s.replace(PUNCT_RE, '');
  return s;
}

/**
 * 规则判定记忆类型，优先级：
 * preference > decision > project > event > fact（兜底）。
 * @param {string} text
 * @returns {'fact'|'decision'|'preference'|'project'|'event'}
 */
export function classifyMemoryType(text) {
  const s = String(text ?? '');
  // preference：偏好/习惯类长期信号
  if (/喜欢|偏好|习惯|以后都|不要再|默认用/.test(s)) return 'preference';
  // decision：明确决策/变更信号
  if (/决定|定了|采用|改为|不再|推翻/.test(s)) return 'decision';
  // project：项目语境 + 进度词
  if (/项目|剧本|大纲|分集/.test(s) && /进度|阶段|计划|完成|推进|里程碑|排期/.test(s)) return 'project';
  // event：时间词 + 已完成动作
  if (/(今天|昨天|刚刚)/.test(s) && /(完成|做了|写完|提交|发布|上线|修复|搞定|结束)/.test(s)) return 'event';
  return 'fact';
}

// 敏感词（命中则强制丢弃）
const SENSITIVE_RE = /(密码|密钥|秘钥|口令|token|api[_-]?key|secret|私钥|access[_-]?key)/i;

/**
 * 候选记忆评分：五维各 0-2，总分 0-10；
 * importance = total/10 + type 微调，clamp [0,1] 保留 3 位；
 * route：>=6 save，4-5 queue，<=3 discard；敏感词强制 discard。
 * @param {string} text
 * @param {{ type?: string }} [opts]
 * @returns {{ total:number, importance:number, dimensions:object, route:string, sensitive?:boolean }}
 */
export function scoreCandidateMemory(text, { type } = {}) {
  const s = String(text ?? '');
  const len = s.length;

  // longevity：长期有效信号（规则/偏好/决策/设定）
  let longevity = 0;
  if (/规则|偏好|决策|设定|原则|约定|标准/.test(s)) longevity += 1;
  if (/长期|永久|始终|一直|以后|默认/.test(s)) longevity += 1;
  longevity = Math.min(2, longevity);

  // reusability：可复用词（方法/流程/规则/模板/结构）
  let reusability = 0;
  if (/方法|流程|规则|模板|结构|步骤|套路|框架/.test(s)) reusability += 1;
  if (/可复用|通用|复用|标准化|规范/.test(s)) reusability += 1;
  reusability = Math.min(2, reusability);

  // actionability：行动词（下一步/必须/计划/完成）
  let actionability = 0;
  if (/下一步|必须|计划|待办|需要|要/.test(s)) actionability += 1;
  if (/完成|已做|已改|提交|执行|落地/.test(s)) actionability += 1;
  actionability = Math.min(2, actionability);

  // uniqueness：新发现/调整/差异化/首次
  let uniqueness = 0;
  if (/新发现|发现|首次|第一次|新方案/.test(s)) uniqueness += 1;
  if (/调整|差异化|不同|改进|优化|变更/.test(s)) uniqueness += 1;
  uniqueness = Math.min(2, uniqueness);

  // completeness：长度分档（>30 基础 1 分，>120 满分方向 2 分）
  let completeness = 0;
  if (len > 30) completeness = 1;
  if (len > 120) completeness = 2;

  const dimensions = { longevity, reusability, actionability, uniqueness, completeness };
  const total = longevity + reusability + actionability + uniqueness + completeness;

  // type 微调
  const typeAdj = { decision: 0.08, preference: 0.06, fact: 0, project: 0.03, event: -0.05 };
  const adj = typeAdj[type] ?? 0;
  let importance = total / 10 + adj;
  importance = Math.max(0, Math.min(1, importance));
  importance = Math.round(importance * 1000) / 1000;

  // 路由
  let route;
  if (total >= 6) route = 'save';
  else if (total >= 4) route = 'queue';
  else route = 'discard';

  const sensitive = SENSITIVE_RE.test(s);
  if (sensitive) route = 'discard';

  const result = { total, importance, dimensions, route };
  if (sensitive) result.sensitive = true;
  return result;
}

/**
 * 文本切块：按段落优先，超长段落按字数硬切并带 overlap。
 * @param {string} text
 * @param {number} [maxChars=600]
 * @param {number} [overlap=80]
 * @returns {{index:number,text:string}[]}
 */
export function chunkText(text, maxChars = 600, overlap = 80) {
  const s = String(text ?? '');
  if (!s.trim()) return [];
  const max = Math.max(1, Math.floor(maxChars));
  const ov = Math.max(0, Math.min(Math.floor(overlap), max - 1));

  const paragraphs = s.split(/\n{2,}/).map((p) => p.trim()).filter(Boolean);
  const chunks = [];

  for (const para of paragraphs) {
    if (para.length <= max) {
      chunks.push(para);
      continue;
    }
    // 超长段落硬切，带 overlap
    let start = 0;
    while (start < para.length) {
      const end = Math.min(para.length, start + max);
      chunks.push(para.slice(start, end));
      if (end >= para.length) break;
      start = end - ov;
      if (start <= 0 && end === max) start = end; // 防死循环（ov 为 0 时）
    }
  }

  return chunks.map((t, index) => ({ index, text: t }));
}

// 相似度清洗：小写、去空白与标点（保留完整文本）
function cleanForSim(text) {
  return String(text ?? '').toLowerCase().replace(PUNCT_RE, '');
}

// 生成字符 bigram 集合
function bigrams(str) {
  const set = new Set();
  if (str.length === 1) {
    set.add(str);
    return set;
  }
  for (let i = 0; i < str.length - 1; i++) {
    set.add(str.slice(i, i + 2));
  }
  return set;
}

/**
 * 文本相似度：字符 bigram Jaccard。
 * 任一为空返回 0；完全相同返回 1。
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
export function textSimilarity(a, b) {
  const ca = cleanForSim(a);
  const cb = cleanForSim(b);
  if (!ca || !cb) return 0;
  if (ca === cb) return 1;
  const sa = bigrams(ca);
  const sb = bigrams(cb);
  let inter = 0;
  for (const g of sa) if (sb.has(g)) inter++;
  const union = sa.size + sb.size - inter;
  if (union === 0) return 0;
  return inter / union;
}

// 推翻/废弃信号词
const SUPERSEDE_RE = /推翻|改掉|不再|废弃|作废|替换|取代/;

/**
 * 去重判定：
 * 1) 精确 hash 相同 -> exact
 * 2) 标题键相同或相似度 >= 0.86 -> 若含推翻信号且目标为 decision 则 supersede，否则 near
 * 3) 否则 none；多个命中取相似度最高者。
 * @param {{hash:string,titleKey:string,text:string}} candidate
 * @param {{id:any,contentHash:string,titleKey:string,text:string,type:string}[]} existing
 * @returns {{kind:string,targetId:any}}
 */
export function judgeDuplicate(candidate, existing) {
  const list = Array.isArray(existing) ? existing : [];
  const candHash = candidate?.hash ?? '';
  const candTitleKey = candidate?.titleKey ?? '';
  const candText = candidate?.text ?? '';

  // 1) 精确 hash
  for (const item of list) {
    if (item && item.contentHash && item.contentHash === candHash) {
      return { kind: 'exact', targetId: item.id };
    }
  }

  // 2) 标题键相同或相似度阈值
  let best = null;
  let bestSim = -1;
  for (const item of list) {
    if (!item) continue;
    const titleMatch = candTitleKey && item.titleKey && candTitleKey === item.titleKey;
    const sim = textSimilarity(candText, item.text ?? '');
    if (titleMatch || sim >= 0.86) {
      // 取相似度最高者（标题命中时以相似度参与比较）
      const score = titleMatch ? Math.max(sim, 0.86) : sim;
      if (score > bestSim) {
        bestSim = score;
        best = item;
      }
    }
  }

  if (best) {
    const hasSignal = SUPERSEDE_RE.test(candText);
    if (hasSignal && best.type === 'decision') {
      return { kind: 'supersede', targetId: best.id };
    }
    return { kind: 'near', targetId: best.id };
  }

  return { kind: 'none', targetId: null };
}

/**
 * RRF 融合：sum(1/(k+rank))，rank 从 1 开始；
 * 若项无 rank 则按数组顺序视为名次。
 * @param {Array<Array<{id:any,rank?:number}>>} rankings
 * @param {number} [k=60]
 * @returns {Map<any, number>}
 */
export function rrfFuse(rankings, k = 60) {
  const map = new Map();
  const lists = Array.isArray(rankings) ? rankings : [];
  for (const list of lists) {
    if (!Array.isArray(list)) continue;
    list.forEach((item, idx) => {
      if (!item || item.id === undefined) return;
      const rank = Number.isFinite(item.rank) && item.rank > 0 ? item.rank : idx + 1;
      const score = 1 / (k + rank);
      map.set(item.id, (map.get(item.id) ?? 0) + score);
    });
  }
  return map;
}

/**
 * 衰减权重：
 * recency = 0.5^(ageDays/30)，age 取 updatedAt 与 lastAccessedAt 较新者距 now 天数；
 * accessBoost = 1 + min(0.5, 0.08*ln(1+accessCount))；
 * 返回 (0.4+0.6*importance)*(0.5+0.5*recency)*accessBoost，clamp [0.05,2]。
 * @param {{importance?:number,updatedAt?:number|string|Date,lastAccessedAt?:number|string|Date,accessCount?:number,now?:number}} [opts]
 * @returns {number}
 */
export function decayWeight({
  importance = 0.5,
  updatedAt,
  lastAccessedAt,
  accessCount = 0,
  now = Date.now(),
} = {}) {
  const toMs = (v) => {
    if (v === undefined || v === null) return null;
    if (v instanceof Date) return v.getTime();
    if (typeof v === 'number') return v;
    const t = Date.parse(v);
    return Number.isNaN(t) ? null : t;
  };

  const u = toMs(updatedAt);
  const a = toMs(lastAccessedAt);
  const latest = Math.max(u ?? -Infinity, a ?? -Infinity);
  const ageDays = latest === -Infinity ? 0 : Math.max(0, (now - latest) / 86400000);

  const recency = Math.pow(0.5, ageDays / 30);
  const accessBoost = 1 + Math.min(0.5, 0.08 * Math.log(1 + Math.max(0, accessCount)));

  const imp = Math.max(0, Math.min(1, Number(importance) || 0));
  const raw = (0.4 + 0.6 * imp) * (0.5 + 0.5 * recency) * accessBoost;
  return Math.max(0.05, Math.min(2, raw));
}

/**
 * 最终排序分：rrfScore/maxRrf * weight，保留 6 位小数；
 * maxRrf<=0 时归一化部分为 0。
 * @param {number} rrfScore
 * @param {number} maxRrf
 * @param {number} weight
 * @returns {number}
 */
export function finalRankScore(rrfScore, maxRrf, weight) {
  const norm = maxRrf > 0 ? (Number(rrfScore) || 0) / maxRrf : 0;
  const val = norm * (Number(weight) || 0);
  return Math.round(val * 1e6) / 1e6;
}

/**
 * 解析 Markdown 记忆卡：
 * 首个 # 标题为 title（无则 fallbackTitle）；
 * ## 元数据 下的 - Key: Value 行读 Type/Tags/Updated；
 * 正文信号用 classifyMemoryType 兜底 type；tags 按逗号/中文逗号拆分。
 * @param {string} markdown
 * @param {string} fallbackTitle
 * @returns {{title:string,type:string,tags:string[],updatedAt:string|null}}
 */
export function extractCardMeta(markdown, fallbackTitle) {
  const md = String(markdown ?? '');
  const lines = md.split(/\r?\n/);

  let title = '';
  let type = '';
  let tags = [];
  let updatedAt = null;

  // 标题：首个 # 行
  for (const line of lines) {
    const m = line.match(/^#\s+(.+?)\s*$/);
    if (m) {
      title = m[1].trim();
      break;
    }
  }

  // 元数据区
  let inMeta = false;
  for (const line of lines) {
    if (/^##\s*元数据\s*$/.test(line.trim())) {
      inMeta = true;
      continue;
    }
    if (inMeta) {
      if (/^##\s+/.test(line.trim())) break; // 下一个二级标题结束
      const m = line.match(/^\s*[-*]\s*([^:：]+)[:：]\s*(.*)$/);
      if (m) {
        const key = m[1].trim().toLowerCase();
        const val = m[2].trim();
        if (key === 'type') type = val.toLowerCase();
        else if (key === 'tags') {
          tags = val
            .split(/[,，]/)
            .map((t) => t.trim())
            .filter(Boolean);
        } else if (key === 'updated') updatedAt = val || null;
      }
    }
  }

  // 正文（去掉标题与元数据区）用于类型兜底
  const body = lines
    .filter((l) => !/^#\s+/.test(l.trim()))
    .join('\n');

  if (!type) {
    type = classifyMemoryType(body);
  }

  return {
    title: title || String(fallbackTitle ?? ''),
    type,
    tags,
    updatedAt,
  };
}