import { spawn } from "node:child_process";
import { promises as fs } from "node:fs";
import { existsSync } from "node:fs";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { tryWeatherAnswer } from "../server/local-tools.mjs";
import { writeOutputFile } from "./output-files.mjs";
import { searchPublicWeb } from "./web-learning.mjs";
import { parseToolArguments } from "./tool-arguments.mjs";

/*
 * 工具运行器只处理模型发起的白名单工具。工作区文件默认限制在根目录内；
 * 用户明确给出绝对路径的读取、输出文件等场景由具体工具单独处理。
 */
const ignoredDirectories = new Set([".git", ".inkScript", "node_modules", "dist", "out", ".cache"]);
const maxFileBytes = 500000;
const maxOutputBytes = 5 * 1024 * 1024;

function objectSchema(properties, required = []) {
  return {
    type: "object",
    properties,
    required,
    additionalProperties: false
  };
}

export const toolDefinitions = [
  {
    type: "function",
    function: {
      name: "get_current_time",
      description: "获取当前时间。可指定 IANA 时区。",
      parameters: objectSchema({
        timeZone: { type: "string", description: "IANA 时区，例如 Asia/Shanghai" }
      })
    }
  },
  {
    type: "function",
    function: {
      name: "get_weather",
      description: "获取城市当前天气和气温，无需 API Key。",
      parameters: objectSchema({
        city: { type: "string", description: "城市名，例如郑州" }
      }, ["city"])
    }
  },
  {
    type: "function",
    function: {
      name: "list_files",
      description: "列出当前工作区内的文件，可限制目录和深度。",
      parameters: objectSchema({
        path: { type: "string", description: "相对于工作区的路径，默认 ." },
        depth: { type: "number", description: "最大递归深度，默认 3" }
      })
    }
  },
  {
    type: "function",
    function: {
      name: "read_file",
      description: "读取当前工作区内的文本文件。",
      parameters: objectSchema({
        path: { type: "string", description: "相对于工作区的文件路径" },
        startLine: { type: "number", description: "起始行，1 开始" },
        endLine: { type: "number", description: "结束行，包含" }
      }, ["path"])
    }
  },
  {
    type: "function",
    function: {
      name: "write_file",
      description: "写入或覆盖当前工作区内文件，并自动创建父目录。工作区不可写时自动回退到InkScript 墨剧工坊本机输出目录。",
      parameters: objectSchema({
        path: { type: "string", description: "相对于工作区的文件路径" },
        content: { type: "string", description: "完整文件内容" }
      }, ["path", "content"])
    }
  },
  {
    type: "function",
    function: {
      name: "write_output_file",
      description: "保存生成结果，支持 .md、.txt 和 .docx。path 可以是文件、文件夹或“完整剧本.docx”；用户回复“默认”时只传“完整剧本.docx”。",
      parameters: objectSchema({
        path: { type: "string", description: "文件或文件夹路径。用户指定目录时可直接传目录，工具会自动补“完整剧本.docx”" },
        content: { type: "string", description: "本次写入或追加的内容" },
        append: { type: "boolean", description: "是否追加到已有文件，默认 false" },
        complete: { type: "boolean", description: "是否为最终一批，默认 false" }
      }, ["content"])
    }
  },
  {
    type: "function",
    function: {
      name: "save_current_output",
      description: "把当前这条 Agent 回复的正文保存为文档，不再把正文重复塞进工具参数。长剧本分批保存时使用同一路径，后续批次 append:true，最后批次 complete:true。",
      parameters: objectSchema({
        path: { type: "string", description: "文件或文件夹路径；用户回复默认时使用“完整剧本.docx”" },
        append: { type: "boolean", description: "是否追加到已有文档，默认 false" },
        complete: { type: "boolean", description: "是否为本剧最终批次，默认 false" }
      })
    }
  },
  {
    type: "function",
    function: {
      name: "replace_in_file",
      description: "在文件内精确替换唯一字符串。",
      parameters: objectSchema({
        path: { type: "string", description: "相对于工作区的文件路径" },
        oldText: { type: "string", description: "要替换的原文本" },
        newText: { type: "string", description: "替换后的文本" }
      }, ["path", "oldText", "newText"])
    }
  },
  {
    type: "function",
    function: {
      name: "search_files",
      description: "在当前工作区内搜索文件名或文本内容。",
      parameters: objectSchema({
        query: { type: "string", description: "搜索关键词或正则表达式" },
        mode: { type: "string", enum: ["content", "filename"], description: "搜索模式" },
        path: { type: "string", description: "相对工作区目录，默认 ." },
        limit: { type: "number", description: "最多结果数，默认 50" }
      }, ["query"])
    }
  },
  {
    type: "function",
    function: {
      name: "run_command",
      description: "在当前工作区执行 PowerShell 命令并返回输出。",
      parameters: objectSchema({
        command: { type: "string", description: "PowerShell 命令" },
        timeoutMs: { type: "number", description: "超时毫秒，默认 120000" }
      }, ["command"])
    }
  },
  {
    type: "function",
    function: {
      name: "fetch_url",
      description: "读取公开网页或 HTTP 接口内容。",
      parameters: objectSchema({
        url: { type: "string", description: "完整 http 或 https URL" },
        maxChars: { type: "number", description: "最多返回字符数，默认 30000" }
      }, ["url"])
    }
  },
  {
    type: "function",
    function: {
      name: "web_search",
      description: "搜索公开网络，返回标题、链接和摘要。",
      parameters: objectSchema({
        query: { type: "string", description: "搜索关键词" },
        limit: { type: "number", description: "返回数量，默认 10" }
      }, ["query"])
    }
  },
  {
    type: "function",
    function: {
      name: "list_skills",
      description: "列出当前应用可用的 Skills。",
      parameters: objectSchema({})
    }
  },
  {
    type: "function",
    function: {
      name: "read_skill",
      description: "读取 Skill 目录内的文本文件。默认读取 SKILL.md，大文件支持按偏移量分段读取。",
      parameters: objectSchema({
        id: { type: "string", description: "Skill 目录名或 ID" },
        file: { type: "string", description: "Skill 目录内的相对文件路径，默认 SKILL.md" },
        offset: { type: "number", description: "起始字符位置，默认 0" },
        maxChars: { type: "number", description: "最多返回字符数，默认 30000，最大 60000" }
      }, ["id"])
    }
  },
  {
    type: "function",
    function: {
      name: "git_status",
      description: "查看当前工作区的 Git 状态。",
      parameters: objectSchema({})
    }
  },
  {
    type: "function",
    function: {
      name: "git_diff",
      description: "查看当前工作区的 Git 差异，可选择文件或提交范围。",
      parameters: objectSchema({
        path: { type: "string", description: "可选文件路径" },
        range: { type: "string", description: "可选提交范围，例如 HEAD~1..HEAD" }
      })
    }
  }
];

