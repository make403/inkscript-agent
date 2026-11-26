import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  createCheckpoint,
  ensureRepository,
  getGitStatus,
  rollbackToCheckpoint
} from "./git-service.mjs";

test("conversation checkpoint and rollback", async () => {
  const workspace = mkdtempSync(join(tmpdir(), "inkScript-git-"));
  try {
    await ensureRepository(workspace);
    const file = join(workspace, "script.md");
    writeFileSync(file, "version 1", "utf8");
    const checkpoint = await createCheckpoint(workspace, "baseline");

    writeFileSync(file, "version 2", "utf8");
    writeFileSync(join(workspace, "new-file.md"), "temporary", "utf8");
    const dirty = await getGitStatus(workspace);
    assert.equal(dirty.dirty, true);

    await rollbackToCheckpoint(workspace, checkpoint.commit);
    assert.equal(readFileSync(file, "utf8"), "version 1");
    assert.equal(existsSync(join(workspace, "new-file.md")), false);
  } finally {
    rmSync(workspace, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

