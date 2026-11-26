# -*- coding: utf-8 -*-
"""scan_review.py -- 《反哺审核单》字段完整性校验（GAP-464 / GAP-466 · 只报差异、绝不改文件）

对账对象：`references/refeed-review.md`

  [A] `## 五、首批记录` 之后的**记录表**：逐行须 8 列齐全
  [B] 每行的**裁定**必须 ∈ {转正, 不转正, 部分转正}
  [C] `裁定人 / 日期` 列必须含 `YYYY-MM-DD`
  [D] `样本` 列必须含 `D-HG-###`；`集数` 列必须含数字；**样本数须 = 集数数**（转正行）
  [E] `## 六、本批未通过` 表：每行**理由列非空**、裁定 ∈ {不转正, 部分转正}
  [F] （可选 · 传 corpus_root 时）`样本` 里的每个 `D-HG-###` 必须在 `cards/` 存在

判定：缺列 / 枚举越界 / 无日期 / 样本-集数不等 = FAIL；样本卡缺失 = FAIL（仅在给 corpus_root 时）。
     「未通过」表存在但理由为空 = WARN（历史行允许空理由，本单不允许）。

用法：
  python tools/scan_review.py <rules_root> [<corpus_root>]     # 例如 rules-v659 corpus-v659
  python tools/scan_review.py --selftest
"""
import io, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")

RE_DHG = re.compile(r"D-HG-\d{3}")
RE_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
VERDICTS = ("转正", "不转正", "部分转正")
HDR5 = "## 五、"
HDR6 = "## 六、"
BAD5 = "本批未通过"


def _cells(line):
    if not line.startswith("|"):
        return None
    parts = line.split("|")
    if len(parts) < 3:
        return None
    return [p.strip() for p in parts[1:-1]]


def _is_sep(cells):
    return all(set(c) <= set("-: ") and c for c in cells)


def parse_tables(md):
    """返回 (recs5, recs6) —— 每项为 dict(cells=[...], no=int)"""
    lines = md.split("\n")
    recs5, recs6 = [], []
    cur = None
    no = 0
    for L in lines:
        if L.startswith("## "):
            if L.startswith(HDR5):
                cur = "5"
            elif L.startswith(HDR6) and BAD5 in L:
                cur = "6"
            elif L.startswith("## "):
                cur = None
            continue
        cells = _cells(L)
        if cells is None or cur is None:
            continue
        if _is_sep(cells):
            continue
        if any("项" == c or c == "项" for c in cells[:2]) or (cells and cells[0] in ("#", "项")):
            continue
        no += 1
        (recs5 if cur == "5" else recs6).append({"cells": cells, "no": no})
    return recs5, recs6


def judge(md, cards=None):
    """cards = set of existing drama ids or None. -> (fail, warn, n5, n6)"""
    fail, warn = [], []
    recs5, recs6 = parse_tables(md)
    if not recs5:
        fail.append("A 空：未解析到 `## 五、` 记录表任何数据行")
    for r in recs5:
        c = r["cells"]
        tag = "行%d" % r["no"]
        if len(c) != 8:
            fail.append("A %s 列数 %d ≠ 8：%s" % (tag, len(c), c[:2]))
            continue
        item, smp, eps, rule, verdict, who, evi = c[1], c[2], c[3], c[4], c[5], c[6], c[7]
        if not item:
            fail.append("A %s 缺 `项`" % tag)
        ids = RE_DHG.findall(smp)
        if not ids:
            fail.append("A %s `样本` 无 `D-HG-###`" % tag)
        nums = re.findall(r"\d+", eps)
        if not nums:
            fail.append("A %s `集数` 无数字" % tag)
        elif ids and len(nums) != len(ids):
            fail.append("A %s 样本数 %d ≠ 集数个数 %d" % (tag, len(ids), len(nums)))
        if len(rule) < 8:
            fail.append("A %s `达标口径` 过短（判为未写）" % tag)
        base = verdict.replace("*", "").replace(" ", "")
        hit = [v for v in VERDICTS if base.startswith(v)]
        if len(hit) != 1:
            fail.append("B %s 裁定「%s」∉ {转正, 不转正, 部分转正}" % (tag, verdict))
        if not RE_DATE.search(who):
            fail.append("C %s `裁定人 / 日期` 缺 `YYYY-MM-DD`" % tag)
        if len(evi) < 3:
            fail.append("A %s `证据引用` 过短（判为未写）" % tag)
        if cards is not None:
            for i in ids:
                if i not in cards:
                    fail.append("F %s 样本卡缺失：%s" % (tag, i))
    for r in recs6:
        c = r["cells"]
        tag = "未通过行%d" % r["no"]
        if len(c) < 4:
            continue
        verdict = c[-2] if len(c) >= 4 else c[-1]
        reason = c[-1]
        base = verdict.replace("*", "").replace(" ", "")
        if not base.startswith(("不转正", "部分转正")):
            fail.append("E %s 裁定应为「不转正 / 部分转正」，实为「%s」" % (tag, verdict))
        if len(reason) < 8:
            warn.append("E %s 理由列过短（建议写清）" % tag)
    return fail, warn, len(recs5), len(recs6)


