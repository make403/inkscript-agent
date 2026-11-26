import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import {
  isBenchmarkWriteCall,
  shouldForceBenchmarkWrite
} from "../electron/execution-policy.mjs";

const root = dirname(dirname(fileURLToPath(import.meta.url)));

test("tool loop reserves budget for file output and recovers from repeats", () => {
  const source = readFileSync(join(root, "electron", "main.mjs"), "utf8");
  assert.match(source, /const maxModelSteps\s*=\s*80/);
  assert.match(source, /检测到连续重复的工具调用/);
  assert.match(source, /benchmarkExecutionReminderUsed/);
  assert.match(source, /fileWritingCall/);
  assert.match(source, /forceWriteTool/);
  assert.match(source, /function:\s*\{\s*name:\s*"write_output_file"/);
  assert.match(source, /不要搜索磁盘查找 python\.exe/);
  assert.match(source, /!benchmarkDeliveryRequired && savedOutputs\.some/);
});

test("benchmark write detection ignores source inspection", () => {
  assert.equal(isBenchmarkWriteCall("read_skill", "{\"file\":\"verify_script.py\"}"), false);
  assert.equal(
    isBenchmarkWriteCall("run_command", "{\"command\":\"Get-Content build_docx.py\"}"),
    false
  );
  assert.equal(
    isBenchmarkWriteCall("run_command", "{\"command\":\"python build_docx.py \\\"input.txt\\\"\"}"),
    true
  );
  assert.equal(isBenchmarkWriteCall("write_output_file", "{}"), true);
});

test("benchmark write reminder only starts once after ten tools", () => {
  assert.equal(shouldForceBenchmarkWrite({
    executedToolCount: 9,
    deliveryToolsUsed: false,
    reminderUsed: false
  }), false);
  assert.equal(shouldForceBenchmarkWrite({
    executedToolCount: 10,
    deliveryToolsUsed: false,
    reminderUsed: false
  }), true);
  assert.equal(shouldForceBenchmarkWrite({
    executedToolCount: 20,
    deliveryToolsUsed: true,
    reminderUsed: false
  }), false);
  assert.equal(shouldForceBenchmarkWrite({
    executedToolCount: 20,
    deliveryToolsUsed: false,
    reminderUsed: true
  }), false);
});
