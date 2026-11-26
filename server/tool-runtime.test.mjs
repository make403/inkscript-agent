import test from "node:test";
import assert from "node:assert/strict";
import { parseToolArguments } from "../electron/tool-arguments.mjs";

test("tool runtime tolerates raw line breaks inside tool string arguments", () => {
  const args = parseToolArguments(
    `{"path":"分卷/第1-2集.md","content":"第1集\n人物：张三\n张三：你好。\n\n第2集"}`
  );
  assert.equal(args.path, "分卷/第1-2集.md");
  assert.match(args.content, /第1集/);
});
