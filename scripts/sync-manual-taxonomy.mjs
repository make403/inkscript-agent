import { readFileSync, writeFileSync } from "node:fs";
import { basename, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const input = process.argv[2] || process.env.MANUAL_TAXONOMY_HTML;
if (!input) {
  throw new Error("Usage: node scripts/sync-manual-taxonomy.mjs <mindmap.html>");
}

const html = readFileSync(input, "utf8");
const match = html.match(/const DATA\s*=\s*(\{[\s\S]*?\});\s*(?:const|let|var|function|$)/);
if (!match) throw new Error("未在 HTML 中找到 DATA");
const data = JSON.parse(match[1]);

const taxonomy = Object.fromEntries(
  data.groups.flatMap((group) => group.boards).map((board) => [
    board.title,
    board.items.map((item, index) => ({
      id: `${board.title}-${index + 1}`,
      label: item.n,
      code: item.c,
      description: item.d,
      note: item.o
    }))
  ])
);

const output = resolve(root, "server", "manual-mode-taxonomy.mjs");
writeFileSync(
  output,
  [
    `// Generated from ${basename(input)}`,
    `// Source version: ${data.version || "unknown"}`,
    `export const manualModeTaxonomyVersion = ${JSON.stringify(data.version || "unknown")};`,
    `export const manualModeTaxonomy = ${JSON.stringify(taxonomy, null, 2)};`,
    ""
  ].join("\n"),
  "utf8"
);
console.log(JSON.stringify({
  version: data.version,
  boards: Object.keys(taxonomy).length,
  items: Object.values(taxonomy).reduce((sum, items) => sum + items.length, 0),
  output
}, null, 2));
