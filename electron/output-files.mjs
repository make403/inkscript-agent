import { promises as fs } from "node:fs";
import { existsSync, statSync } from "node:fs";
import { basename, dirname, extname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { appendSimpleDocxBuffer, createSimpleDocxBuffer } from "./docx-writer.mjs";

/*
 * 文件输出同时服务阶段文档、最终文档和用户显式指定的绝对路径。
 * 相对路径必须在 outputRoot 内；绝对路径只在用户明确选择时才放行。
 */
export function ensureOutputPath(outputRoot, value = ".") {
  if (!outputRoot) throw new Error("当前环境没有可用输出目录");
  const root = resolve(outputRoot);
  const target = resolve(root, String(value || "."));
  if (target !== root && !target.startsWith(`${root}${sep}`)) {
    throw new Error("输出路径超出InkScript 墨剧工坊输出目录");
  }
  return target;
}

export async function writeOutputFile(outputRoot, filePath, content, options = {}) {
  if (!String(content || "").trim()) throw new Error("文件内容为空，已取消保存");
  let requested = String(filePath || "").trim();
  if (!requested || /^(默认|default|\.|\/|\\)$/i.test(requested)) {
    requested = "完整剧本.docx";
  }
  let target = isAbsolute(requested)
    ? resolve(requested)
    : ensureOutputPath(outputRoot, requested);
  if (
    /[\\/]$/.test(requested)
    || (existsSync(target) && statSync(target).isDirectory())
  ) {
    target = join(target, "完整剧本.docx");
  } else if (isAbsolute(requested) && !extname(target)) {
    target = `${target}.docx`;
  }
  await fs.mkdir(dirname(target), { recursive: true });
  if (target.toLowerCase().endsWith(".docx")) {
    if (options.append && existsSync(target)) {
      const existing = await fs.readFile(target);
      await fs.writeFile(target, appendSimpleDocxBuffer(existing, content));
    } else {
      await fs.writeFile(target, createSimpleDocxBuffer("完整剧本", content));
    }
  } else if (options.append && existsSync(target)) {
    await fs.appendFile(target, `${String(content || "").trimEnd()}\n`, "utf8");
  } else {
    await fs.writeFile(target, String(content || ""), "utf8");
  }
  return {
    path: isAbsolute(requested) ? target : relative(outputRoot, target),
    absolutePath: target,
    append: Boolean(options.append)
  };
}

export async function moveFilesToRoot(filePaths, targetRoot) {
  if (!targetRoot) throw new Error("目标文件夹为空");
  const destinationRoot = resolve(targetRoot);
  const result = { moved: [], failed: [] };
  await fs.mkdir(destinationRoot, { recursive: true });
  const seen = new Set();
  for (const value of Array.isArray(filePaths) ? filePaths : []) {
    const raw = String(value || "").trim();
    if (!raw) continue;
    const source = resolve(raw);
    if (seen.has(source.toLowerCase())) continue;
    seen.add(source.toLowerCase());
    let stat;
    try {
      stat = await fs.stat(source);
    } catch {
      result.failed.push({ path: source, message: "文件不存在" });
      continue;
    }
    if (!stat.isFile()) continue;
    const target = join(destinationRoot, basename(source));
    const sameTarget = process.platform === "win32"
      ? source.toLowerCase() === target.toLowerCase()
      : source === target;
    if (sameTarget) continue;
    try {
      try {
        await fs.rename(source, target);
      } catch {
        await fs.copyFile(source, target);
        await fs.unlink(source);
      }
      result.moved.push({ sourcePath: source, targetPath: target, fileName: basename(source) });
    } catch (error) {
      result.failed.push({
        path: source,
        message: error instanceof Error ? error.message : String(error)
      });
    }
  }
  return result;
}
