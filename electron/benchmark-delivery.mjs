import { promises as fs } from "node:fs";
import { basename, extname, join, relative, resolve } from "node:path";
import { createSimpleDocxBuffer, createZipArchive } from "./docx-writer.mjs";

/*
 * 复刻模式最终交付四份正式文件，并额外打一个 zip 方便客户机取走。
 * 中间脚本、rules.json 和正文片段可以留在临时目录，但不能混进正式压缩包。
 */
const deliveryExtensions = new Set([".docx", ".txt", ".md"]);
const formalFilePattern = /中文口语化规整稿|换皮版|整理报告|换皮对照表/;
const ignoredDirectories = new Set([
  ".git",
  "node_modules",
  "dist",
  "release",
  "resources",
  "out",
  ".cache"
]);

const formalRoles = [
  { key: "stage1", pattern: /中文口语化规整稿/, preferred: [".docx", ".txt"] },
  { key: "stage1-report", pattern: /整理报告/, preferred: [".md", ".txt"] },
  { key: "stage2", pattern: /换皮版/, preferred: [".docx", ".txt"] },
  { key: "stage2-report", pattern: /换皮对照表/, preferred: [".md", ".txt"] }
];

function safeName(value, fallback = "对标项目") {
  const name = String(value || fallback)
    .trim()
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-")
    .replace(/[.\s]+$/g, "")
    .slice(0, 80);
  return name && name !== "." && name !== ".." ? name : fallback;
}

async function walkFiles(root, depth = 0, output = [], maxDepth = 4) {
  if (!root || depth > maxDepth || output.length >= 3000) return output;
  let entries = [];
  try {
    entries = await fs.readdir(root, { withFileTypes: true });
  } catch {
    return output;
  }
  for (const entry of entries) {
    if (ignoredDirectories.has(entry.name)) continue;
    const fullPath = join(root, entry.name);
    if (entry.isDirectory()) {
      await walkFiles(fullPath, depth + 1, output, maxDepth);
    } else if (entry.isFile()) {
      output.push(fullPath);
    }
    if (output.length >= 3000) break;
  }
  return output;
}

async function collectRecentFiles(root, sinceMs, options = {}) {
  const files = await walkFiles(root, 0, [], options.maxDepth || 4);
  const results = [];
  for (const filePath of files) {
    const extension = extname(filePath).toLowerCase();
    if (!deliveryExtensions.has(extension)) continue;
    const fileName = basename(filePath);
    if (!options.includeAll && !formalFilePattern.test(fileName)) continue;
    try {
      const stat = await fs.stat(filePath);
      if (stat.mtimeMs < sinceMs - 5000) continue;
      results.push({ path: filePath, fileName, size: stat.size, mtimeMs: stat.mtimeMs });
    } catch {
      // Ignore files removed while the package is being assembled.
    }
  }
  return results;
}

function extensionRank(fileName, preferred) {
  const extension = extname(fileName).toLowerCase();
  const index = preferred.indexOf(extension);
  return index >= 0 ? index : preferred.length + 1;
}

function selectFormalFiles(candidateFiles) {
  const selected = new Map();
  for (const role of formalRoles) {
    const matches = candidateFiles
      .filter((file) => role.pattern.test(file.fileName))
      .sort((left, right) => (
        extensionRank(left.fileName, role.preferred) - extensionRank(right.fileName, role.preferred)
        || right.mtimeMs - left.mtimeMs
      ));
    if (matches[0]) selected.set(role.key, matches[0]);
  }
  return selected;
}

function normalizeFormalName(roleKey, fileName) {
  const desiredExtension = ["stage1", "stage2"].includes(roleKey) ? ".docx" : ".md";
  const currentExtension = extname(fileName);
  if (currentExtension.toLowerCase() === desiredExtension) return fileName;
  return `${basename(fileName, currentExtension)}${desiredExtension}`;
}

function inferEpisodeCount(content) {
  const matches = [...String(content || "").matchAll(/第\s*(\d+)\s*集/g)]
    .map((match) => Number(match[1]))
    .filter((value) => Number.isFinite(value) && value > 0);
  return matches.length ? Math.max(...matches) : 0;
}

function inferTargetTitle(content) {
  const text = String(content || "");
  const explicit = text.match(/(?:定稿剧名|新剧名|推荐剧名|剧名)\s*[：:]\s*《([^》]+)》/);
  if (explicit?.[1]) return explicit[1].trim();
  const fileLike = text.match(/《([^》]+)》\s*\d+\s*集\s*[-－]\s*换皮版/);
  return fileLike?.[1]?.trim() || "";
}

function inferSourceTitle(content, fallback) {
  const text = String(content || "");
  const explicit = text.match(/(?:原剧名|原稿剧名|原作品名|原作剧名)\s*[：:]\s*《([^》]+)》/);
  if (explicit?.[1]) return explicit[1].trim();
  const fileLike = text.match(/《([^》]+)》\s*\d+\s*集\s*[-－]\s*中文口语化规整稿/);
  return fileLike?.[1]?.trim() || fallback;
}

