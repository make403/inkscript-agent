/*
 * 记忆向量通道：调用 OpenAI 兼容模型服务的 /embeddings 接口。
 * 没有完整配置（baseUrl/apiKey/model 任一缺失）时返回 null，检索自动降级为纯 FTS5；
 * 调用失败由调用方捕获并降级，本模块只负责协议与向量编解码。
 */

export function vectorToBlob(vector) {
  const array = vector instanceof Float32Array ? vector : Float32Array.from(vector || []);
  return Buffer.from(array.buffer, array.byteOffset, array.byteLength);
}

export function blobToVector(blob) {
  if (!blob || !blob.length) return null;
  const buffer = Buffer.isBuffer(blob) ? blob : Buffer.from(blob);
  const copy = new Float32Array(buffer.length / 4);
  copy.set(new Float32Array(buffer.buffer, buffer.byteOffset, Math.floor(buffer.length / 4)));
  return copy;
}

export function cosineSimilarity(a, b) {
  if (!a || !b || a.length !== b.length || a.length === 0) return 0;
  let dot = 0;
  let normA = 0;
  let normB = 0;
  for (let index = 0; index < a.length; index += 1) {
    dot += a[index] * b[index];
    normA += a[index] * a[index];
    normB += b[index] * b[index];
  }
  if (!normA || !normB) return 0;
  return dot / (Math.sqrt(normA) * Math.sqrt(normB));
}

export function createEmbedder({ baseUrl, apiKey, model, fetchImpl, timeoutMs = 15000 } = {}) {
  const endpoint = String(baseUrl || "").trim().replace(/\/+$/, "");
  if (!endpoint || !apiKey || !model) return null;
  const fetcher = fetchImpl || globalThis.fetch;
  if (typeof fetcher !== "function") return null;
  return {
    model,
    async embed(texts) {
      const inputs = (Array.isArray(texts) ? texts : [texts]).map((text) => String(text || "").slice(0, 8000));
      if (!inputs.length) return [];
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const response = await fetcher(`${endpoint}/embeddings`, {
          method: "POST",
          headers: {
            "content-type": "application/json",
            authorization: `Bearer ${apiKey}`
          },
          body: JSON.stringify({ model, input: inputs }),
          signal: controller.signal
        });
        if (!response.ok) throw new Error(`embeddings HTTP ${response.status}`);
        const payload = await response.json();
        const rows = Array.isArray(payload?.data) ? [...payload.data] : [];
        rows.sort((a, b) => (a.index ?? 0) - (b.index ?? 0));
        if (rows.length !== inputs.length) throw new Error("embeddings response size mismatch");
        return rows.map((row) => Float32Array.from(row.embedding || []));
      } finally {
        clearTimeout(timer);
      }
    }
  };
}

/*
 * 服务端独立部署时可用环境变量开启向量通道：
 * INKSCRIPT_EMBEDDING_BASE_URL / INKSCRIPT_EMBEDDING_API_KEY / INKSCRIPT_EMBEDDING_MODEL。
 * 桌面端由 Electron 主进程在拉起后端时按当前模型服务配置注入同样的变量。
 */
export function embedderFromEnv(env = process.env, fetchImpl) {
  return createEmbedder({
    baseUrl: env.INKSCRIPT_EMBEDDING_BASE_URL,
    apiKey: env.INKSCRIPT_EMBEDDING_API_KEY,
    model: env.INKSCRIPT_EMBEDDING_MODEL,
    fetchImpl
  });
}
