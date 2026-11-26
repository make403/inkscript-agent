function escapeJsonControlCharacters(value) {
  let output = "";
  let inString = false;
  let escaped = false;
  for (const char of String(value || "")) {
    if (inString) {
      if (char === "\n") {
        output += "\\n";
        continue;
      }
      if (char === "\r") {
        output += "\\r";
        continue;
      }
      if (char === "\t") {
        output += "\\t";
        continue;
      }
    }
    output += char;
    if (char === "\\" && !escaped) {
      escaped = true;
    } else {
      if (char === '"' && !escaped) inString = !inString;
      escaped = false;
    }
  }
  return output;
}

export function parseToolArguments(raw) {
  const value = String(raw || "{}");
  try {
    return JSON.parse(value);
  } catch {
    return JSON.parse(escapeJsonControlCharacters(value));
  }
}