function buildFallbackFiles({ deliveryName, documentTitle, completionContent }) {
  const text = String(completionContent || "").trim();
  if (!text) return [];
  const episodeCount = inferEpisodeCount(text);
  const episodeLabel = episodeCount ? `${episodeCount}集` : "";
  const targetTitle = inferTargetTitle(text);
  const sourceTitle = inferSourceTitle(text, deliveryName || documentTitle || "对标项目");
  const targetName = targetTitle || `${sourceTitle}（换皮版）`;
  const notice = "> 说明：模型未单独生成该文件，本文件由InkScript 墨剧工坊从本轮完整对标结果回填。\n\n";
  return [
    {
      fileName: `《${sourceTitle}》${episodeLabel}-中文口语化规整稿.docx`,
      data: createSimpleDocxBuffer(`${sourceTitle} ${episodeLabel} 中文口语化规整稿`, `${notice}${text}`)
    },
    {
      fileName: `《${sourceTitle}》${episodeLabel}-整理报告.md`,
      data: Buffer.from(`${notice}${text}`, "utf8")
    },
    {
      fileName: `《${targetName}》${episodeLabel}-换皮版.docx`,
      data: createSimpleDocxBuffer(`${targetName} ${episodeLabel} 换皮版`, `${notice}${text}`)
    },
    {
      fileName: `《${targetName}》${episodeLabel}-换皮对照表.md`,
      data: Buffer.from(`${notice}${text}`, "utf8")
    }
  ];
}

export async function createBenchmarkDeliveryPackage({
  outputRoot,
  workspacePath,
  completionContent,
  sourcePath,
  documentTitle,
  startedAt = Date.now()
}) {
  if (!outputRoot) throw new Error("复刻模式没有可用的输出目录");
  const sourceBase = sourcePath
    ? basename(sourcePath, extname(sourcePath))
    : documentTitle;
  const inferredSourceTitle = inferSourceTitle(completionContent, "");
  const deliveryName = safeName(inferredSourceTitle || sourceBase || documentTitle || "对标项目");
  const zipName = `_${deliveryName}.zip`;
  const zipPath = join(outputRoot, zipName);
  const folderName = `_${deliveryName}`;
  await fs.mkdir(outputRoot, { recursive: true });

  const candidateFiles = [];
  const seen = new Set();
  const roots = [
    { path: join(outputRoot, folderName), includeAll: true, maxDepth: 5 },
    { path: workspacePath ? join(workspacePath, ".benchmark-delivery") : "", includeAll: true, maxDepth: 5 },
    { path: workspacePath ? join(workspacePath, "_benchmark-delivery") : "", includeAll: true, maxDepth: 5 },
    { path: workspacePath ? join(workspacePath, "delivery") : "", includeAll: true, maxDepth: 5 },
    { path: outputRoot, includeAll: false, maxDepth: 2 },
    { path: workspacePath, includeAll: false, maxDepth: 4 }
  ];
  for (const root of roots) {
    if (!root.path) continue;
    const files = await collectRecentFiles(root.path, startedAt, root);
    for (const file of files) {
      const key = resolve(file.path).toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      candidateFiles.push(file);
    }
  }

  const selected = selectFormalFiles(candidateFiles);
  const entries = [];
  for (const role of formalRoles) {
    const file = selected.get(role.key);
    if (!file) continue;
    try {
      const raw = await fs.readFile(file.path);
      const targetName = normalizeFormalName(role.key, file.fileName);
      const data = extname(targetName).toLowerCase() === ".docx" && extname(file.fileName).toLowerCase() !== ".docx"
        ? createSimpleDocxBuffer(basename(targetName, ".docx"), raw.toString("utf8"))
        : raw;
      entries.push({
        name: `${folderName}/${targetName}`,
        data
      });
    } catch {
      // Keep building the remaining formal files.
    }
  }

  if (entries.length < formalRoles.length) {
    const existingNames = new Set(entries.map((entry) => basename(entry.name).toLowerCase()));
    for (const fallback of buildFallbackFiles({
      deliveryName,
      documentTitle,
      completionContent
    })) {
      if (existingNames.has(fallback.fileName.toLowerCase())) continue;
      entries.push({
        name: `${folderName}/${fallback.fileName}`,
        data: fallback.data
      });
    }
  }

  if (!entries.length) {
    const emptyText = "本次对标任务没有生成可打包的交付文件。";
    entries.push({
      name: `${folderName}/AI对标完整结果.md`,
      data: Buffer.from(emptyText, "utf8")
    });
  }

  const zipBuffer = createZipArchive(entries);
  await fs.writeFile(zipPath, zipBuffer);
  return {
    title: deliveryName,
    stage: "delivery",
    stageLabel: "复刻交付包",
    kind: "benchmark-delivery",
    fileName: zipName,
    path: zipPath,
    relativePath: relative(outputRoot, zipPath),
    files: entries.map((entry) => entry.name),
    bytes: zipBuffer.length
  };
}
