import test from "node:test";
import assert from "node:assert/strict";
import { extractPathMentions } from "../electron/path-mentions.mjs";

test("extractPathMentions recognizes quoted and unquoted Windows paths", () => {
  assert.deepEqual(
    extractPathMentions('请读取 "D:\\剧本\\灵矩下载.txt"，然后处理 D:\\素材\\参考.docx。'),
    ["D:\\剧本\\灵矩下载.txt", "D:\\素材\\参考.docx"]
  );
});
