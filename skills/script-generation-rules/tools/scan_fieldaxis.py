# -*- coding: utf-8 -*-
"""scan_fieldaxis.py -- 字段表 / 实卡 / 编码域 三处对账（v1.0 新增 · GAP-431 / 432）

用途：自动 Agent 在「按字段名取卡值」或「按轴编号取值」之前，先跑本工具确认**声明与实测一致**。

两条检查：
  C1 编码域是否落后 —— `references/formula-library.md §37.2` 声明的 `X##–X##` 上限，必须 **≥**
     权威定义文件里「**行首定义行**」（形如 `| **RL28** | …`）出现的最大编号。
     **落后 = FAIL**（`GAP-431` 病例）；行内已注明「候选」者降为 WARN。
  C2 剧卡字段表 ↔ 实卡 —— `modules/story-structure.md §4.2` 声明的剧卡字段名 与
     `corpus/cards/*.json` 的键集合作差；**声明了但全库 0 张卡携带 = WARN**。
只报差异、不改文件。
用法：
  python tools/scan_fieldaxis.py <skill_root>     # 目录需含 references/ templates/ corpus/
  python tools/scan_fieldaxis.py --selftest
退出码：0 = 通过（可含 WARN）；1 = 有 FAIL；2 = 参数/读文件错误
"""
import io
import json
import os
import re
import sys

# 前缀 → 权威定义文件（相对 skill_root）
AXIS_FILE = {
    "CH": "templates/self-check.md", "S": "templates/self-check.md", "G": "templates/self-check.md",
    "RL": "references/formula-library.md", "ST": "references/formula-library.md",
    "PH": "references/formula-library.md", "H": "references/formula-library.md",
    "B": "references/formula-library.md", "NM": "references/formula-library.md",
    "CR": "references/formula-library.md", "TX": "references/formula-library.md",
    "MS": "references/formula-library.md", "PF": "references/formula-library.md",
    "R": "references/formula-library.md", "TZ": "references/formula-library.md",
}
BACKTICK = re.compile(r"`([A-Za-z_][A-Za-z0-9_.]*)`")
HEAD_FIELD = re.compile(r"^###\s*4\.2\s")


def read(path):
    return io.open(path, encoding="utf-8-sig").read()


def declared_ranges(fl_text):
    """{前缀: (lo, hi, row_text)} —— 取 §37.2 里 `| `PRE` | …` 行的 X##–X## 声明。"""
    out = {}
    for line in fl_text.split("\n"):
        m = re.match(r"^\|\s*`([A-Z]{1,3})`\s*\|", line)
        if not m:
            continue
        pre = m.group(1)
        nums = re.findall(r"\b%s(\d{2,3})\b" % re.escape(pre), line)
        if not nums:
            continue
        v = [int(x) for x in nums]
        out[pre] = (min(v), max(v), line)
    return out


def measured_max(text, pre):
    """只认「行首定义行」：| **RL28** | / | ST21（候选…）| / | CH01 | 。"""
    rx = re.compile(r"^\|\s*\*{0,2}%s(\d{1,3})" % re.escape(pre))
    nums = [int(m.group(1)) for m in (rx.match(l) for l in text.split("\n")) if m]
    return max(nums) if nums else 0


def section(text, head_rx, stop_rx):
    L = text.split("\n")
    i = next((k for k, l in enumerate(L) if head_rx.match(l)), -1)
    if i < 0:
        return ""
    j = next((k for k in range(i + 1, len(L)) if stop_rx.match(L[k])), len(L))
    return "\n".join(L[i:j])


def declared_card_fields(ba_text):
    """§4.2 剧卡字段表：取「#」列 + 「字段」列，剥掉 `a.b` 的 `.b` 后缀。"""
    sec = section(ba_text, HEAD_FIELD, re.compile(r"^###\s"))
    fields = []
    for line in sec.split("\n"):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        if not re.fullmatch(r"\**\d{1,2}[a-z]?\**（?[^）]*）?\**", cells[0]):
            continue
        for n in BACKTICK.findall(cells[1]):
            n = n.split(".")[0]
            if n not in fields:
                fields.append(n)
    return fields


def card_keys(cards_dir):
    keys, n = set(), 0
    for f in sorted(os.listdir(cards_dir)):
        if not f.endswith(".json"):
            continue
        keys |= set(json.load(io.open(os.path.join(cards_dir, f), encoding="utf-8-sig")).keys())
        n += 1
    return keys, n