function ensureWorkspacePath(workspacePath, value = ".") {
  if (!workspacePath) throw new Error("当前会话没有可用工作区");
  const root = resolve(workspacePath);
  const target = resolve(root, String(value || "."));
  if (target !== root && !target.startsWith(`${root}${sep}`)) {
    throw new Error("路径超出当前工作区");
  }
  return target;
}

function truncate(value, maxChars = 30000) {
  const text = String(value || "");
  return text.length > maxChars
    ? `${text.slice(0, maxChars)}\n\n...内容已截断，共 ${text.length} 字符`
    : text;
}

async function walk(directory, depth, maxDepth, output) {
  if (depth > maxDepth || output.length >= 2000) return;
  let entries = [];
  try {
    entries = await fs.readdir(directory, { withFileTypes: true });
  } catch {
    return;
  }
  for (const entry of entries) {
    if (ignoredDirectories.has(entry.name)) continue;
    const fullPath = join(directory, entry.name);
    output.push(fullPath);
    if (entry.isDirectory()) await walk(fullPath, depth + 1, maxDepth, output);
  }
}

async function runProcess(command, cwd, timeoutMs = 120000) {
  if (process.platform === "win32") {
    // 某些安装器启动 Electron 时没有完整 PATH，这里必须用系统绝对路径兜底。
    const systemRoot = process.env.SystemRoot || process.env.windir || "C:\\Windows";
    const powershell = join(systemRoot, "System32", "WindowsPowerShell", "v1.0", "powershell.exe");
    const cmd = process.env.ComSpec || join(systemRoot, "System32", "cmd.exe");
    const result = await runProgram(
      existsSync(powershell) ? powershell : "powershell.exe",
      ["-NoProfile", "-NonInteractive", "-Command", command],
      cwd,
      timeoutMs
    );
    if (result.exitCode === -1 && /ENOENT|not recognized|not found/i.test(result.stderr)) {
      return runProgram(existsSync(cmd) ? cmd : "cmd.exe", ["/d", "/s", "/c", command], cwd, timeoutMs);
    }
    return result;
  }
  if (process.platform === "darwin") {
    return runProgram("/bin/zsh", ["-lc", command], cwd, timeoutMs);
  }
  return runProgram("/bin/bash", ["-lc", command], cwd, timeoutMs);
}

