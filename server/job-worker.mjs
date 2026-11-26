import { randomUUID } from "node:crypto";
import { logAudit } from "./database.mjs";

const workflowSteps = [
  ["需求访谈", "锁定平台、受众、结局和趣味参数", 10],
  ["市场选型", "生成 EF/NM/CR/题材/ST/END 组合", 24],
  ["防雷同检查", "与 corpus 对比并生成差异锚点", 38],
  ["设定卡", "生成人物、冲突、B线、场景和爆点", 52],
  ["分集大纲", "生成前 3 集大纲和集间交接", 66],
  ["单集戏剧任务", "只写 EP002 的必需状态变化", 76],
  ["续写 EP002", "生成完整单集剧本", 86],
  ["审核 EP002", "硬红线、结构、台词和连续性审核", 94],
  ["评分与状态更新", "计算分数并更新人物和伏笔状态", 100]
];

export function enqueueProjectJob(db, projectId, type = "next_episode") {
  const jobId = `JOB-${randomUUID().slice(0, 8).toUpperCase()}`;
  const timestamp = new Date().toISOString();

  const create = db.transaction(() => {
    db.prepare(`
      INSERT INTO jobs (id, project_id, type, status, progress, current_step, created_at)
      VALUES (?, ?, ?, 'queued', 0, ?, ?)
    `).run(jobId, projectId, type, workflowSteps[0][0], timestamp);

    const insertStep = db.prepare(`
      INSERT INTO job_steps (id, job_id, step_index, name, status, detail)
      VALUES (?, ?, ?, ?, 'pending', ?)
    `);
    workflowSteps.forEach(([name, detail], index) => {
      insertStep.run(`${jobId}-${String(index + 1).padStart(2, "0")}`, jobId, index, name, detail);
    });
    logAudit(db, "编剧组长", "job.enqueued", "job", jobId, { projectId, type });
  });

  create();
  queueMicrotask(() => runJob(db, jobId).catch((error) => failJob(db, jobId, error)));
  return jobId;
}

async function runJob(db, jobId) {
  const job = db.prepare("SELECT * FROM jobs WHERE id = ?").get(jobId);
  if (!job || job.status !== "queued") return;

  db.prepare("UPDATE jobs SET status = 'running', started_at = ? WHERE id = ?").run(new Date().toISOString(), jobId);
  logAudit(db, "编剧组长", "job.started", "job", jobId);

  for (let index = 0; index < workflowSteps.length; index += 1) {
    const [name, detail, progress] = workflowSteps[index];
    const stepId = `${jobId}-${String(index + 1).padStart(2, "0")}`;
    const stepStart = new Date().toISOString();

    db.prepare("UPDATE job_steps SET status = 'running', started_at = ? WHERE id = ?").run(stepStart, stepId);
    db.prepare("UPDATE jobs SET current_step = ?, progress = ? WHERE id = ?").run(name, Math.max(0, progress - 8), jobId);
    await delay(420);
    db.prepare("UPDATE job_steps SET status = 'done', finished_at = ? WHERE id = ?").run(new Date().toISOString(), stepId);
    db.prepare("UPDATE jobs SET current_step = ?, progress = ? WHERE id = ?").run(name, progress, jobId);
  }

  db.prepare("UPDATE jobs SET status = 'completed', finished_at = ? WHERE id = ?").run(new Date().toISOString(), jobId);
  logAudit(db, "编剧组长", "job.completed", "job", jobId);
}

function failJob(db, jobId, error) {
  db.prepare("UPDATE jobs SET status = 'failed', error = ?, finished_at = ? WHERE id = ?").run(
    error instanceof Error ? error.message : String(error),
    new Date().toISOString(),
    jobId
  );
  logAudit(db, "系统", "job.failed", "job", jobId, { message: String(error) });
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

