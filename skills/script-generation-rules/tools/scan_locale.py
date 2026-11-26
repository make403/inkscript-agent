#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""scan_locale.py -- 本土化 / 国别扫描器（v1.0 · CH90 的执行件）

用途：扫剧本里的「非中国大陆元素」。**只提示、不改文件。**

口径（用户 2026-10-19 裁定 —— v1.0 修订）：
  · **硬禁（必改）**：外国人名（音译）· 外国地名（含国家名）。
  · **提示（可留）**：拉丁字母串（可能只是 KTV / CEO / PPT 这类借词）· 外币（建议改人民币）。
  · **允许**：中文语境里的英文缩写与常用外来词（见 LOAN_ALLOW）。
  · **不设数量上限**：涉外情节不限集数、不限外文词数（原「≤3 集 / ≤5 词」作废）。
  · 剧本**全文扫描**（卷首 ＋ 正文，卷首不豁免）。

退出码：默认恒 0；`--strict` 时**只有硬命中**返回 1（提示项不拦）。

用法：
  python -P -B tools/scan_locale.py <剧本文件或目录> [--json] [--out <文件>] [--quiet] [--strict]
  python -P -B tools/scan_locale.py --selftest
"""
import argparse
import io
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

EP_RX = re.compile(u"(?m)^[#>*`\\-\\s]{0,8}\\s*\u7b2c\\s*([0-9]{1,4})\\s*\u96c6")
LATIN_RX = re.compile(u"(?<![A-Za-z])[A-Za-z][A-Za-z'\u2019\\-]{1,}(?![A-Za-z])")

# 中文语境里的英文缩写 / 常用外来词：直接放行（v1.0 用户裁定「KTV 这些可以写进去」）
LOAN_ALLOW = set(u"""CEO CFO CTO COO CHO HR VIP KTV PPT APP ATM GPS SIM USB PDF IPO GDP CPI
DNA MRI CT WiFi WIFI iPhone iPad iOS Android Excel Word Office QQ""".split())

# 行业代码：不算外文
CODE_STOP = set(u"""OS VO EP BT IT CH GAP SHA UTF HTML DOCX TXT AI OK VS MS PF TX TZ CR ST NM
EF RL PK QT IP GE BG VF SF NF GF HF JF LF MF RF TF XF YF ZF QF DF KF""".split())

PLACES = [
    u"\u7ebd\u7ea6", u"\u6d1b\u6749\u77f6", u"\u65e7\u91d1\u5c71", u"\u534e\u76db\u987f", u"\u829d\u52a0\u54e5",
    u"\u6ce2\u58eb\u987f", u"\u897f\u96c5\u56fe", u"\u62c9\u65af\u7ef4\u52a0\u65af", u"\u590f\u5a01\u5937",
    u"\u4f26\u6566", u"\u5df4\u9ece", u"\u67cf\u6797", u"\u7f57\u9a6c", u"\u7c73\u5170", u"\u5a01\u5c3c\u65af",
    u"\u9a6c\u5fb7\u91cc", u"\u5df4\u585e\u7f57\u90a3", u"\u7ef4\u4e5f\u7eb3", u"\u82cf\u9ece\u4e16", u"\u65e5\u5185\u74e6",
    u"\u963f\u59c6\u65af\u7279\u4e39", u"\u5e03\u9c81\u585e\u5c14", u"\u83ab\u65af\u79d1", u"\u5723\u5f7c\u5f97\u5821",
    u"\u4e1c\u4eac", u"\u5927\u962a", u"\u4eac\u90fd", u"\u5317\u6d77\u9053", u"\u9996\u5c14", u"\u91dc\u5c71",
    u"\u65b0\u52a0\u5761", u"\u66fc\u8c37", u"\u5409\u9686\u5761", u"\u8fea\u62dc", u"\u6089\u5c3c", u"\u58a8\u5c14\u672c",
    u"\u591a\u4f26\u591a", u"\u6e29\u54e5\u534e", u"\u54c8\u4f5b", u"\u5251\u6865", u"\u725b\u6d25",
    u"\u534e\u5c14\u8857", u"\u7845\u8c37", u"\u597d\u83b1\u575e", u"\u560e\u7eb3", u"\u6469\u7eb3\u54e5",
    u"\u9a6c\u5c14\u4ee3\u592b", u"\u5df4\u5398\u5c9b", u"\u51b0\u5c9b", u"\u745e\u58eb",
    u"\u7f8e\u56fd", u"\u82f1\u56fd", u"\u6cd5\u56fd", u"\u5fb7\u56fd", u"\u610f\u5927\u5229", u"\u897f\u73ed\u7259",
    u"\u8461\u8404\u7259", u"\u8377\u5170", u"\u6bd4\u5229\u65f6", u"\u745e\u5178", u"\u632a\u5a01", u"\u4e39\u9ea6",
    u"\u82ac\u5170", u"\u4fc4\u7f57\u65af", u"\u4e4c\u514b\u5170", u"\u6ce2\u5170", u"\u6377\u514b", u"\u5965\u5730\u5229",
    u"\u5e0c\u814a", u"\u571f\u8033\u5176", u"\u57c3\u53ca", u"\u5357\u975e", u"\u5df4\u897f", u"\u963f\u6839\u5ef7",
    u"\u58a8\u897f\u54e5", u"\u52a0\u62ff\u5927", u"\u6fb3\u5927\u5229\u4e9a", u"\u65b0\u897f\u5170", u"\u65e5\u672c",
    u"\u97e9\u56fd", u"\u671d\u9c9c", u"\u5370\u5ea6", u"\u6cf0\u56fd", u"\u8d8a\u5357", u"\u9a6c\u6765\u897f\u4e9a",
    u"\u5370\u5c3c", u"\u83f2\u5f8b\u5bbe",
]
NAMES = [
    u"\u6c64\u59c6", u"\u6770\u514b", u"\u739b\u4e3d", u"\u7ea6\u7ff0", u"\u5927\u536b", u"\u8fc8\u514b\u5c14",
    u"\u8a79\u59c6\u65af", u"\u5f7c\u5f97", u"\u4fdd\u7f57", u"\u4e54\u6cbb", u"\u67e5\u7406", u"\u5a01\u5ec9",
    u"\u4ea8\u5229", u"\u5b89\u5a1c", u"\u9732\u897f", u"\u8389\u8389", u"\u827e\u7c73", u"\u51ef\u7279",
    u"\u82cf\u73ca", u"\u6d77\u4f26", u"\u7433\u8fbe", u"\u838e\u62c9", u"\u827e\u739b", u"\u7d22\u83f2\u4e9a",
    u"\u4f0a\u4e3d\u838e\u767d", u"\u514b\u91cc\u65af", u"\u53f2\u8482\u592b", u"\u7f57\u4f2f\u7279", u"\u7406\u67e5\u5fb7",
    u"\u6258\u9a6c\u65af", u"\u4e39\u5c3c\u5c14", u"\u4e9a\u5386\u514b\u65af", u"\u9a6c\u514b", u"\u5c3c\u514b",
    u"\u6258\u5c3c", u"\u6770\u745e", u"\u7c73\u5a05", u"\u5a1c\u5854\u838e", u"\u4f0a\u4e07", u"\u8c22\u5c14\u76d6",
    u"\u7530\u4e2d", u"\u5c71\u672c", u"\u4f50\u85e4", u"\u94c3\u6728", u"\u91d1\u793e\u957f", u"\u6734\u4e3b\u4efb",
    u"\u53f2\u5bc6\u65af", u"\u5e03\u6717", u"\u5a01\u5c14\u900a", u"\u5361\u7279", u"\u5965\u5df4\u9a6c",
]
CURRENCY = [
    u"\u7f8e\u5143", u"\u7f8e\u91d1", u"\u7f8e\u5200", u"\u6b27\u5143", u"\u82f1\u9551", u"\u65e5\u5143",
    u"\u65e5\u5e01", u"\u97e9\u5143", u"\u6e2f\u5e01", u"\u6fb3\u5143", u"\u52a0\u5143", u"\u6cd5\u90ce",
    u"\u5362\u5e03", u"\u65b0\u53f0\u5e01", u"\u6cf0\u94e2", u"\u8d8a\u5357\u76fe", u"\u65b0\u52a0\u5761\u5143",
    u"\u8fea\u62c9\u59c6",
]
SYMBOL_RX = re.compile(u"[\u0024\u20ac\u00a3\uff04]")

PLACE_RX = re.compile(u"|".join(PLACES))
NAME_RX = re.compile(u"|".join(NAMES))
CUR_RX = re.compile(u"|".join(CURRENCY))

LEVEL = {"N": "H", "P": "H", "L": "S", "C": "S"}
TYPENAME = {"L": u"拉丁字母串", "P": u"外国地名", "N": u"外国人名", "C": u"外币"}
FIX = {
    "L": u"\u786e\u8ba4\u662f\u5426\u53ea\u662f\u501f\u8bcd\uff08KTV / CEO / PPT / APP \u7b49\u53ef\u7559\uff09\uff1b\u82e5\u662f\u4eba\u540d / \u62db\u724c / \u6574\u53e5\u5916\u6587 \u2192 \u6539\u4e2d\u6587",
    "P": u"\u5fc5\u6539\uff1a\u6539\u4e2d\u56fd\u57ce\u5e02\uff08\u53ef\u5316\u540d\uff09\u6216\u67b6\u7a7a\u4e2d\u56fd\u57ce\u5e02\uff08\u6c5f\u57ce / \u6d77\u5dde / \u4e91\u5dde\uff09\uff1b\u6d89\u5916\u5267\u60c5\u5199\u300c\u56fd\u5916 / \u6d77\u5916\u300d\u6cdb\u6307\uff0c\u4e0d\u5199\u5177\u4f53\u56fd\u540d",
    "N": u"\u5fc5\u6539\uff1a\u6539\u4e2d\u6587\u59d3\u540d\uff08\u6c88\u77e5\u590f / \u987e\u627f\u5b89 / \u4f55\u6dd1\u82ac\uff09",
    "C": u"\u5efa\u8bae\u6539\u4eba\u6c11\u5e01\uff08\u5143 / \u5757 / \u6bdb\uff09\u2014\u2014 \u89c2\u4f17\u8981\u80fd\u7b97\u8d26\uff1b\u4e0d\u62e6\u622a",
}


def scan_text(text, path=u""):
    lines = text.split("\n")
    hits = []
    ep = 0
    for i, line in enumerate(lines):
        m = EP_RX.match(line)
        if m:
            ep = int(m.group(1))
        seen = set()
        for mt in LATIN_RX.finditer(line):
            tok = mt.group(0)
            up = tok.upper()
            if up in LOAN_ALLOW or up in CODE_STOP:
                continue
            if re.fullmatch(u"[A-Z]{1,4}[0-9]{1,3}", tok) or (tok.isupper() and len(tok) <= 2):
                continue
            if tok in seen:
                continue
            seen.add(tok)
            hits.append({"line": i + 1, "ep": ep, "type": "L", "level": LEVEL["L"],
                         "text": tok, "ctx": line.strip()[:120]})
        for rx, typ in ((PLACE_RX, "P"), (NAME_RX, "N"), (CUR_RX, "C")):
            for m2 in rx.finditer(line):
                t = m2.group(0)
                if t in seen:
                    continue
                seen.add(t)
                hits.append({"line": i + 1, "ep": ep, "type": typ, "level": LEVEL[typ],
                             "text": t, "ctx": line.strip()[:120]})
        ms = SYMBOL_RX.search(line)
        if ms and not CUR_RX.search(line):
            t = ms.group(0)
            if t not in seen:
                seen.add(t)
                hits.append({"line": i + 1, "ep": ep, "type": "C", "level": LEVEL["C"],
                             "text": t, "ctx": line.strip()[:120]})
    return hits


def report(path, hits, nfiles=1):
    hard = [h for h in hits if h["level"] == "H"]
    soft = [h for h in hits if h["level"] == "S"]
    out = []
    out.append(u"# \u672c\u571f\u5316\u626b\u63cf \u00b7 CH90")
    out.append(u"")
    out.append(u"- \u626b\u63cf\u5bf9\u8c61\uff1a%s\uff08\u6587\u4ef6 %d\uff09" % (path, nfiles))
    out.append(u"- \u626b\u63cf\u8303\u56f4\uff1a**\u5168\u6587**\uff08\u5377\u9996 \uff0b \u6b63\u6587\uff09\u00b7 \u5377\u9996\u4e0d\u8c41\u514d")
    out.append(u"- **\u786c\u547d\u4e2d\uff08\u5fc5\u6539\uff09\uff1a%d** \u00b7 \u63d0\u793a\uff08\u53ef\u7559\uff09\uff1a%d" % (len(hard), len(soft)))
    out.append(u"")
    if not hits:
        out.append(u"[OK] \u672a\u53d1\u73b0\u975e\u4e2d\u56fd\u5927\u9646\u5143\u7d20\u3002")
        return "\n".join(out) + "\n"
    for title, rows in ((u"\u786c\u547d\u4e2d \u00b7 \u5fc5\u6539\uff08\u5916\u56fd\u4eba\u540d / \u5916\u56fd\u5730\u540d\uff09", hard),
                        (u"\u63d0\u793a\u9879 \u00b7 \u53ef\u7559\uff08\u7591\u4f3c\u501f\u8bcd / \u5916\u5e01\uff09", soft)):
        out.append(u"## " + title)
        out.append(u"")
        if not rows:
            out.append(u"\u65e0\u3002")
            out.append(u"")
            continue
        out.append(u"| \u884c | \u96c6 | \u7c7b\u578b | \u547d\u4e2d | \u539f\u6587\u7247\u6bb5 | \u5904\u7f6e |")
        out.append(u"|---|---|---|---|---|---|")
        for h in rows:
            out.append(u"| %d | %s | %s | `%s` | %s | %s |" % (
                h["line"], h["ep"] or u"-", TYPENAME[h["type"]], h["text"],
                h["ctx"].replace("|", u"\\|"), FIX[h["type"]]))
        out.append(u"")
    out.append(u"> \u786c\u547d\u4e2d = `CH90` \u4e0d\u901a\u8fc7\uff08\u9664\u975e\u5c5e\u4e8e\u300c\u8bb8\u53ef\u4f8b\u5916\u300d\uff09\u3002\u63d0\u793a\u9879\u4e0d\u62e6\u4ea4\u7a3f\uff1a`KTV` / `CEO` / `PPT` / `APP` \u8fd9\u7c7b\u501f\u8bcd\u53ef\u7559\uff1b\u5916\u5e01\u5efa\u8bae\u6539\u4eba\u6c11\u5e01\u3002")
    return "\n".join(out) + "\n"


def collect(path):
    if os.path.isfile(path):
        with io.open(path, "r", encoding="utf-8", errors="replace") as f:
            return [(path, f.read())]
    out = []
    for root, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in (u"corpus", u".git", u"node_modules"))
        for fn in sorted(files):
            if fn.lower().endswith((".md", ".txt")):
                fp = os.path.join(root, fn)
                with io.open(fp, "r", encoding="utf-8", errors="replace") as f:
                    out.append((fp, f.read()))
    return out


def selftest():
    bad = []
    h = scan_text(u"\u7b2c1\u96c6\n\u6c88\u77e5\u590f\u62ff\u7740\u96f6\u94b1\u3002\n")
    if h:
        bad.append("clean should be 0")
    h = scan_text(u"\u7b2c1\u96c6\n\u987e\u627f\u5b89\u662f\u96c6\u56e2CEO\uff0c\u5f00\u4f1a\u7528PPT\uff0c\u665a\u4e0a\u53bbKTV\u3002\n")
    if h:
        bad.append("KTV/CEO/PPT should be allowlisted")
    h = scan_text(u"\u7b2c1\u96c6\n\u5979\u628a\u8bdd\u8bf4\u7ed9 Amy \u542c\u3002\n")
    if not any(x["type"] == "L" for x in h):
        bad.append("Latin name should hit")
    h = scan_text(u"\u7b2c1\u96c6\n\u4ed6\u4ece\u7ebd\u7ea6\u98de\u56de\u6765\u3002\n")
    if not any(x["type"] == "P" and x["level"] == "H" for x in h):
        bad.append("place should be HARD")
    h = scan_text(u"\u7b2c2\u96c6\n\u6c64\u59c6\u628a\u82b1\u9001\u7ed9\u4e86\u5979\u3002\n")
    if not any(x["type"] == "N" and x["level"] == "H" for x in h):
        bad.append("name should be HARD")
    h = scan_text(u"\u7b2c3\u96c6\n\u5979\u4e00\u4e2a\u6708\u5de5\u8d44\u4e09\u5343\u7f8e\u5143\u3002\n")
    if not any(x["type"] == "C" and x["level"] == "S" for x in h):
        bad.append("currency should be SOFT")
    h = scan_text(u"\u5267\u540d\uff1a\u4e24\u767e\u5757\u7684\u65e5\u5b50\n\u82f1\u6587\u6682\u5b9a\u540d\uff1aThe Girl He Called a Mistake\n\n\u7b2c1\u96c6\n\u6c88\u77e5\u590f\u56de\u5bb6\u3002\n")
    if not any(x["type"] == "L" for x in h):
        bad.append("front matter English title MUST hit (no exemption)")
    h = scan_text(u"\u7b2c1\u96c6\n\u6c88\u77e5\u590fOS\uff1a\u6211\u4e0d\u80fd\u8bf4\u3002\n\u8fd9\u4e00\u96c6\u6309 BP2 \u548c CH90 \u5224\u3002\n")
    if h:
        bad.append("OS / BP2 / CH90 should be skipped")
    h = scan_text(u"\u7b2c1\u96c6\n\u5979\u53ebAmy\uff0c\u4e5f\u53ebCEO\u3002\n")
    toks = [x["text"] for x in h if x["type"] == "L"]
    if toks != ["Amy"]:
        bad.append("multi-hit line should report all non-allowlisted tokens, got %r" % (toks,))
    if bad:
        sys.stdout.write("selftest FAILED: " + "; ".join(bad) + "\n")
        return 1
    sys.stdout.write("selftest: 9/9 pass\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="scan_locale.py -- \u672c\u571f\u5316 / \u56fd\u522b\u626b\u63cf\u5668\uff08CH90\uff09")
    ap.add_argument("path", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.path:
        sys.stderr.write("need <path>\n")
        return 2
    if not os.path.exists(a.path):
        sys.stderr.write("not found: %s\n" % a.path)
        return 2
    items = collect(a.path)
    allhits = []
    chunks = []
    for fp, txt in items:
        h = scan_text(txt, fp)
        for x in h:
            x["file"] = fp
        allhits.extend(h)
        chunks.append(report(fp, h))
    rep = "\n".join(chunks) if len(chunks) > 1 else (chunks[0] if chunks else "")
    if a.out:
        with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(rep)
    if a.json:
        sys.stdout.write(json.dumps({"hits": allhits, "files": len(items)}, ensure_ascii=False, indent=1) + "\n")
    elif not a.quiet:
        sys.stdout.write(rep)
    if a.strict and any(x["level"] == "H" for x in allhits):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
