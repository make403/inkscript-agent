import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import mammoth from "mammoth";
import { moveFilesToRoot, writeOutputFile } from "../electron/output-files.mjs";
import { readDocxDocumentXml } from "../electron/docx-writer.mjs";

test("output file tool creates files without workspace permissions", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-"));
  try {
    const result = await writeOutputFile(root, "剧本/第1集.md", "# 第1集");
    assert.equal(readFileSync(join(root, "剧本", "第1集.md"), "utf8"), "# 第1集");
    assert.equal(result.path, join("剧本", "第1集.md"));
    assert.equal(result.absolutePath, join(root, "剧本", "第1集.md"));
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("output file tool accepts a user-specified absolute path", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-root-"));
  const external = mkdtempSync(join(tmpdir(), "inkScript-output-external-"));
  try {
    const target = join(external, "用户指定", "完整剧本.md");
    const result = await writeOutputFile(root, target, "完整剧本");
    assert.equal(readFileSync(target, "utf8"), "完整剧本");
    assert.equal(result.absolutePath, target);
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
    rmSync(external, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("output file tool creates a valid docx container", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-docx-"));
  try {
    const target = join(root, "完整剧本.docx");
    await writeOutputFile(root, target, "第1集\n\n1-1 日 内 客厅\n人物：张三\n张三：你好。");
    const data = readFileSync(target);
    assert.equal(data.subarray(0, 2).toString("utf8"), "PK");
    assert.ok(data.length > 1000);
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("built-in docx writer highlights costume changes only", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-highlight-"));
  try {
    const target = join(root, "换装高亮.docx");
    await writeOutputFile(
      root,
      target,
      "第1集\n人物：苏晚\n△苏晚换装：白色毛衣，黑色长裤，头发挽起。\n△苏晚推门进入客厅。"
    );
    const xml = readDocxDocumentXml(readFileSync(target));
    const highlighted = [...xml.matchAll(/<w:p>[\s\S]*?<\/w:p>/g)]
      .map((match) => match[0])
      .filter((paragraph) => paragraph.includes("FFFF00"));
    assert.equal(highlighted.length, 1);
    assert.match(highlighted[0], /苏晚换装/);
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("output file tool treats 默认 and directory paths as the requested folder", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-default-"));
  const directory = mkdtempSync(join(tmpdir(), "inkScript-output-directory-"));
  try {
    const defaultResult = await writeOutputFile(root, "默认", "默认路径内容");
    assert.equal(
      readFileSync(join(root, "完整剧本.docx")).subarray(0, 2).toString("utf8"),
      "PK"
    );
    assert.equal(defaultResult.absolutePath, join(root, "完整剧本.docx"));

    const directoryResult = await writeOutputFile(directory, directory, "目录路径内容");
    assert.equal(
      readFileSync(join(directory, "完整剧本.docx")).subarray(0, 2).toString("utf8"),
      "PK"
    );
    assert.equal(directoryResult.absolutePath, join(directory, "完整剧本.docx"));
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
    rmSync(directory, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("output file tool rejects empty content", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-empty-"));
  try {
    await assert.rejects(
      () => writeOutputFile(root, "空文件.docx", "   "),
      /文件内容为空/
    );
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("output file tool appends multiple batches to one docx", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-output-append-"));
  try {
    const target = join(root, "完整剧本.docx");
    await writeOutputFile(root, target, "第1集\n人物：张三\n张三：第一批。");
    await writeOutputFile(root, target, "第2集\n人物：李四\n李四：第二批。", { append: true });
    const text = (await mammoth.extractRawText({ path: target })).value;
    assert.match(text, /第一批/);
    assert.match(text, /第二批/);
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("path confirmation moves the exact generated files to the chosen folder", async () => {
  const sourceRoot = mkdtempSync(join(tmpdir(), "inkScript-move-source-"));
  const targetRoot = mkdtempSync(join(tmpdir(), "inkScript-move-target-"));
  try {
    const generated = join(sourceRoot, "_二婚捡到宝.zip");
    const unrelated = join(sourceRoot, "不要移动.txt");
    writeFileSync(generated, "zip");
    writeFileSync(unrelated, "keep");
    const result = await moveFilesToRoot([generated], targetRoot);
    assert.equal(result.moved.length, 1);
    assert.equal(result.failed.length, 0);
    assert.equal(existsSync(generated), false);
    assert.equal(existsSync(join(targetRoot, "_二婚捡到宝.zip")), true);
    assert.equal(existsSync(unrelated), true);
  } finally {
    rmSync(sourceRoot, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
    rmSync(targetRoot, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
