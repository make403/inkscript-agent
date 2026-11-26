# -*- coding: utf-8 -*-
"""scan_tz.py -- TZ 轴一致性对账（GAP-195 / GAP-430 · 只报差异、绝不改文件）

对账三处：
  [A] `references/genre-atlas.md` 的**族定义**（`### TZn` 标题）集合
  [B] 该文件的**速查表**行（`| **TZn** |`）集合  ← 与 [A] 必须逐值一致
  [C] 全库**声明域**：`附录 A 行（N 族）` ／ `TZ1–TZn`（formula-library §37.2 · breakdown-agent 剧卡 Schema）
  [D] 语料卡**实际用到的** `TZ<n>` 值域（只用不看分布）

判定：A ↔ B 不一致 = FAIL；C 的上限 / 族数与 A 不一致 = FAIL；D 出现 > C 上限的值 = FAIL；
      已定义但 0 部样本的族 = WARN（候选 · 试验族正常）。

用法：
  python tools/scan_tz.py <rules_root> [<corpus_root>]     # 例如 rules-v655 corpus-v655
  python tools/scan_tz.py --selftest
"""
import io, os, re, sys, json, glob
sys.stdout.reconfigure(encoding="utf-8")

RE_SEC = re.compile(r"^###\s*TZ(\d+)", re.M)          # 族定义标题
RE_ROW = re.compile(r"^\|\s*\*\*TZ(\d+)\*\*\s*\|", re.M)  # 速查表行
RE_APP = re.compile(r"题材族全景 TZ（\*{0,2}(\d+)\*{0,2}\s*族")  # 附录 A 行
RE_DEC = re.compile(r"TZ1\s*[–—-]\s*TZ(\d+)")          # 编码域声明
RE_CARD = re.compile(r"TZ(\d+)")


def defined(atlas):
    return sorted({int(m) for m in RE_SEC.findall(atlas)})


def speed_rows(atlas):
    return sorted({int(m) for m in RE_ROW.findall(atlas)})


def append_a_count(fl):
    return sorted({int(m) for m in RE_APP.findall(fl)})


def declared_upper(files):
    """files = [(名字, 文本)] → {上限: [来源...]}"""
    out = {}
    for name, txt in files:
        for m in RE_DEC.findall(txt):
            out.setdefault(int(m), []).append(name)
    return out


def card_used(corpus):
    used = {}
    for p in sorted(glob.glob(os.path.join(corpus, "cards", "*.json"))):
        try:
            d = json.load(io.open(p, encoding="utf-8"))
        except Exception:
            continue
        tz = d.get("TZ")
        if not isinstance(tz, str):
            continue
        for m in RE_CARD.findall(tz):
            used.setdefault(int(m), []).append(os.path.basename(p)[:-5])
    return used


def judge(defs, rows, app, dec, used):
    """纯函数：输入四组数据，输出 (fail 列表, warn 列表)。供 --selftest 直接测。"""
    fail, warn = [], []
    if defs != rows:
        fail.append("A/B 不一致：族定义 %s ／ 速查表 %s" % (defs, rows))
    if not defs:
        fail.append("A 空：genre-atlas.md 未解析到任何 `### TZn` 族定义")
    top = max(defs) if defs else 0
    for n in app:
        if n != len(defs):
            fail.append("C 附录 A 行声明「%d 族」，而族定义实测 **%d 个**" % (n, len(defs)))
    if not app:
        fail.append("C 缺：formula-library 未找到「题材族全景 TZ（N 族」声明行")
    for n, srcs in sorted(dec.items()):
        if n != top:
            fail.append("C 编码域上限 TZ%d（%s）≠ 族定义上限 TZ%d" % (n, ",".join(sorted(set(srcs))), top))
    if not dec:
        fail.append("C 缺：全库未找到 `TZ1–TZn` 编码域声明")
    for n, cs in sorted(used.items()):
        if n > top:
            fail.append("D 卡内出现 TZ%d（> 上限 TZ%d）：%s" % (n, top, ",".join(cs[:4])))
    for n in defs:
        if n not in used:
            warn.append("W 族 TZ%d 已定义但 0 部样本（候选 · 试验族正常）" % n)
    return fail, warn


