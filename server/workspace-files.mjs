import { existsSync, readdirSync, statSync } from "node:fs";
import { extname, join, relative, sep } from "node:path";

const supported = new Set([".md", ".markdown", ".txt", ".doc", ".docx", ".pdf", ".xls", ".xlsx", ".csv", ".json", ".jsonl"]);
const ignoredDirectories = new Set([".git", "node_modules", "dist", "build", "release"]);

export function listWorkspaceFiles(workspacePath, query = "", limit = 300) {
  const results = [];
  const normalizedQuery = String(query || "").toLowerCase();

  function walk(directory, depth) {
    if (results.length >= limit || depth > 8) return;
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      if (results.length >= limit) return;
      if (entry.name.startsWith(".") && entry.name !== ".inkScript") continue;
      if (entry.isDirectory() && ignoredDirectories.has(entry.name)) continue;
      const full = join(directory, entry.name);
      if (entry.isDirectory()) {
        walk(full, depth + 1);
        continue;
      }
      const extension = extname(entry.name).toLowerCase();
      if (!supported.has(extension)) continue;
      const relativePath = relative(workspacePath, full).split(sep).join("/");
      if (normalizedQuery && !relativePath.toLowerCase().includes(normalizedQuery)) continue;
      results.push({
        name: entry.name,
        path: full,
        relativePath,
        extension,
        size: statSync(full).size,
        source: relativePath.startsWith(".inkScript/knowledge/") ? "knowledge" : "workspace"
      });
    }
  }

  if (existsSync(workspacePath)) walk(workspacePath, 0);
  return results;
}

