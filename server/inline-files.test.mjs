import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { inlineKnowledgeFiles } from "../electron/inline-files.mjs";

test("inline attachment payload reads existing files without aborting the whole batch", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-inline-"));
  try {
    const source = join(root, "剧本.txt");
    writeFileSync(source, "第一集", "utf8");
    const result = inlineKnowledgeFiles([source, join(root, "不存在.docx")]);
    assert.equal(Buffer.from(result[0].dataBase64, "base64").toString("utf8"), "第一集");
    assert.equal(result[1].error, "FILE_NOT_FOUND_ON_CLIENT");
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
