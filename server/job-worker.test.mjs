import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import { enqueueProjectJob } from "./job-worker.mjs";

test("project job reaches completed state", async () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-job-"));
  const db = createDatabase(dir);
  try {
    const jobId = enqueueProjectJob(db, "PRJ-000001");
    const deadline = Date.now() + 15000;
    let job;
    do {
      await new Promise((resolve) => setTimeout(resolve, 120));
      job = db.prepare("SELECT * FROM jobs WHERE id = ?").get(jobId);
    } while (job && job.status !== "completed" && Date.now() < deadline);

    assert.equal(job.status, "completed");
    assert.equal(job.progress, 100);
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM job_steps WHERE job_id = ?").get(jobId).count, 9);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
