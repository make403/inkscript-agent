export function extractPathMentions(value) {
  const text = String(value || "");
  const paths = [];
  const patterns = [
    /"([A-Za-z]:[\\/][^"]+)"/g,
    /'([A-Za-z]:[\\/][^']+)'/g,
    /(?:^|[\s，。；;])([A-Za-z]:[\\/][^\s，。；;]+)/g,
    /(?:^|[\s，。；;])(\\\\[^\\/\s]+[\\/][^\s，。；;]+)/g
  ];
  for (const pattern of patterns) {
    for (const match of text.matchAll(pattern)) {
      const candidate = String(match[1] || "")
        .trim()
        .replace(/[，。；;）)\]}】]+$/, "");
      if (candidate && !paths.includes(candidate)) paths.push(candidate);
    }
  }
  return paths;
}
