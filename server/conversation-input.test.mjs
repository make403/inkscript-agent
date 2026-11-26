import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import {
  conversationContentError,
  normalizeConversationContent
} from "./conversation-input.mjs";

const root = dirname(dirname(fileURLToPath(import.meta.url)));

test("conversation content rejects serialized click events", () => {
  assert.equal(normalizeConversationContent("[object Object]"), "");
  assert.match(conversationContentError("[object Object]"), /异常对象/);
});

test("conversation content requires a string", () => {
  assert.equal(normalizeConversationContent({ type: "click" }), "");
  assert.match(conversationContentError({ type: "click" }), /必须是文本/);
});

test("conversation content preserves normal user text", () => {
  assert.equal(normalizeConversationContent("  按我的要求改编剧本  "), "按我的要求改编剧本");
  assert.equal(conversationContentError("按我的要求改编剧本"), "");
});

test("send button does not pass its click event to sendMessage", () => {
  const source = readFileSync(join(root, "renderer", "src", "App.jsx"), "utf8");
  assert.doesNotMatch(source, /onClick=\{\s*sendMessage\s*\}/);
  assert.doesNotMatch(source, /onSubmit=\{\s*sendMessage\s*\}/);
  assert.match(source, /onClick=\{\(\) => sendMessage\(\)\}/);
});
