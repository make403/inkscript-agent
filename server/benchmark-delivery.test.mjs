import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { createBenchmarkDeliveryPackage } from "../electron/benchmark-delivery.mjs";
import { createSimpleDocxBuffer } from "../electron/docx-writer.mjs";

test("benchmark delivery package collects skill artifacts into a zip", async () => {
  const outputRoot = await mkdtemp(join(tmpdir(), "benchmark-delivery-"));
  const workspacePath = await mkdtemp(join(tmpdir(), "benchmark-workspace-"));
  try {
    const sourcePath = join(workspacePath, "二婚捡到宝.txt");
    await writeFile(sourcePath, "原始转写稿", "utf8");
    await writeFile(join(outputRoot, "《测试剧》34集-中文口语化规整稿.txt"), "修复稿", "utf8");
    await writeFile(
      join(outputRoot, "《测试剧》34集-中文口语化规整稿.docx"),
      createSimpleDocxBuffer("测试剧", "修复稿")
    );
    await writeFile(join(outputRoot, "《测试剧》34集-整理报告.md"), "# 整理报告", "utf8");
    await writeFile(join(outputRoot, "《新测试剧》34集-换皮版.txt"), "换皮稿", "utf8");
    await writeFile(
      join(outputRoot, "《新测试剧》34集-换皮版.docx"),
      createSimpleDocxBuffer("新测试剧", "换皮稿")
    );
    await writeFile(join(outputRoot, "《新测试剧》34集-换皮对照表.md"), "# 对照表", "utf8");

    const artifact = await createBenchmarkDeliveryPackage({
      outputRoot,
      workspacePath,
      completionContent: "最终交付清单",
      sourcePath,
      documentTitle: "二婚捡到宝",
      startedAt: Date.now() - 1000
    });

    assert.equal(artifact.fileName, "_二婚捡到宝.zip");
    assert.equal(artifact.files.length, 4);
    assert.ok(artifact.files.some((name) => name.startsWith("_二婚捡到宝/") && name.includes("中文口语化规整稿.docx")));
    assert.ok(artifact.files.some((name) => name.includes("整理报告.md")));
    assert.ok(artifact.files.some((name) => name.includes("换皮版.docx")));
    assert.ok(artifact.files.some((name) => name.includes("换皮对照表.md")));
    assert.ok(!artifact.files.some((name) => name.endsWith(".txt")));
    const zip = await readFile(artifact.path);
    assert.equal(zip.readUInt32LE(0), 0x04034b50);
    assert.equal(zip.readUInt32LE(zip.length - 22), 0x06054b50);
  } finally {
    await rm(outputRoot, { recursive: true, force: true });
    await rm(workspacePath, { recursive: true, force: true });
  }
});

test("benchmark delivery package falls back to full result files", async () => {
  const outputRoot = await mkdtemp(join(tmpdir(), "benchmark-fallback-"));
  const workspacePath = await mkdtemp(join(tmpdir(), "benchmark-fallback-workspace-"));
  try {
    const artifact = await createBenchmarkDeliveryPackage({
      outputRoot,
      workspacePath,
      completionContent: "完整的对标结果",
      sourcePath: join(workspacePath, "示例.txt"),
      documentTitle: "示例",
      startedAt: Date.now() - 1000
    });
    assert.equal(artifact.fileName, "_示例.zip");
    assert.equal(artifact.files.length, 4);
    assert.ok(artifact.files.some((name) => name.includes("中文口语化规整稿.docx")));
    assert.ok(artifact.files.some((name) => name.includes("整理报告.md")));
    assert.ok(artifact.files.some((name) => name.includes("换皮版.docx")));
    assert.ok(artifact.files.some((name) => name.includes("换皮对照表.md")));
  } finally {
    await rm(outputRoot, { recursive: true, force: true });
    await rm(workspacePath, { recursive: true, force: true });
  }
});

test("benchmark delivery package normalizes txt-only results to the four formal files", async () => {
  const outputRoot = await mkdtemp(join(tmpdir(), "benchmark-normalize-"));
  const workspacePath = await mkdtemp(join(tmpdir(), "benchmark-normalize-workspace-"));
  try {
    const sourcePath = join(workspacePath, "灵矩.txt");
    await writeFile(sourcePath, "第1集", "utf8");
    await writeFile(join(outputRoot, "《测试剧》34集-中文口语化规整稿.txt"), "修复稿", "utf8");
    await writeFile(join(outputRoot, "《测试剧》34集-整理报告.txt"), "整理报告", "utf8");
    await writeFile(join(outputRoot, "《新测试剧》34集-换皮版.txt"), "换皮稿", "utf8");
    await writeFile(join(outputRoot, "《新测试剧》34集-换皮对照表.txt"), "对照表", "utf8");

    const artifact = await createBenchmarkDeliveryPackage({
      outputRoot,
      workspacePath,
      completionContent: "原剧名：《二婚捡到宝》\n定稿剧名：《捡了个收破烂的，他偏要娶我》\n第34集",
      sourcePath,
      documentTitle: "灵矩",
      startedAt: Date.now() - 1000
    });

    assert.equal(artifact.fileName, "_二婚捡到宝.zip");
    assert.equal(artifact.files.length, 4);
    assert.ok(artifact.files.some((name) => name.endsWith("中文口语化规整稿.docx")));
    assert.ok(artifact.files.some((name) => name.endsWith("整理报告.md")));
    assert.ok(artifact.files.some((name) => name.endsWith("换皮版.docx")));
    assert.ok(artifact.files.some((name) => name.endsWith("换皮对照表.md")));
  } finally {
    await rm(outputRoot, { recursive: true, force: true });
    await rm(workspacePath, { recursive: true, force: true });
  }
});
