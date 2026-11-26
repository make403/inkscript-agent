import { createHash } from "node:crypto";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  statSync,
  renameSync,
  writeFileSync
} from "node:fs";
import { basename, extname, join, relative, resolve, sep } from "node:path";
import mammoth from "mammoth";
import WordExtractor from "word-extractor";
import XLSX from "xlsx";
import { PDFParse } from "pdf-parse";
import {
  classifyKnowledgeText,
  ensureKnowledgeTaxonomy,
  knowledgeTaxonomy
} from "./knowledge-taxonomy.mjs";

/*
 * 知识库文件保存原文件、converted.md 和 meta.json 三件套。检索只读转换后的
 * Markdown；原文件始终保留，方便以后重新解析或人工核对。
 */
const supportedExtensions = new Set([
  ".doc",
  ".docx",
  ".pdf",
  ".xls",
  ".xlsx",
  ".csv",
  ".md",
  ".txt"
]);

export function ensureKnowledgeRoot(dataDir) {
  const root = join(dataDir, "knowledge");
  mkdirSync(root, { recursive: true });
  ensureKnowledgeTaxonomy(root, (path, options) => mkdirSync(path, options));
  migrateLegacyKnowledgeDirectories(root);
  return root;
}

function migrateLegacyKnowledgeDirectories(root) {
  const canonical = new Set(knowledgeTaxonomy.map((group) => group.name));
  const archive = join(root, "归档", "旧分类");
  mkdirSync(archive, { recursive: true });

  for (const entry of readdirSync(root, { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name.startsWith(".") || canonical.has(entry.name)) continue;
    const source = join(root, entry.name);
    const baseTarget = join(archive, entry.name);
    const target = existsSync(baseTarget) ? `${baseTarget}-${Date.now()}` : baseTarget;
    try {
      renameSync(source, target);
    } catch {
      // Windows 上资源管理器或杀毒软件可能短暂锁住目录，保留原位比升级失败更安全。
    }
  }
}

function safePath(root, value = "") {
  const target = resolve(root, value);
  if (target !== root && !target.startsWith(`${root}${sep}`)) {
    throw new Error("Invalid knowledge path");
  }
  return target;
}

function safeName(value) {
  const name = String(value || "").trim().replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
  if (!name || name === "." || name === "..") throw new Error("Invalid name");
  return name;
}

export function createKnowledgeFolder(dataDir, parentPath, name) {
  const root = ensureKnowledgeRoot(dataDir);
  const parent = safePath(root, parentPath || "");
  if (!existsSync(parent) || !statSync(parent).isDirectory()) throw new Error("Parent folder does not exist");
  const target = join(parent, safeName(name));
  mkdirSync(target, { recursive: false });
  return relative(root, target).split(sep).join("/");
}

function markdownCell(value) {
  return String(value ?? "")
    .replace(/\|/g, "\\|")
    .replace(/\r?\n/g, "<br>")
    .trim();
}

function sheetToMarkdown(sheet) {
  const rows = XLSX.utils.sheet_to_json(sheet, { header: 1, raw: false, defval: "" });
  if (!rows.length) return "";
  const width = Math.max(...rows.map((row) => row.length));
  const normalized = rows.map((row) => Array.from({ length: width }, (_, index) => markdownCell(row[index])));
  const header = normalized[0];
  const divider = header.map(() => "---");
  return [
    `| ${header.join(" | ")} |`,
    `| ${divider.join(" | ")} |`,
    ...normalized.slice(1).map((row) => `| ${row.join(" | ")} |`)
  ].join("\n");
}

export async function convertFile(sourcePath) {
  const extension = extname(sourcePath).toLowerCase();
  if (!supportedExtensions.has(extension)) {
    throw new Error(`Unsupported file type: ${extension || "unknown"}`);
  }

  if (extension === ".docx") {
    const result = await mammoth.extractRawText({ path: sourcePath });
    return result.value.trim();
  }

  if (extension === ".doc") {
    const extractor = new WordExtractor();
    const document = await extractor.extract(sourcePath);
    return document.getBody().trim();
  }

  if ([".xls", ".xlsx", ".csv"].includes(extension)) {
    const workbook = extension === ".csv"
      ? XLSX.read(readFileSync(sourcePath, "utf8"), { type: "string" })
      : XLSX.readFile(sourcePath);
    return workbook.SheetNames.map((name) => {
      const table = sheetToMarkdown(workbook.Sheets[name]);
      return `## ${name}\n\n${table || "（空表）"}`;
    }).join("\n\n");
  }

  if (extension === ".pdf") {
    const parser = new PDFParse({ data: readFileSync(sourcePath) });
    try {
      const result = await parser.getText();
      return result.text.trim();
    } finally {
      await parser.destroy();
    }
  }

  return readFileSync(sourcePath, "utf8").trim();
}

export async function importKnowledgeFiles(dataDir, db, options) {
  const root = ensureKnowledgeRoot(dataDir);
  const targetFolder = safePath(root, options.targetPath || "知识");
  mkdirSync(targetFolder, { recursive: true });
  const results = [];

  for (const sourcePath of options.paths || []) {
    if (!existsSync(sourcePath) || !statSync(sourcePath).isFile()) {
      results.push({ sourcePath, status: "failed", error: "File not found" });
      continue;
    }
    const extension = extname(sourcePath).toLowerCase();
    if (!supportedExtensions.has(extension)) {
      results.push({ sourcePath, status: "failed", error: `Unsupported file type: ${extension}` });
      continue;
    }

    const hash = createHash("sha256").update(readFileSync(sourcePath)).digest("hex").slice(0, 10);
    const sourceName = basename(sourcePath);
    const assetName = `${safeName(basename(sourcePath, extension))}-${hash}`;
    const assetDir = join(targetFolder, assetName);
    mkdirSync(assetDir, { recursive: true });
    const originalPath = join(assetDir, `source${extension}`);
    copyFileSync(sourcePath, originalPath);

    const converted = await convertFile(sourcePath);
    const autoPath = !options.targetPath || options.targetPath === "auto" || options.targetPath === "知识"
      ? classifyKnowledgeText(converted)
      : options.targetPath;
    const finalFolder = safePath(root, autoPath);
    mkdirSync(finalFolder, { recursive: true });
    const finalAssetDir = existsSync(join(finalFolder, assetName))
      ? join(finalFolder, `${assetName}-${Date.now()}`)
      : join(finalFolder, assetName);
    renameSync(assetDir, finalAssetDir);
    const metadata = {
      id: `KB-${hash.toUpperCase()}`,
      title: basename(sourcePath, extension),
      sourceFile: sourceName,
      sourceFormat: extension.replace(".", ""),
      targetPath: relative(root, finalAssetDir).split(sep).join("/"),
      classification: autoPath,
      rightsStatus: options.rightsStatus || "owned",
      allowedUse: options.allowedUse || "full",
      status: "ready",
      convertedAt: new Date().toISOString(),
      originalHash: hash
    };
    const markdown = [
      "---",
      `title: ${JSON.stringify(metadata.title)}`,
      `source_file: ${JSON.stringify(sourceName)}`,
      `rights_status: ${metadata.rightsStatus}`,
      `allowed_use: ${metadata.allowedUse}`,
      `converted_at: ${metadata.convertedAt}`,
      "---",
      "",
      `# ${metadata.title}`,
      "",
      converted
    ].join("\n");
    writeFileSync(join(finalAssetDir, "converted.md"), markdown, "utf8");
    writeFileSync(join(finalAssetDir, "meta.json"), JSON.stringify(metadata, null, 2), "utf8");
    writeLongTermMemory(finalAssetDir, metadata, converted);

    const timestamp = new Date().toISOString();
    db.prepare(`
      INSERT INTO knowledge_sources (id, title, path, rights_status, allowed_use, status, metadata_json, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, 'ready', ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        title = excluded.title,
        path = excluded.path,
        rights_status = excluded.rights_status,
        allowed_use = excluded.allowed_use,
        status = excluded.status,
        metadata_json = excluded.metadata_json,
        updated_at = excluded.updated_at
    `).run(
      metadata.id,
      metadata.title,
      metadata.targetPath,
      metadata.rightsStatus,
      metadata.allowedUse,
      JSON.stringify(metadata),
      timestamp,
      timestamp
    );
    results.push({
      ...metadata,
      status: "converted",
      convertedPath: join(finalAssetDir, "converted.md")
    });
  }

  return results;
}

export function upsertGeneratedKnowledgeAsset(dataDir, db, options) {
  const root = ensureKnowledgeRoot(dataDir);
  const title = safeName(options.title || "未命名剧本");
  const conversationId = String(options.conversationId || "");
  const assetRoot = safePath(root, options.rootFolder || "项目");
  mkdirSync(assetRoot, { recursive: true });

  let target = options.existingPath
    ? safePath(root, options.existingPath)
    : join(assetRoot, title);
  if (!options.existingPath && existsSync(target)) {
    const existingMetaPath = join(target, "meta.json");
    if (existsSync(existingMetaPath)) {
      const existingMeta = JSON.parse(readFileSync(existingMetaPath, "utf8"));
      if (existingMeta.conversationId && existingMeta.conversationId !== conversationId) {
        const suffix = createHash("sha256").update(conversationId || title).digest("hex").slice(0, 6);
        target = join(assetRoot, `${title}-${suffix}`);
      }
    }
  }
  mkdirSync(target, { recursive: true });

  const targetPath = relative(root, target).split(sep).join("/");
  const id = `${options.idPrefix || "KB-GEN"}-${createHash("sha256")
    .update(`${conversationId}:${targetPath}`)
    .digest("hex")
    .slice(0, 12)
    .toUpperCase()}`;
  const timestamp = new Date().toISOString();
  let content = String(options.content || "").trim();
  const convertedPath = join(target, "converted.md");
  if (options.append && existsSync(convertedPath)) {
    const existing = readFileSync(convertedPath, "utf8")
      .replace(/^---[\s\S]*?---\s*/, "")
      .replace(/^#\s+.*(?:\r?\n)+/, "")
      .trim();
    content = [existing, content].filter(Boolean).join("\n\n");
  }
  const metadata = {
    id,
    title,
    sourceFile: options.sourceFile || `${title}.md`,
    sourceFormat: options.sourceFormat || "generated_markdown",
    targetPath,
    classification: options.classification || "项目",
    rightsStatus: options.rightsStatus || "owned",
    allowedUse: options.allowedUse || "full",
    status: "ready",
    type: options.assetType || "ai_project_learning",
    conversationId,
    projectId: options.projectId || null,
    presetId: options.presetId || null,
    mode: options.mode || null,
    genre: options.genre || null,
    score: options.score ?? null,
    completedAt: options.completedAt || timestamp,
    sources: Array.isArray(options.sources) ? options.sources : [],
    convertedAt: timestamp,
    originalHash: createHash("sha256").update(content).digest("hex").slice(0, 10)
  };
  const markdown = [
    "---",
    `title: ${JSON.stringify(metadata.title)}`,
    `source_file: ${JSON.stringify(metadata.sourceFile)}`,
    `rights_status: ${metadata.rightsStatus}`,
    `allowed_use: ${metadata.allowedUse}`,
    `converted_at: ${metadata.convertedAt}`,
    "---",
    "",
    `# ${metadata.title}`,
    "",
    content
  ].join("\n");
  writeFileSync(convertedPath, markdown, "utf8");
  writeFileSync(join(target, "meta.json"), JSON.stringify(metadata, null, 2), "utf8");
  writeLongTermMemory(target, metadata, content);

  db.prepare(`
    INSERT INTO knowledge_sources (id, title, path, rights_status, allowed_use, status, metadata_json, created_at, updated_at)
    VALUES (?, ?, ?, ?, ?, 'ready', ?, ?, ?)
    ON CONFLICT(id) DO UPDATE SET
      title = excluded.title,
      path = excluded.path,
      rights_status = excluded.rights_status,
      allowed_use = excluded.allowed_use,
      status = excluded.status,
      metadata_json = excluded.metadata_json,
      updated_at = excluded.updated_at
  `).run(
    metadata.id,
    metadata.title,
    metadata.targetPath,
    metadata.rightsStatus,
    metadata.allowedUse,
    JSON.stringify(metadata),
    timestamp,
    timestamp
  );

  return {
    ...metadata,
    convertedPath
  };
}

export function createProjectKnowledgeBase(dataDir, db, options) {
  return upsertGeneratedKnowledgeAsset(dataDir, db, {
    ...options,
    rootFolder: "项目",
    idPrefix: "KB-PROJ",
    classification: "项目",
    assetType: "ai_project_learning",
    sourceFormat: "generated_markdown"
  });
}

function writeLongTermMemory(assetDir, metadata, text) {
  const chunks = [];
  let buffer = "";
  for (const paragraph of text.split(/\n{2,}/)) {
    const next = buffer ? `${buffer}\n\n${paragraph}` : paragraph;
    if (next.length > 1200 && buffer) {
      chunks.push(buffer);
      buffer = paragraph;
    } else {
      buffer = next;
    }
  }
  if (buffer.trim()) chunks.push(buffer.trim());

  const lines = chunks.map((content, index) => JSON.stringify({
    chunk_id: `${metadata.id}-C${String(index + 1).padStart(4, "0")}`,
    title: metadata.title,
    classification: metadata.classification,
    rights_status: metadata.rightsStatus,
    allowed_use: metadata.allowedUse,
    source_path: metadata.targetPath,
    content
  }));
  writeFileSync(join(assetDir, "chunks.jsonl"), lines.join("\n"), "utf8");

  const headings = text
    .split(/\r?\n/)
    .filter((line) => /^#{1,4}\s+/.test(line.trim()))
    .slice(0, 30);
  const memory = [
    "# 长期记忆",
    "",
    `- 标题：${metadata.title}`,
    `- 类型：${metadata.classification}`,
    `- 来源：${metadata.sourceFile}`,
    `- 版权：${metadata.rightsStatus}`,
    `- 使用范围：${metadata.allowedUse}`,
    `- 分块数量：${chunks.length}`,
    "",
    "## 结构索引",
    "",
    ...(headings.length ? headings : ["暂无标题结构"])
  ].join("\n");
  writeFileSync(join(assetDir, "memory.md"), memory, "utf8");
}

export function listKnowledgeTree(dataDir, relativePath = "") {
  const root = ensureKnowledgeRoot(dataDir);
  const current = safePath(root, relativePath);
  if (!existsSync(current)) throw new Error("Knowledge path not found");
  const taxonomyOrder = new Map(
    knowledgeTaxonomy.map((group, index) => [group.name, index])
  );
  return readdirSync(current, { withFileTypes: true })
    .filter((entry) => !entry.name.startsWith("."))
    .map((entry) => {
      const full = join(current, entry.name);
      const itemPath = relative(root, full).split(sep).join("/");
      if (entry.isDirectory()) {
        return {
          type: "folder",
          name: entry.name,
          path: itemPath,
          children: listKnowledgeTree(dataDir, itemPath)
        };
      }
      const metaPath = join(current, entry.name, "meta.json");
      const extension = extname(entry.name).toLowerCase();
      return {
        type: "file",
        name: entry.name,
        path: itemPath,
        extension,
        size: statSync(full).size,
        converted: existsSync(metaPath),
        meta: existsSync(metaPath) ? JSON.parse(readFileSync(metaPath, "utf8")) : null
      };
    })
    .sort((a, b) => {
      if (a.type !== b.type) return a.type === "folder" ? -1 : 1;
      const aOrder = taxonomyOrder.get(a.name) ?? Number.MAX_SAFE_INTEGER;
      const bOrder = taxonomyOrder.get(b.name) ?? Number.MAX_SAFE_INTEGER;
      if (aOrder !== bOrder) return aOrder - bOrder;
      return a.name.localeCompare(b.name, "zh-CN");
    });
}

export function readKnowledgeDocument(dataDir, relativePath) {
  const root = ensureKnowledgeRoot(dataDir);
  const assetPath = safePath(root, relativePath);
  const markdownPath = existsSync(assetPath) && statSync(assetPath).isDirectory()
    ? join(assetPath, "converted.md")
    : assetPath;
  if (!existsSync(markdownPath)) throw new Error("Converted document not found");
  return {
    path: relative(root, markdownPath).split(sep).join("/"),
    content: readFileSync(markdownPath, "utf8")
  };
}

export function searchKnowledge(dataDir, query, limit = 5) {
  const root = ensureKnowledgeRoot(dataDir);
  const terms = String(query || "")
    .toLowerCase()
    .split(/[\s，。！？、；：]+/)
    .filter((term) => term.length >= 2);
  if (!terms.length) return [];
  const hits = [];

  function walk(directory) {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      if (entry.name.startsWith(".")) continue;
      const full = join(directory, entry.name);
      if (entry.isDirectory()) {
        if (relative(root, full).split(sep).join("/") === "归档") continue;
        const metaPath = join(full, "meta.json");
        const markdownPath = join(full, "converted.md");
        if (existsSync(metaPath) && existsSync(markdownPath)) {
          const meta = JSON.parse(readFileSync(metaPath, "utf8"));
          if (meta.allowedUse === "full") {
            const content = readFileSync(markdownPath, "utf8");
            const lower = content.toLowerCase();
            const score = terms.reduce((sum, term) => sum + (lower.includes(term) ? 1 : 0), 0);
            if (score > 0) {
              hits.push({
                id: meta.id,
                title: meta.title,
                path: relative(root, markdownPath).split(sep).join("/"),
                score,
                snippet: content.slice(Math.max(0, lower.indexOf(terms[0]) - 80), lower.indexOf(terms[0]) + 220).trim()
              });
            }
          }
        } else {
          walk(full);
        }
      }
    }
  }

  walk(root);
  return hits.sort((a, b) => b.score - a.score).slice(0, limit);
}

export function getKnowledgeMemoryStats(dataDir) {
  const root = ensureKnowledgeRoot(dataDir);
  let documents = 0;
  let chunks = 0;

  function walk(directory) {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      if (entry.name.startsWith(".")) continue;
      const full = join(directory, entry.name);
      if (!entry.isDirectory()) continue;
      const memoryPath = join(full, "memory.md");
      const chunksPath = join(full, "chunks.jsonl");
      if (existsSync(memoryPath)) {
        documents += 1;
        if (existsSync(chunksPath)) {
          chunks += readFileSync(chunksPath, "utf8").split(/\r?\n/).filter(Boolean).length;
        }
      } else {
        walk(full);
      }
    }
  }

  walk(root);
  return { documents, chunks };
}
