const directWriteTools = new Set([
  "write_file",
  "write_output_file",
  "save_current_output"
]);

export function isBenchmarkWriteCall(toolName, argumentsText) {
  if (directWriteTools.has(String(toolName || ""))) return true;
  if (toolName !== "run_command") return false;
  return /\bpython(?:\.exe)?\s+(?:["'][^"']*["']\s+)?build_docx\.py\b/i.test(String(argumentsText || ""));
}

export function shouldForceBenchmarkWrite({
  executedToolCount,
  deliveryToolsUsed,
  reminderUsed
}) {
  return !deliveryToolsUsed && !reminderUsed && Number(executedToolCount) >= 10;
}
