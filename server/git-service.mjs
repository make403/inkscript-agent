import { spawn } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

function runGit(cwd, args) {
  return new Promise((resolve, reject) => {
    const child = spawn("git", args, { cwd, windowsHide: true });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk.toString("utf8"); });
    child.stderr.on("data", (chunk) => { stderr += chunk.toString("utf8"); });
    child.once("error", reject);
    child.once("exit", (code) => {
      if (code === 0) resolve(stdout.trim());
      else reject(new Error(stderr.trim() || stdout.trim() || `git exited with ${code}`));
    });
  });
}

export async function ensureRepository(workspacePath) {
  if (!existsSync(workspacePath)) throw new Error("Workspace folder does not exist");
  const gitDir = join(workspacePath, ".git");
  if (!existsSync(gitDir)) {
    await runGit(workspacePath, ["init"]);
    await runGit(workspacePath, ["config", "user.name", "InkScript 墨剧工坊"]);
    await runGit(workspacePath, ["config", "user.email", "inkScript@local"]);
  }

  const excludePath = join(gitDir, "info", "exclude");
  const current = existsSync(excludePath) ? readFileSync(excludePath, "utf8") : "";
  if (!current.split(/\r?\n/).includes(".inkScript/")) {
    writeFileSync(excludePath, `${current.trimEnd()}\n.inkScript/\n`, "utf8");
  }
  return workspacePath;
}

export async function getGitStatus(workspacePath) {
  await ensureRepository(workspacePath);
  const porcelain = await runGit(workspacePath, ["status", "--porcelain"]);
  const branch = await runGit(workspacePath, ["branch", "--show-current"]);
  let head = null;
  try {
    head = await runGit(workspacePath, ["rev-parse", "--short", "HEAD"]);
  } catch {
    head = null;
  }
  const entries = porcelain
    ? porcelain.split(/\r?\n/).map((line) => ({
        status: line.slice(0, 2).trim(),
        path: line.slice(3)
      }))
    : [];
  return {
    repoReady: true,
    branch: branch || "(detached)",
    head,
    changedFiles: entries,
    dirty: entries.length > 0
  };
}

export async function createCheckpoint(workspacePath, message) {
  await ensureRepository(workspacePath);
  await runGit(workspacePath, ["add", "-A"]);
  let hasChanges = true;
  try {
    await runGit(workspacePath, ["diff", "--cached", "--quiet"]);
    hasChanges = false;
  } catch {
    hasChanges = true;
  }

  let commit;
  if (hasChanges) {
    commit = await runGit(workspacePath, [
      "commit",
      "-m",
      message?.trim() || `InkScript 墨剧工坊检查点 ${new Date().toLocaleString()}`
    ]);
    commit = await runGit(workspacePath, ["rev-parse", "HEAD"]);
  } else {
    commit = await runGit(workspacePath, ["rev-parse", "HEAD"]);
  }
  return {
    commit,
    shortCommit: commit.slice(0, 8),
    message: message?.trim() || "InkScript 墨剧工坊检查点"
  };
}

export async function getCheckpointDiff(workspacePath, commit) {
  await ensureRepository(workspacePath);
  const nameStatus = await runGit(workspacePath, ["diff", "--name-status", commit, "--", "."]);
  const stat = await runGit(workspacePath, ["diff", "--stat", commit, "--", "."]);
  const files = nameStatus
    ? nameStatus.split(/\r?\n/).map((line) => {
        const [status, ...parts] = line.split(/\t/);
        return { status, path: parts.join("\t") };
      })
    : [];
  return { stat, files };
}

export async function rollbackToCheckpoint(workspacePath, commit) {
  await ensureRepository(workspacePath);
  await runGit(workspacePath, ["reset", "--hard", commit]);
  await runGit(workspacePath, ["clean", "-fd", "-e", ".inkScript"]);
  return getGitStatus(workspacePath);
}

