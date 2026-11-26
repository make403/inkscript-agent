/*
 * 记忆索引层：Markdown 卡片仍是事实源，本层只做可重建的 SQLite 索引。
 * - memory_cards：卡片级元数据（类型/重要性/衰减/访问统计/向量/推翻标记）
 * - memory_card_chunks + memory_fts(FTS5 trigram)：分块级 BM25 关键词检索
 * 检索 = FTS5 BM25 与向量余弦两路 → RRF 融合 → 乘衰减权重（memory-core.decayWeight）。
 * 向量缺失或未配置时自动只有 FTS 一路，不报错。
 */
import {
  chunkText,
  contentHash,
  decayWeight,
  finalRankScore,
  normalizeTitleKey,
  rrfFuse,
  textSimilarity
} from "./memory-core.mjs";
import { blobToVector, cosineSimilarity, vectorToBlob } from "./memory-embeddings.mjs";

export function ensureMemorySchema(db) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS memory_cards (
      id TEXT PRIMARY KEY,
      workspace TEXT NOT NULL,
      path TEXT NOT NULL,
      title TEXT NOT NULL,
      title_key TEXT NOT NULL,
      type TEXT NOT NULL DEFAULT 'fact',
      importance REAL NOT NULL DEFAULT 0.5,
      decayed_importance REAL,
      tags_json TEXT NOT NULL DEFAULT '[]',
      text TEXT NOT NULL DEFAULT '',
      content_hash TEXT NOT NULL,
      embedding BLOB,
      embedding_model TEXT,
      superseded_by TEXT,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL,
      last_accessed_at TEXT,
      access_count INTEGER NOT NULL DEFAULT 0,
      UNIQUE(workspace, path)
    );
    CREATE INDEX IF NOT EXISTS idx_memory_cards_workspace
      ON memory_cards(workspace, superseded_by);
    CREATE TABLE IF NOT EXISTS memory_card_chunks (
      card_id TEXT NOT NULL,
      chunk_index INTEGER NOT NULL,
      text TEXT NOT NULL,
      PRIMARY KEY (card_id, chunk_index)
    );
  `);
  // FTS5 是可选能力：个别 SQLite 构建缺失时降级为 LIKE 扫描，不阻断启动。
  let ftsAvailable = true;
  try {
    db.exec(`
      CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
        text, card_id UNINDEXED, workspace UNINDEXED, tokenize='trigram'
      );
    `);
  } catch {
    ftsAvailable = false;
  }
  return { ftsAvailable };
}

export function cardIdFor(workspace, relativePath) {
  return `${workspace}::${relativePath}`;
}

function queryTrigrams(query) {
  const cleaned = String(query || "").toLowerCase().replace(/[\s\p{P}]+/gu, "");
  const grams = new Set();
  for (let index = 0; index + 3 <= cleaned.length; index += 1) {
    grams.add(cleaned.slice(index, index + 3));
  }
  return [...grams].slice(0, 32);
}

export function createMemoryIndex(db, { embedder = null } = {}) {
  const { ftsAvailable } = ensureMemorySchema(db);

  const upsertCard = db.prepare(`
    INSERT INTO memory_cards (
      id, workspace, path, title, title_key, type, importance, decayed_importance,
      tags_json, text, content_hash, embedding, embedding_model, superseded_by,
      created_at, updated_at, last_accessed_at, access_count
    ) VALUES (
      @id, @workspace, @path, @title, @titleKey, @type, @importance, NULL,
      @tagsJson, @text, @contentHash, NULL, NULL, NULL,
      @createdAt, @updatedAt, NULL, 0
    )
    ON CONFLICT(id) DO UPDATE SET
      title = excluded.title,
      title_key = excluded.title_key,
      type = excluded.type,
      importance = excluded.importance,
      decayed_importance = NULL,
      tags_json = excluded.tags_json,
      text = excluded.text,
      content_hash = excluded.content_hash,
      embedding = CASE WHEN excluded.content_hash = memory_cards.content_hash
        THEN memory_cards.embedding ELSE NULL END,
      embedding_model = CASE WHEN excluded.content_hash = memory_cards.content_hash
        THEN memory_cards.embedding_model ELSE NULL END,
      updated_at = excluded.updated_at
  `);

  function rebuildChunks(cardId, workspace, content) {
    db.prepare("DELETE FROM memory_card_chunks WHERE card_id = ?").run(cardId);
    if (ftsAvailable) db.prepare("DELETE FROM memory_fts WHERE card_id = ?").run(cardId);
    const chunks = chunkText(content);
    const insertChunk = db.prepare(
      "INSERT INTO memory_card_chunks (card_id, chunk_index, text) VALUES (?, ?, ?)"
    );
    const insertFts = ftsAvailable
      ? db.prepare("INSERT INTO memory_fts (text, card_id, workspace) VALUES (?, ?, ?)")
      : null;
    for (const chunk of chunks) {
      insertChunk.run(cardId, chunk.index, chunk.text);
      if (insertFts) insertFts.run(chunk.text, cardId, workspace);
    }
    return chunks.length;
  }

  /*
   * 增量同步：cards 为服务层从 Markdown 扫描得到的全量清单。
   * hash 未变的卡跳过（保留访问统计与向量），变更/新增重建分块，消失的卡删除。
   */
  function syncCards(workspace, cards) {
    const existing = new Map(
      db.prepare("SELECT id, path, content_hash FROM memory_cards WHERE workspace = ?")
        .all(workspace)
        .map((row) => [row.path, row])
    );
    const seenPaths = new Set();
    let added = 0;
    let updated = 0;
    let removed = 0;
    let unchanged = 0;
    const apply = db.transaction(() => {
      for (const card of cards) {
        seenPaths.add(card.path);
        const id = cardIdFor(workspace, card.path);
        const hash = card.contentHash || contentHash(card.content || "");
        const previous = existing.get(card.path);
        if (previous && previous.content_hash === hash) {
          unchanged += 1;
          continue;
        }
        upsertCard.run({
          id,
          workspace,
          path: card.path,
          title: card.title || card.path,
          titleKey: normalizeTitleKey(card.title || card.path),
          type: card.type || "fact",
          importance: typeof card.importance === "number" ? card.importance : 0.5,
          tagsJson: JSON.stringify(card.tags || []),
          text: String(card.content || "").slice(0, 8000),
          contentHash: hash,
          createdAt: card.createdAt || card.updatedAt || new Date().toISOString(),
          updatedAt: card.updatedAt || new Date().toISOString()
        });
        rebuildChunks(id, workspace, card.content || "");
        if (previous) updated += 1;
        else added += 1;
      }
      for (const [path, row] of existing) {
        if (seenPaths.has(path)) continue;
        db.prepare("DELETE FROM memory_cards WHERE id = ?").run(row.id);
        db.prepare("DELETE FROM memory_card_chunks WHERE card_id = ?").run(row.id);
        if (ftsAvailable) db.prepare("DELETE FROM memory_fts WHERE card_id = ?").run(row.id);
        removed += 1;
      }
    });
    apply();
    return { added, updated, removed, unchanged, total: cards.length };
  }

  /* 给尚无向量的卡补向量；任何失败都吞掉并返回已完成数，绝不阻断主流程。 */
  async function embedPending(workspace, { limit = 64 } = {}) {
    if (!embedder) return { embedded: 0, available: false };
    const rows = db.prepare(`
      SELECT id, title, text FROM memory_cards
      WHERE workspace = ? AND superseded_by IS NULL
        AND (embedding IS NULL OR embedding_model IS NOT ?)
      LIMIT ?
    `).all(workspace, embedder.model, limit);
    if (!rows.length) return { embedded: 0, available: true };
    let embedded = 0;
    try {
      const vectors = await embedder.embed(rows.map((row) => `${row.title}\n${row.text.slice(0, 2000)}`));
      const update = db.prepare(
        "UPDATE memory_cards SET embedding = ?, embedding_model = ? WHERE id = ?"
      );
      const apply = db.transaction(() => {
        rows.forEach((row, index) => {
          if (vectors[index] && vectors[index].length) {
            update.run(vectorToBlob(vectors[index]), embedder.model, row.id);
            embedded += 1;
          }
        });
      });
      apply();
    } catch {
      return { embedded: 0, available: true, failed: true };
    }
    return { embedded, available: true };
  }

  function ftsRanking(workspace, query) {
    const grams = queryTrigrams(query);
    if (ftsAvailable && grams.length) {
      const match = grams.map((gram) => `"${gram.replace(/"/g, "")}"`).join(" OR ");
      try {
        const rows = db.prepare(`
          SELECT card_id, bm25(memory_fts) AS score FROM memory_fts
          WHERE memory_fts MATCH ? AND workspace = ?
          ORDER BY score ASC LIMIT 80
        `).all(match, workspace);
        const ranking = [];
        const seen = new Set();
        for (const row of rows) {
          if (seen.has(row.card_id)) continue;
          seen.add(row.card_id);
          ranking.push({ id: row.card_id });
        }
        if (ranking.length) return ranking;
      } catch {
        // MATCH 语法异常时落到 LIKE 兜底。
      }
    }
    // 兜底：短查询或 FTS 不可用时按关键词 LIKE 扫描分块（当前规模足够）。
    const terms = String(query || "").split(/[\s，。、；：？！,.!?]+/).filter((term) => term.length >= 2);
    if (!terms.length) return [];
    const counts = new Map();
    const rows = db.prepare(`
      SELECT c.card_id FROM memory_card_chunks c
      JOIN memory_cards m ON m.id = c.card_id
      WHERE m.workspace = ? AND m.superseded_by IS NULL AND c.text LIKE ?
    `);
    for (const term of terms.slice(0, 4)) {
      for (const row of rows.all(workspace, `%${term}%`)) {
        counts.set(row.card_id, (counts.get(row.card_id) || 0) + 1);
      }
    }
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([id]) => ({ id }));
  }

  function vectorRanking(workspace, queryEmbedding, limit = 24) {
    if (!queryEmbedding) return [];
    const rows = db.prepare(`
      SELECT id, embedding FROM memory_cards
      WHERE workspace = ? AND superseded_by IS NULL AND embedding IS NOT NULL
    `).all(workspace);
    return rows
      .map((row) => ({ id: row.id, score: cosineSimilarity(queryEmbedding, blobToVector(row.embedding)) }))
      .filter((row) => row.score > 0.15)
      .sort((a, b) => b.score - a.score)
      .slice(0, limit)
      .map(({ id }) => ({ id }));
  }

  function search(workspace, query, { limit = 5, queryEmbedding = null, now = Date.now(), touch = true } = {}) {
    const rankings = [];
    const fts = ftsRanking(workspace, query);
    if (fts.length) rankings.push(fts);
    const vector = vectorRanking(workspace, queryEmbedding);
    if (vector.length) rankings.push(vector);
    if (!rankings.length) return [];
    const fused = rrfFuse(rankings);
    const maxRrf = Math.max(...fused.values());
    const getCard = db.prepare("SELECT * FROM memory_cards WHERE id = ?");
    const scored = [];
    for (const [id, rrf] of fused) {
      const card = getCard.get(id);
      if (!card || card.workspace !== workspace || card.superseded_by) continue;
      const weight = decayWeight({
        importance: card.decayed_importance ?? card.importance,
        updatedAt: card.updated_at,
        lastAccessedAt: card.last_accessed_at,
        accessCount: card.access_count,
        now
      });
      scored.push({ card, score: finalRankScore(rrf, maxRrf, weight), rrf });
    }
    scored.sort((a, b) => b.score - a.score);
    const top = scored.slice(0, limit);
    if (touch && top.length) {
      const touchStmt = db.prepare(`
        UPDATE memory_cards
        SET access_count = access_count + 1, last_accessed_at = ?
        WHERE id = ?
      `);
      const apply = db.transaction(() => {
        for (const item of top) touchStmt.run(new Date(now).toISOString(), item.card.id);
      });
      apply();
    }
    return top.map(({ card, score }) => ({
      id: card.id,
      path: card.path,
      title: card.title,
      type: card.type,
      importance: card.decayed_importance ?? card.importance,
      score,
      snippet: String(card.text || "").replace(/\s+/g, " ").slice(0, 220),
      updatedAt: card.updated_at
    }));
  }

  function listCards(workspace) {
    return db.prepare(`
      SELECT id, path, title, title_key AS titleKey, type, importance,
        decayed_importance AS decayedImportance, content_hash AS contentHash,
        text, superseded_by AS supersededBy, updated_at AS updatedAt,
        last_accessed_at AS lastAccessedAt, access_count AS accessCount
      FROM memory_cards WHERE workspace = ?
    `).all(workspace);
  }

  function markSuperseded(workspace, oldId, newId) {
    const result = db.prepare(`
      UPDATE memory_cards SET superseded_by = ?
      WHERE id = ? AND workspace = ? AND superseded_by IS NULL
    `).run(newId, oldId, workspace);
    return result.changes > 0;
  }

  /*
   * 整合（只动索引层，不删 Markdown 文件）：
   * - 高度相似（标题键相同或正文相似度 >= threshold）的卡，低重要性/较旧者标记 superseded；
   * - 90 天未更新未访问且有效重要性 < 0.35 的卡，decayed_importance 再打八折（下限 0.05）。
   */
  function consolidate(workspace, { similarityThreshold = 0.92, now = Date.now() } = {}) {
    const cards = listCards(workspace).filter((card) => !card.supersededBy);
    let merged = 0;
    const dead = new Set();
    for (let i = 0; i < cards.length; i += 1) {
      if (dead.has(cards[i].id)) continue;
      for (let j = i + 1; j < cards.length; j += 1) {
        if (dead.has(cards[j].id)) continue;
        const a = cards[i];
        const b = cards[j];
        const similar = a.titleKey === b.titleKey
          || textSimilarity(a.text, b.text) >= similarityThreshold;
        if (!similar) continue;
        const winner = (b.importance ?? 0.5) > (a.importance ?? 0.5)
          || ((b.importance ?? 0.5) === (a.importance ?? 0.5) && String(b.updatedAt) > String(a.updatedAt))
          ? b : a;
        const loser = winner === a ? b : a;
        if (markSuperseded(workspace, loser.id, winner.id)) {
          dead.add(loser.id);
          merged += 1;
        }
      }
    }
    let decayed = 0;
    const cutoff = now - 90 * 24 * 60 * 60 * 1000;
    const decayStmt = db.prepare(
      "UPDATE memory_cards SET decayed_importance = ? WHERE id = ?"
    );
    for (const card of cards) {
      if (dead.has(card.id)) continue;
      const effective = card.decayedImportance ?? card.importance ?? 0.5;
      const lastTouched = Math.max(
        Date.parse(card.updatedAt || "") || 0,
        Date.parse(card.lastAccessedAt || "") || 0
      );
      if (lastTouched && lastTouched < cutoff && effective < 0.35 && effective > 0.05) {
        decayStmt.run(Math.max(0.05, Number((effective * 0.8).toFixed(3))), card.id);
        decayed += 1;
      }
    }
    return { merged, decayed };
  }

  /* Hot-Index 数据：按衰减权重 × 重要性静态排序，服务层据此重建 Markdown。 */
  function hotList(workspace, { limit = 10, now = Date.now() } = {}) {
    const rows = db.prepare(`
      SELECT * FROM memory_cards
      WHERE workspace = ? AND superseded_by IS NULL
    `).all(workspace);
    return rows
      .map((card) => ({
        title: card.title,
        path: card.path,
        type: card.type,
        score: decayWeight({
          importance: card.decayed_importance ?? card.importance,
          updatedAt: card.updated_at,
          lastAccessedAt: card.last_accessed_at,
          accessCount: card.access_count,
          now
        }) * (card.decayed_importance ?? card.importance)
      }))
      .sort((a, b) => b.score - a.score)
      .slice(0, limit);
  }

  function stats(workspace) {
    const row = db.prepare(`
      SELECT COUNT(*) AS total,
        SUM(CASE WHEN embedding IS NOT NULL THEN 1 ELSE 0 END) AS embedded,
        SUM(CASE WHEN superseded_by IS NOT NULL THEN 1 ELSE 0 END) AS superseded
      FROM memory_cards WHERE workspace = ?
    `).get(workspace);
    return {
      cards: row?.total || 0,
      embedded: row?.embedded || 0,
      superseded: row?.superseded || 0,
      ftsAvailable,
      vectorAvailable: Boolean(embedder)
    };
  }

  return {
    syncCards,
    embedPending,
    search,
    listCards,
    markSuperseded,
    consolidate,
    hotList,
    stats,
    ftsAvailable,
    vectorAvailable: Boolean(embedder)
  };
}