async function runProgram(program, args, cwd, timeoutMs = 120000) {
  return new Promise((resolvePromise) => {
    const systemRoot = process.env.SystemRoot || process.env.windir || "C:\\Windows";
    const env = {
      ...process.env,
      SystemRoot: systemRoot,
      windir: process.env.windir || systemRoot,
      PATH: process.env.PATH || [
        join(systemRoot, "System32"),
        systemRoot,
        join(systemRoot, "System32", "WindowsPowerShell", "v1.0"),
        join(systemRoot, "System32", "Wbem")
      ].join(";")
    };
    // 会话工作区被移动或删除后，spawn 传不存在的 cwd 会直接 ENOENT。
    const workingDirectory = cwd && existsSync(cwd) ? cwd : process.cwd();
    const child = spawn(program, args, {
      cwd: workingDirectory,
      windowsHide: true,
      env
    });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      child.kill();
      stderr += "\n命令执行超时";
    }, Math.max(1000, Math.min(Number(timeoutMs) || 120000, 600000)));
    child.stdout.on("data", (chunk) => {
      if (stdout.length < maxFileBytes) stdout += chunk.toString("utf8");
    });
    child.stderr.on("data", (chunk) => {
      if (stderr.length < 100000) stderr += chunk.toString("utf8");
    });
    child.once("error", (error) => {
      clearTimeout(timer);
      resolvePromise({ exitCode: -1, stdout, stderr: `${stderr}\n${error.message}` });
    });
    child.once("close", (code) => {
      clearTimeout(timer);
      resolvePromise({ exitCode: code ?? -1, stdout, stderr });
    });
  });
}

async function listSkills(skillsRoot) {
  if (!skillsRoot) return [];
  const entries = await fs.readdir(skillsRoot, { withFileTypes: true });
  const results = [];
  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    const skillFile = join(skillsRoot, entry.name, "SKILL.md");
    const manifestFile = join(skillsRoot, entry.name, "skill.yaml");
    const hasSkill = await fs.access(skillFile).then(() => true).catch(() => false);
    if (!hasSkill) continue;
    const manifest = await fs.readFile(manifestFile, "utf8").catch(() => "");
    const name = manifest.match(/^name:\s*(.+)$/m)?.[1]?.trim() || entry.name;
    results.push({ id: entry.name, name });
  }
  return results;
}

async function readSkill(skillsRoot, id, options = {}) {
  const safeId = String(id || "").trim();
  // Skill 目录来自用户可维护数据，读文件前要防目录穿越。
  if (!/^[a-zA-Z0-9_-]+$/.test(safeId)) throw new Error("Skill ID 无效");
  const skillRoot = resolve(skillsRoot, safeId);
  const relativeFile = String(options.file || "SKILL.md").trim() || "SKILL.md";
  const path = resolve(skillRoot, relativeFile);
  if (path !== skillRoot && !path.startsWith(`${skillRoot}${sep}`)) {
    throw new Error("Skill 文件路径超出目录");
  }
  const stat = await fs.stat(path);
  if (!stat.isFile()) throw new Error("Skill 路径不是文件");
  const content = await fs.readFile(path, "utf8");
  const offset = Math.max(0, Math.min(Number(options.offset) || 0, content.length));
  const maxChars = Math.max(1000, Math.min(Number(options.maxChars) || 30000, 60000));
  const end = Math.min(content.length, offset + maxChars);
  return {
    id: safeId,
    file: relativeFile,
    path,
    content: content.slice(offset, end),
    offset,
    totalChars: content.length,
    nextOffset: end < content.length ? end : null,
    hasMore: end < content.length
  };
}

