import test from "node:test";
import assert from "node:assert/strict";
import {
  buildCreationRedlinePrompt,
  creationHardRedlineGroups,
  creationSelfCheckItems,
  creationRedlineSummary
} from "./creation-redlines.mjs";

test("creation mode redlines cover compliance and pacing gates", () => {
  const prompt = buildCreationRedlinePrompt();
  assert.equal(creationHardRedlineGroups.length, 12);
  assert.equal(creationSelfCheckItems.length, 16);
  assert.match(prompt, /国家安全/);
  assert.match(prompt, /未成年人/);
  assert.match(prompt, /版权/);
  assert.match(prompt, /L0/);
  assert.match(prompt, /L1/);
  assert.match(prompt, /19–24 集/);
  assert.match(prompt, /每 20–30 秒/);
  assert.match(creationRedlineSummary, /硬红线失败直接退回/);
});
