import { existsSync, readFileSync, statSync } from "node:fs";
import { basename, extname } from "node:path";

const MAX_FILE_BYTES = 25 * 1024 * 1024;
const MAX_TOTAL_BYTES = 50 * 1024 * 1024;

export function inlineKnowledgeFiles(paths) {
  const files = [];
  let totalBytes = 0;
  for (const filePath of (Array.isArray(paths) ? paths : []).slice(0, 50)) {
    const name = basename(String(filePath || ""));
    const extension = extname(String(filePath || "")).toLowerCase();
    try {
      if (!existsSync(filePath) || !statSync(filePath).isFile()) {
        files.push({ name, extension, error: "FILE_NOT_FOUND_ON_CLIENT" });
        continue;
      }
      const size = statSync(filePath).size;
      if (size > MAX_FILE_BYTES || totalBytes + size > MAX_TOTAL_BYTES) {
        files.push({
          name,
          extension,
          error: size > MAX_FILE_BYTES ? "FILE_TOO_LARGE" : "TOTAL_UPLOAD_TOO_LARGE"
        });
        continue;
      }
      totalBytes += size;
      files.push({
        name,
        extension,
        dataBase64: readFileSync(filePath).toString("base64")
      });
    } catch (error) {
      files.push({
        name,
        extension,
        error: `FILE_READ_FAILED:${String(error?.message || error).slice(0, 120)}`
      });
    }
  }
  return files;
}