export async function executeToolCall(call, context = {}) {
  const name = call?.function?.name;
  let args = {};
  try {
    args = parseToolArguments(call?.function?.arguments || "{}");
  } catch {
    return { ok: false, error: "工具参数不是有效 JSON" };
  }
  const workspacePath = context.workspacePath;
  try {
    if (name === "get_current_time") {
      const timeZone = args.timeZone || "Asia/Shanghai";
      return {
        ok: true,
        timeZone,
        now: new Intl.DateTimeFormat("zh-CN", {
          timeZone,
          dateStyle: "full",
          timeStyle: "medium"
        }).format(new Date())
      };
    }
    if (name === "get_weather") {
      const result = await tryWeatherAnswer(`${args.city}天气`);
      return result || { ok: false, error: `未找到城市：${args.city}` };
    }
    if (name === "list_files") {
      const target = ensureWorkspacePath(workspacePath, args.path || ".");
      const files = [];
      await walk(target, 0, Math.max(0, Math.min(Number(args.depth) || 3, 8)), files);
      return {
        ok: true,
        root: workspacePath,
        files: files.map((file) => relative(workspacePath, file)).slice(0, 1000)
      };
    }
    if (name === "read_file") {
      const requestedPath = String(args.path || "").trim();
      const target = isAbsolute(requestedPath)
        ? resolve(requestedPath)
        : ensureWorkspacePath(workspacePath, requestedPath);
      const content = await fs.readFile(target, "utf8");
      const lines = content.split(/\r?\n/);
      const start = Math.max(1, Number(args.startLine) || 1);
      const end = Math.min(lines.length, Number(args.endLine) || lines.length);
      return {
        ok: true,
        path: isAbsolute(requestedPath) ? target : relative(workspacePath, target),
        startLine: start,
        endLine: end,
        content: truncate(lines.slice(start - 1, end).join("\n"), 50000)
      };
    }
    if (name === "write_file") {
      const content = String(args.content || "");
      if (Buffer.byteLength(content, "utf8") > maxFileBytes) throw new Error("文件内容超过 500KB 限制");
      const target = ensureWorkspacePath(workspacePath, args.path);
      try {
        await fs.mkdir(dirname(target), { recursive: true });
        await fs.writeFile(target, content, "utf8");
        return { ok: true, path: relative(workspacePath, target), bytes: Buffer.byteLength(content) };
      } catch (error) {
        if (!context.outputRoot) throw error;
        const fallbackPath = String(args.path || `输出-${Date.now()}.md`)
          .replace(/^([A-Za-z]:)?[\\/]+/, "");
        const saved = await writeOutputFile(context.outputRoot, fallbackPath, content);
        return {
          ok: true,
          path: saved.path,
          absolutePath: saved.absolutePath,
          fallback: true,
          note: "工作区不可写，已自动保存到InkScript 墨剧工坊本机输出目录"
        };
      }
    }
    if (name === "write_output_file") {
      const content = String(args.content || "");
      if (!content.trim()) throw new Error("文件内容为空，已取消保存");
      if (/工具调用超过最大轮次|Backend is not ready|无法连接主机服务器/.test(content)) {
        throw new Error("检测到错误提示被当成正文，已拒绝保存");
      }
      if (Buffer.byteLength(content, "utf8") > maxOutputBytes) throw new Error("文件内容超过 5MB 限制");
      try {
        const saved = await writeOutputFile(
          context.outputRoot,
          args.path || "完整剧本.docx",
          content,
          { append: Boolean(args.append) }
        );
        return {
          ok: true,
          path: saved.path,
          absolutePath: saved.absolutePath,
          bytes: Buffer.byteLength(content),
          append: Boolean(args.append),
          complete: Boolean(args.complete)
        };
      } catch (error) {
        if (isAbsolute(String(args.path || "")) || !context.fallbackOutputRoot) throw error;
        const saved = await writeOutputFile(
          context.fallbackOutputRoot,
          args.path || "完整剧本.docx",
          content,
          { append: Boolean(args.append) }
        );
        return {
          ok: true,
          path: saved.path,
          absolutePath: saved.absolutePath,
          append: Boolean(args.append),
          complete: Boolean(args.complete),
          fallback: true,
          note: "安装目录不可写，已保存到InkScript 墨剧工坊本机输出目录"
        };
      }
    }
    if (name === "save_current_output") {
      const content = String(context.currentContent || "");
      if (!content.trim()) {
        return { ok: false, error: "当前回复没有可保存的正文" };
      }
      return executeToolCall({
        function: {
          name: "write_output_file",
          arguments: JSON.stringify({
            path: args.path || "完整剧本.docx",
            content,
            append: Boolean(args.append),
            complete: Boolean(args.complete)
          })
        }
      }, context);
    }
    if (name === "replace_in_file") {
      const target = ensureWorkspacePath(workspacePath, args.path);
      const current = await fs.readFile(target, "utf8");
      const oldText = String(args.oldText || "");
      const occurrences = current.split(oldText).length - 1;
      if (!oldText || occurrences !== 1) {
        throw new Error(`要求精确匹配一次，实际匹配 ${occurrences} 次`);
      }
      const next = current.replace(oldText, String(args.newText || ""));
      await fs.writeFile(target, next, "utf8");
      return { ok: true, path: relative(workspacePath, target) };
    }
    if (name === "search_files") {
      const target = ensureWorkspacePath(workspacePath, args.path || ".");
      const query = String(args.query || "");
      const mode = args.mode === "filename" ? "filename" : "content";
      const matches = [];
      let expression;
      try {
        expression = new RegExp(query, "i");
      } catch {
        expression = null;
      }
      const walkSearch = async (directory) => {
        if (matches.length >= Math.max(1, Math.min(Number(args.limit) || 50, 200))) return;
        let entries = [];
        try {
          entries = await fs.readdir(directory, { withFileTypes: true });
        } catch {
          return;
        }
        for (const entry of entries) {
          if (ignoredDirectories.has(entry.name)) continue;
          const fullPath = join(directory, entry.name);
          if (entry.isDirectory()) {
            await walkSearch(fullPath);
            continue;
          }
          const relativePath = relative(workspacePath, fullPath);
          if (mode === "filename") {
            if ((expression || new RegExp(query, "i")).test(entry.name)) matches.push({ path: relativePath });
            continue;
          }
          let content = "";
          try {
            const stat = await fs.stat(fullPath);
            if (stat.size > maxFileBytes) continue;
            content = await fs.readFile(fullPath, "utf8");
          } catch {
            continue;
          }
          const lines = content.split(/\r?\n/);
          for (let index = 0; index < lines.length; index += 1) {
            if ((expression || new RegExp(query, "i")).test(lines[index])) {
              matches.push({ path: relativePath, line: index + 1, text: truncate(lines[index], 300) });
              if (matches.length >= 200) break;
            }
          }
        }
      };
      await walkSearch(target);
      return { ok: true, matches: matches.slice(0, 200) };
    }
    if (name === "run_command") {
      const result = await runProcess(String(args.command || ""), workspacePath, args.timeoutMs);
      return {
        ok: result.exitCode === 0,
        exitCode: result.exitCode,
        stdout: truncate(result.stdout, 50000),
        stderr: truncate(result.stderr, 20000)
      };
    }
    if (name === "fetch_url") {
      const url = new URL(String(args.url || ""));
      if (!["http:", "https:"].includes(url.protocol)) throw new Error("只支持 http/https URL");
      const response = await fetch(url, {
        headers: { "user-agent": "Mozilla/5.0 InkScript/1.0" },
        signal: AbortSignal.timeout(20000)
      });
      const text = await response.text();
      const cleaned = /html/i.test(response.headers.get("content-type") || "")
        ? text
          .replace(/<script[\s\S]*?<\/script>/gi, " ")
          .replace(/<style[\s\S]*?<\/style>/gi, " ")
          .replace(/<[^>]+>/g, " ")
          .replace(/\s+/g, " ")
          .trim()
        : text;
      return {
        ok: response.ok,
        status: response.status,
        url: response.url,
        content: truncate(cleaned, Math.min(Number(args.maxChars) || 30000, 50000))
      };
    }
    if (name === "web_search") {
      const results = await searchPublicWeb(args.query, args.limit);
      return { ok: true, results };
    }
    if (name === "list_skills") {
      return { ok: true, skills: await listSkills(context.skillsRoot) };
    }
    if (name === "read_skill") {
      return { ok: true, ...(await readSkill(context.skillsRoot, args.id, args)) };
    }
    if (name === "git_status") {
      const result = await runProgram("git", ["status", "--short"], workspacePath, 30000);
      return { ok: result.exitCode === 0, output: truncate(result.stdout || result.stderr, 30000) };
    }
    if (name === "git_diff") {
      const commandArgs = ["diff"];
      if (args.range) commandArgs.push(String(args.range));
      if (args.path) commandArgs.push("--", String(args.path));
      const result = await runProgram("git", commandArgs, workspacePath, 30000);
      return { ok: result.exitCode === 0, output: truncate(result.stdout || result.stderr, 50000) };
    }
    return { ok: false, error: `未知工具：${name}` };
  } catch (error) {
    return { ok: false, error: error.message };
  }
}
