import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  captureConversation,
  ensureMemoryVault,
  readMemoryBootstrap
} from "./memory-service.mjs";

test("markdown memory bootstrap and capture", () => {
  const workspace = mkdtempSync(join(tmpdir(), "inkScript-memory-"));
  try {
    const vault = ensureMemoryVault(workspace);
    assert.equal(existsSync(join(vault, "00-System", "Boot.md")), true);
    const result = captureConversation(
      workspace,
      { id: "CNV-TEST", title: "测试项目" },
      [
        { role: "user", content: "记录这个剧本项目的结构、规则和下一步。" },
        { role: "assistant", content: "已经形成项目卡，下一步继续完善分集大纲。" }
      ]
    );
    assert.equal(result.saved, true);
    const bootstrap = readMemoryBootstrap(workspace);
    assert.ok(bootstrap.cards >= 1);
    assert.match(readFileSync(join(vault, "00-System", "Memory-Index.md"), "utf8"), /记录这个剧本项目/);
  } finally {
    rmSync(workspace, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