SELFTEST = [
    # (说明, defs, rows, app, dec, used, want_fail数, want_warn数)
    ("全一致", [1, 2, 3], [1, 2, 3], [3], {3: ["x"]}, {1: ["c1"], 2: ["c2"], 3: ["c3"]}, 0, 0),
    ("A/B 不一致", [1, 2, 3], [1, 2], [3], {3: ["x"]}, {1: ["c"], 2: ["c"], 3: ["c"]}, 1, 0),
    ("A 空", [], [], [3], {3: ["x"]}, {}, 3, 0),
    ("附录 A 族数不符", [1, 2, 3], [1, 2, 3], [9], {3: ["x"]}, {1: ["c"], 2: ["c"], 3: ["c"]}, 1, 0),
    ("附录 A 声明缺失", [1, 2, 3], [1, 2, 3], [], {3: ["x"]}, {1: ["c"], 2: ["c"], 3: ["c"]}, 1, 0),
    ("编码域上限不符", [1, 2, 3], [1, 2, 3], [3], {9: ["y"]}, {1: ["c"], 2: ["c"], 3: ["c"]}, 1, 0),
    ("编码域缺失", [1, 2, 3], [1, 2, 3], [3], {}, {1: ["c"], 2: ["c"], 3: ["c"]}, 1, 0),
    ("卡内越界", [1, 2, 3], [1, 2, 3], [3], {3: ["x"]}, {1: ["c"], 4: ["c9"]}, 1, 2),
    ("零样本族 WARN", [1, 2, 3], [1, 2, 3], [3], {3: ["x"]}, {1: ["c"], 2: ["c"]}, 0, 1),
    ("多来源同上限不判错", [1, 2], [1, 2], [2], {2: ["a", "b", "c"]}, {1: ["c"], 2: ["c"]}, 0, 0),
]

if "--selftest" in sys.argv:
    ok = 0
    for i, (name, d, r, a, dc, u, wf, ww) in enumerate(SELFTEST, 1):
        f, w = judge(d, r, a, dc, u)
        good = (len(f) == wf and len(w) == ww)
        ok += good
        print("%3d. %-24s FAIL %d/%d · WARN %d/%d  %s" % (i, name, len(f), wf, len(w), ww, "OK" if good else "NG"))
        if not good:
            for x in f: print("       fail>", x)
            for x in w: print("       warn>", x)
    print("--selftest：%d / %d 通过" % (ok, len(SELFTEST)))
    sys.exit(0 if ok == len(SELFTEST) else 1)

if len(sys.argv) < 2:
    print(__doc__); sys.exit(2)
R = sys.argv[1]
C = sys.argv[2] if len(sys.argv) > 2 else None
atlas_p = os.path.join(R, "references", "genre-atlas.md")
fl_p = os.path.join(R, "references", "formula-library.md")
ba_p = os.path.join(R, "references", "breakdown-agent.md")
for q in (atlas_p, fl_p):
    if not os.path.exists(q):
        print("缺文件：", q); sys.exit(2)
atlas = io.open(atlas_p, encoding="utf-8").read()
fl = io.open(fl_p, encoding="utf-8").read()
files = [("formula-library §37.2", fl)]
if os.path.exists(ba_p):
    files.append(("breakdown-agent 剧卡 Schema", io.open(ba_p, encoding="utf-8").read()))
defs, rows = defined(atlas), speed_rows(atlas)
app, dec = append_a_count(fl), declared_upper(files)
used = card_used(C) if (C and os.path.isdir(C)) else {}
print("== scan_tz（GAP-195 / GAP-430 · TZ 轴一致性对账 · 只报差异不改文件）==")
print("族定义 A :", defs, "（%d 个）" % len(defs))
print("速查表 B :", rows)
print("附录 A C :", app, "族")
print("编码域 C :", {k: sorted(set(v)) for k, v in sorted(dec.items())})
print("卡内实测 D:", sorted(used))
print("-" * 62)
fail, warn = judge(defs, rows, app, dec, used)
for x in fail: print("  FAIL", x)
for x in warn: print("  WARN", x)
print("结论：FAIL %d · WARN %d → %s" % (len(fail), len(warn), "OK" if not fail else "不通过"))
sys.exit(0 if not fail else 1)