SELFTEST = []
_H = "| # | 项 | 样本 | 集数 | 达标口径 | 裁定 | 裁定人 / 日期 | 证据引用 |\n|---|---|---|---|---|---|---|---|\n"
_H6 = "| 项 | 样本 | 裁定 | 理由 |\n|---|---|---|---|\n"


def _mk(rows5, rows6):
    s = "# t\n\n## 五、首批记录（v）\n\n" + _H + "".join(rows5)
    s += "\n## 六、本批未通过\n\n" + _H6 + "".join(rows6)
    return s


_R_OK = "| 1 | `NM16-A x` | `D-HG-010` / `D-HG-021` | 65 / 100 | 桶线 ≥3 部且 ≥2 部 60-100 集；实测 5 部 | 转正 | 用户 / 2026-09-30 | `§3.2` · `GAP-442` |\n"
_R6_OK = "| `ST06 x ST18` | `D-HG-061` / `D-HG-070` | 不转正 | 换皮对折 1 部后组合仍 2 部，且组合口径未定义 |\n"
SELFTEST = [
    ("全合规", _mk([_R_OK], [_R6_OK]), None, 0, 0),
    ("缺日期", _mk([_R_OK.replace("2026-09-30", "昨天")], [_R6_OK]), None, 1, 0),
    ("裁定越界", _mk([_R_OK.replace("| 转正 |", "| 通过 |")], [_R6_OK]), None, 1, 0),
    ("样本数≠集数数", _mk([_R_OK.replace("65 / 100", "65")], [_R6_OK]), None, 1, 0),
    ("缺样本", _mk([_R_OK.replace("`D-HG-010` / `D-HG-021`", "无")], [_R6_OK]), None, 1, 0),
    ("空记录表", _mk([], [_R6_OK]), None, 1, 0),
    ("样本卡缺失", _mk([_R_OK], [_R6_OK]), {"D-HG-010"}, 1, 0),
    ("未通过表理由过短", _mk([_R_OK], ["| `X` | `D-HG-001` | 不转正 | 无 |\n"]), None, 0, 1),
    ("未通过表裁定错", _mk([_R_OK], [_R6_OK.replace("不转正", "转正")]), None, 1, 0),
    ("多行合规", _mk([_R_OK, _R_OK.replace("| 1 |", "| 2 |")], [_R6_OK, _R6_OK]), None, 0, 0),
]

if "--selftest" in sys.argv:
    ok = 0
    for i, (name, md, cards, wf, ww) in enumerate(SELFTEST, 1):
        f, w, n5, n6 = judge(md, cards)
        good = (len(f) == wf and len(w) == ww)
        ok += good
        print("%3d. %-22s FAIL %d/%d · WARN %d/%d · 行 %d/%d  %s" % (i, name, len(f), wf, len(w), ww, n5, n6, "OK" if good else "NG"))
        if not good:
            for x in f: print("       fail>", x)
            for x in w: print("       warn>", x)
    print("--selftest：%d / %d 通过" % (ok, len(SELFTEST)))
    sys.exit(0 if ok == len(SELFTEST) else 1)

if len(sys.argv) < 2:
    print(__doc__); sys.exit(2)
R = sys.argv[1]
C = sys.argv[2] if len(sys.argv) > 2 else None
p = os.path.join(R, "references", "refeed-review.md")
if not os.path.exists(p):
    print("缺文件：", p); sys.exit(2)
md = io.open(p, encoding="utf-8").read()
cards = None
cp = os.path.join(C, "cards") if C else None
if cp and os.path.isdir(cp):
    cards = {os.path.basename(x)[:-5] for x in os.listdir(cp) if x.endswith(".json")}
print("== scan_review（《反哺审核单》字段完整性 · GAP-464 / GAP-466 · 只报差异不改文件）==")
print("审核单 :", p)
print("语料卡 :", ("%d 张" % len(cards)) if cards else "（未提供 · 跳过 F 项）")
print("-" * 62)
fail, warn, n5, n6 = judge(md, cards)
print("记录行 : §五 %d 行 · §六 %d 行" % (n5, n6))
for x in fail: print("  FAIL", x)
for x in warn: print("  WARN", x)
print("结论：FAIL %d · WARN %d → %s" % (len(fail), len(warn), "OK" if not fail else "不通过"))
sys.exit(0 if not fail else 1)