def run(root):
    fl_p = os.path.join(root, "references", "formula-library.md")
    ba_p = os.path.join(root, "references", "breakdown-agent.md")
    cd = os.path.join(root, "corpus", "cards")
    for p in (fl_p, ba_p, cd):
        if not os.path.exists(p):
            print("读文件错误：%s 不存在" % p)
            return 2
    fl, ba = read(fl_p), read(ba_p)
    fail, warn = [], []

    dec = declared_ranges(fl)
    for pre, (lo, hi, row) in sorted(dec.items()):
        rel = AXIS_FILE.get(pre)
        if not rel:
            continue
        ap = os.path.join(root, rel)
        if not os.path.exists(ap):
            warn.append((1, pre, "权威文件缺失：%s" % rel))
            continue
        mx = measured_max(read(ap), pre)
        if not mx:
            continue
        if hi < mx:
            msg = ("编码域声明 %s%02d–%s%02d 落后于权威实测 %s%02d（%s）"
                   % (pre, lo, pre, hi, pre, mx, rel))
            (warn if "候选" in row else fail).append((1, pre, msg))
        elif hi > mx:
            warn.append((1, pre, "声明上限 %s%02d 高于实测 %s%02d（%s · 多为候选未启用）"
                         % (pre, hi, pre, mx, rel)))

    decl = declared_card_fields(ba)
    keys, ncards = card_keys(cd)
    miss = [d for d in decl if d not in keys]
    if miss:
        warn.append((2, "字段表", "§4.2 声明 %d 个剧卡字段，全库 %d 张卡均未携带：%s"
                     % (len(decl), ncards, " / ".join(miss))))
    extra = sorted(k for k in keys if k not in decl and not k.endswith("_note"))
    return fail, warn, {"card_fields": len(decl), "cards": ncards, "card_keys": len(keys),
                        "axis_rows": len(dec), "extra": extra}


SELFTEST = [
    ("declared_ranges", declared_ranges("| `RL` | x | **RL01–RL26** | y | `RL22` |"),
     {"RL": (1, 26, "| `RL` | x | **RL01–RL26** | y | `RL22` |")}),
    ("declared_ranges 无数字", declared_ranges("| `XX` | 无编号 |"), {}),
    ("measured_max 定义行", measured_max("| **RL28** | x |\n| `RL01` | y |", "RL"), 28),
    ("measured_max 候选行", measured_max("| **ST21（候选 · 未启用）** | x |", "ST"), 21),
    ("measured_max 空", measured_max("RL28 出现在句中", "RL"), 0),
    ("section 切片", section("a\n### 4.2 x\nb\n### 5\nc", HEAD_FIELD, re.compile(r"^###\s")),
     "### 4.2 x\nb"),
    ("declared_card_fields", declared_card_fields(
        "### 4.2 剧卡 Drama Card\n| **43（候选）** | **`source_file_title`** | string | ✖ | x |\n### 4.2b y"),
     ["source_file_title"]),
    ("declared_card_fields 剥后缀", declared_card_fields(
        "### 4.2 z\n| **38** | **`payoff_check.h_to_pf_ratio`** | number | ✔ | x |\n### e"),
     ["payoff_check"]),
]


def selftest():
    ok = 0
    for name, got, want in SELFTEST:
        assert got == want, "selftest FAIL %s：got=%r want=%r" % (name, got, want)
        ok += 1
    print("--selftest %d / %d 全通过" % (ok, len(SELFTEST)))
    return 0


def main(argv):
    if len(argv) == 2 and argv[1] == "--selftest":
        return selftest()
    if len(argv) != 2:
        print(__doc__)
        return 2
    r = run(argv[1])
    if isinstance(r, int):
        return r
    fail, warn, st = r
    print("=== scan_fieldaxis ===")
    print("§4.2 剧卡字段声明 %d 个 · 实卡 %d 张 · 实卡键 %d 个 ｜ §37.2 编码域行 %d 个"
          % (st["card_fields"], st["cards"], st["card_keys"], st["axis_rows"]))
    print("---- FAIL（%d）----" % len(fail))
    for c, k, m in fail:
        print("  [C%d] %s %s" % (c, k, m))
    print("---- WARN（%d）----" % len(warn))
    for c, k, m in warn:
        print("  [C%d] %s %s" % (c, k, m))
    if st["extra"]:
        print("  [C2] 实卡有、§4.2 未列的键 %d 个（仅供核对 · 多为 §4.2b 及后续批次新增）：%s"
              % (len(st["extra"]), " / ".join(st["extra"][:24])))
    print("结论：FAIL %d · WARN %d ｜ %s" % (len(fail), len(warn), "通过" if not fail else "不通过"))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
