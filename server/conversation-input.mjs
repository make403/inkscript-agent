const INVALID_SERIALIZED_EVENT = "[object Object]";

export function normalizeConversationContent(value) {
  if (typeof value !== "string") return "";
  const content = value.trim();
  return content === INVALID_SERIALIZED_EVENT ? "" : content;
}

export function conversationContentError(value) {
  if (typeof value !== "string") {
    return "消息正文必须是文本";
  }
  if (value.trim() === INVALID_SERIALIZED_EVENT) {
    return "消息正文无效，客户端发送了异常对象，请更新客户端后重试";
  }
  return "";
}
