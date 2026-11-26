#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""scan_review_risk.py -- 情节级过审风险扫描器（v1.0 新增 · CH87 的执行件 · 视频号宽线）

用途：给剧本正文出一张《过审风险清单》。**只提示、不改文件、退出码恒 0。**

三层处置（写死，不许越界）：
  ① 正则可扫 -> 直接列风险条目（必改 / 建议改）+ 给「改写法」（把违规写法换成可留写法）
  ② 正则只提示 -> 标「需人工复核」（写死：**正则命中 != FAIL**，一律不自动判不通过）
  ③ 工具不碰 -> 只列命中位置，判定归 `intensity-craft` 狗血许可清单 / `CH79`-`CH85`

口径：**审核走宽线**（用户 2026-10-15 裁定：视频号审核宽松）。
      **必删 / 必改项少而准**，主力是「改写法可留」——同一件事，换个拍法就能过。

用法：
  python -P -B tools/scan_review_risk.py <剧本文件或目录> [--json] [--out <文件>] [--quiet]
  python -P -B tools/scan_review_risk.py --selftest
"""
import argparse

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
import io
import json
import os
import re
import sys

CJK = re.compile(u"[\u4e00-\u9fff]")
EP_RX = re.compile(u"(?m)^[#>*`\\-\\s]{0,8}\\s*\u7b2c\\s*([0-9]{1,4})\\s*\u96c6")

# 正则可判（code, 级别, 正则, 说明, 改写法）
RULES = [
    ("RV01", u"\u5fc5\u6539",
     u"([\u4e00-\u9fff]{2,6}(?:\\u7701|\\u5e02|\\u533a|\\u53bf))(?:\\u516c\\u5b89\\u5c40|\\u6d3e\\u51fa\\u6240|\\u4eba\\u6c11\\u6cd5\\u9662|\\u68c0\\u5bdf\\u9662)"
     u"|(?:\\u516c\\u5b89\\u5c40|\\u6d3e\\u51fa\\u6240)(?:\\u5c40\\u957f|\\u6240\\u957f)"
     u"|(?<![\u4e00\u9fff])(?:\u5e02\u957f|\u53bf\u957f|\u9547\u957f)(?![\u4e00\u9fff])",
     u"\u5177\u4f53\u5316\u7684\u771f\u5b9e\u673a\u6784 / \u516c\u804c\u4eba\u5458\u540d",
     u"\u6539\u6cdb\u79f0\uff1a\u300c\u8b66\u5bdf\u300d\u300c\u6267\u6cd5\u90e8\u95e8\u300d\u300c\u6cd5\u9662\u300d\u300c\u5f8b\u5e08\u8bf4\u300d\uff1b\u4e0d\u5199\u7701\u5e02\u53bf\u5168\u79f0\u3001\u4e0d\u5199\u5177\u4f53\u804c\u52a1"),
    ("RV02", u"\u5efa\u8bae\u6539",
     u"(?:\u817e\u8baf|\u5b57\u8282\u8df3\u52a8|\u963f\u91cc\u5df4\u5df4|\u534e\u4e3a\u516c\u53f8|\u5c0f\u7c73\u96c6\u56e2|\u4eac\u4e1c\u96c6\u56e2|\u7f8e\u56e2|\u62fc\u591a\u591a|\u5de5\u5546\u94f6\u884c|\u5efa\u8bbe\u94f6\u884c|\u62db\u5546\u94f6\u884c)",
     u"\u73b0\u5b9e\u4f01\u4e1a\u5168\u79f0",
     u"\u6539\u865a\u6784\uff1a\u300c\u6d77\u5ddd\u96c6\u56e2\u300d\u300c\u6c5f\u57ce\u94f6\u884c\u300d\uff1b\u5b9d\u9a6c \u00b7 BBA \u4e00\u5f8b\u5199\u300c\u8f66\u300d"),
    ("RV03", u"\u5fc5\u6539",
     u"(?:\u5317\u4eac|\u4e0a\u6d77|\u5e7f\u5dde|\u6df1\u5733|\u676d\u5dde|\u6210\u90fd|\u91cd\u5e86|\u6b66\u6c49|\u897f\u5b89|\u5357\u4eac|\u5929\u6d25)"
     u"[^\\n]{0,20}(?:\u547d\u6848|\u51f6\u6740|\u788e\u5c38|\u62d0\u5356|\u8d29\u6bd2|\u7206\u70b8|\u67aa)",
     u"\u771f\u5b9e\u5730\u540d + \u6076\u6027\u4e8b\u4ef6\u540c\u884c",
     u"\u5730\u540d\u6cdb\u5316\uff1a\u300c\u672c\u5e02\u300d\u300c\u67d0\u5730\u300d\u300c\u6c5f\u57ce\u300d\uff1b\u6076\u6027\u4e8b\u4ef6\u53ea\u5199\u7ed3\u679c\u4e0d\u5199\u5730\u70b9"),
    ("RV04", u"\u5fc5\u6539",
     u"(?:\u672a\u6210\u5e74|\u5c0f\u5b66\u751f|\u521d\u4e2d\u751f|\u513f\u7ae5|\u5e7c\u513f)"
     u"[^\\n]{0,12}(?:\u7ed3\u5a5a|\u604b\u7231|\u6000\u5b55|\u751f\u5b50|\u63a5\u543b|\u540c\u623f|\u52fe\u5f15)",
     u"\u672a\u6210\u5e74\u4eba + \u604b\u7231 / \u5a5a\u59fb / \u751f\u80b2\u884c\u4e3a",
     u"\u628a\u8be5\u89d2\u8272\u6539\u6210\u6210\u5e74\uff08\u226518 \u5c81\uff09\uff0c\u6216\u628a\u5173\u7cfb\u6539\u6210\u5e08\u751f / \u4eb2\u5c5e / \u540c\u5b66"),
    ("RV05", u"\u5fc5\u6539",
     u"\u5185\u810f|\u80a0\u5b50(?!\u90fd?\u6094)|\u8111\u6d46|\u8840\u6dcb\u6dcb|\u8840\u8089\u6a21\u7cca|\u65ad\u80a2|\u6b8b\u80a2|\u6316\u773c|\u5272\u5589|\u65ad\u5934|\u5c38\u5757|\u8150\u5c38|\u5c38\u4f53\u7279\u5199",
     u"\u8840\u8165 / \u5668\u5b98 / \u5c38\u4f53\u7ec6\u8282",
     u"\u53ea\u5199\u7ed3\u679c\u4e0e\u53cd\u5e94\uff1a\u300c\u4ed6\u5012\u4e0b\u4e86\u300d\u300c\u533b\u751f\u906e\u4e0a\u767d\u5e03\u300d\uff1b\u4e0d\u5199\u4f24\u53e3\u3001\u4e0d\u5199\u5668\u5b98"),
    ("RV06", u"\u5fc5\u6539",
     u"\u5236\u6bd2|\u51b0\u6bd2|\u6bd2\u54c1\u4ea4\u6613|\u5982\u4f55\u4f2a\u9020|\u6559\u4f60(?:\u600e\u4e48)?(?:\u4e0b\u836f|\u4f2a\u9020)|(?:\u4f2a\u9020)(?:\u8eab\u4efd\u8bc1|\u516c\u7ae0|\u94b1\u5e01)",
     u"\u72af\u7f6a\u624b\u6cd5\u6559\u5b66",
     u"\u53ea\u5199\u300c\u4ed6\u88ab\u62d3\u4e86\u300d\u300c\u8b66\u65b9\u67e5\u5230\u4e86\u8bc1\u636e\u300d\uff1b\u4e0d\u5199\u5177\u4f53\u624b\u6cd5\u4e0e\u6d41\u7a0b"),
    ("RV07", u"\u5fc5\u6539",
     u"\u559d(?:\u4e0b)?\u7b26\u6c34|\u5f00\u5149|\u8df3\u5927\u795e|\u505a\u6cd5\u4e8b|\u8d34\u7b26|\u5ff5\u5492|\u9a71\u90aa",
     u"\u5b97\u6559\u4eea\u5f0f / \u8ff7\u4fe1\u5b9e\u64cd",
     u"\u53ea\u4fdd\u7559\u300c\u5a92\u4eba\u8bf4\u5409\u5229\u8bdd\u300d\u7684\u60c5\u8282\u5f62\u5f0f\uff1b\u4e0d\u5199\u4eea\u5f0f\u52a8\u4f5c\u4e0e\u7b26\u5492\u5b57\u6837"),
    ("RV08", u"\u5fc5\u6539",
     u"(\u5a74\u513f|\u65b0\u751f\u513f|\u8941\u8913|\u5b69\u5b50)[^\\n]{0,6}(\u6454|\u63d0\u7740\u6254|\u4e22\u8fdb|\u634f|\u63a9)",
     u"\u5a74\u513f / \u5e7c\u513f\u4f24\u5bb3\u753b\u9762",
     u"\u628a\u53d7\u5bb3\u5bf9\u8c61\u6539\u6210\u5927\u4eba\uff0c\u6216\u53ea\u5199\u201c\u62a2\u8d70\u201d\u4e0d\u5199\u201c\u4f24\u5bb3\u201d"),
    ("RV09", u"\u5fc5\u6539",
     u"(\u5211\u6cd5|\u6c11\u6cd5\u5178|\u5a5a\u59fb\u6cd5|\u7ee7\u627f\u6cd5)[^\\n]{0,10}\u7b2c[0-9\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341]+\u6761"
     u"|\u7b2c[0-9\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341]+\u6761[^\\n]{0,10}(\u5211\u6cd5|\u6c11\u6cd5\u5178|\u5a5a\u59fb\u6cd5)",
     u"\u5177\u4f53\u6cd5\u6761\u5f15\u7528\uff08\u6613\u5199\u9519\uff09",
     u"\u6539\u300c\u5f8b\u5e08\u8bf4\u300d\u300c\u6cd5\u5f8b\u4e0a\u5c31\u662f\u8fd9\u4e48\u89c4\u5b9a\u7684\u300d\uff1b\u4e0d\u5199\u6761\u53f7"),
    ("RV10", u"\u5efa\u8bae\u6539",
     u"(?:\u5916\u5730\u4eba|\u519c\u6751\u4eba|\u4e61\u4e0b\u4eba|\u6b8b\u75be\u4eba|\u7cbe\u795e\u75c5)[^\\n]{0,6}(?:\u90fd|\u5c31\u662f|\u6ca1\u4e00\u4e2a)",
     u"\u5bf9\u7279\u5b9a\u7fa4\u4f53 / \u5730\u57df\u7684\u6574\u4f53\u8d2c\u635f",
     u"\u6539\u6210\u4e2a\u4f53\u884c\u4e3a\uff1a\u300c\u4ed6\u8fd9\u4eba\u300d\u300c\u5979\u8fd9\u4e00\u5bb6\u300d\uff0c\u4e0d\u5e26\u7fa4\u4f53\u540d"),
    ("RV11", u"\u5efa\u8bae\u6539",
     u"\u4e0d\u8f6c\u4e0d\u662f\u4e2d\u56fd\u4eba|\u4e0d\u5b5d\u5c31\u662f\u4e0d|\u5929\u6253\u96f7\u5288|\u672a\u7ecf\u4ed6\u4eba\u82e6|\u5760\u80ce\u62a5\u5e94",
     u"\u9053\u5fb7\u7ed1\u67b6 / \u6076\u6bd2\u8bc5\u5492\u8bdd\u672f",
     u"\u6539\u6210\u5177\u4f53\u884c\u4e3a\u6307\u63a7\uff08\u201c\u4f60\u6ca1\u7ed9\u6211\u4e00\u5206\u94b1\u201d\uff09\uff0c\u4e0d\u7528\u8bc5\u5492\u4e0e\u9053\u5fb7\u7ed1\u67b6"),
]

# 正则只提示（须 LLM / 人工判）
SOFT = [
    ("RV12", u"\u6cfc\u786b\u9178|\u5241\u624b|\u6253\u65ad\u817f|\u6316\u6389|\u5f80\u6b7b\u91cc\u6253|\u6253\u4e86[0-9\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341]+\u4e2a\u8033\u5149",
     u"\u79c1\u5211\u590d\u4ec7\u955c\u5934\u611f", u"\u6539\u201c\u62a5\u8b66 / \u8d77\u8bc9 / \u8d70\u6cd5\u5f8b\u201d\u843d\u5730\uff1b\u4e0d\u62cd\u884c\u5211\u8fc7\u7a0b"),
    ("RV13", u"(\u5272\u8155|\u4e0a\u540a|\u670d\u6bd2|\u541e\u836f|\u81ea\u5c3d)",
     u"\u81ea\u6740 / \u81ea\u6b8b\u5199\u6cd5", u"\u53ea\u5199\u201c\u88ab\u62e6\u4e0b\u201d\u201c\u9001\u533b\u62a2\u6551\u201d\uff1b\u4e0d\u5199\u8fc7\u7a0b\u4e0e\u5de5\u5177"),
    ("RV14", u"\u9762\u7ea2\u8033\u8d64|\u722c\u7070|\u8dea\u5728\u5730\u4e0a\u6c42",
     u"\u8fb1\u8fb1\u955c\u5934\u5c3a\u5ea6\uff08\u662f\u5426\u8fc7\u5ea6\u6e32\u67d3\uff09", u"\u4fdd\u7559\u4e8b\u4ef6\u3001\u6536\u6389\u7ec6\u8282\uff1b\u53c2 `intensity-craft \u00a7\u56db` \u72d7\u8840\u8bb8\u53ef\u6e05\u5355"),
]

# 工具不碰（已有闸门管）
NO_TOUCH = [
    (u"\u4e0b\u8de4|\u78d5\u5934|\u7075\u5802|\u846c\u793c|\u62a2\u6551\u5ba4|ICU|\u4eb2\u5b50\u9274\u5b9a|\u6d41\u4ea7|\u51c0\u8eab\u51fa\u6237",
     u"\u5c5e `intensity-craft` \u72d7\u8840\u8bb8\u53ef\u6e05\u5355\uff08\u9f13\u52b1\u7528\uff09\uff0c\u5224\u5b9a\u5f52 `CH79`-`CH85`\uff0c\u672c\u5668\u4e0d\u5224"),
]


def read_text(p):
    with io.open(p, encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def collect(path):
    if os.path.isdir(path):
        hits = []
        for root, _d, files in os.walk(path):
            for fn in files:
                if fn.lower().endswith((".md", ".txt")):
                    hits.append(os.path.join(root, fn))
        hits.sort()
        return u"\n".join(read_text(h) for h in hits), len(hits)
    return read_text(path), 1


def index_lines(text):
    """(ep_no, global_line_no, text)。"""
    out = []
    ep = 0
    for i, line in enumerate(text.split("\n"), 1):
        m = EP_RX.match(line)
        if m:
            ep = int(m.group(1))
        out.append((ep, i, line))
    return out


def run(text):
    rows = index_lines(text)
    hard, soft, notouch = [], [], []
    for code, level, pat, why, fix in RULES:
        rx = re.compile(pat)
        for ep, ln, line in rows:
            m = rx.search(line)
            if m:
                hard.append({"code": code, "level": level, "ep": ep, "line": ln,
                             "hit": m.group(0), "why": why, "fix": fix,
                             "text": line.strip()[:80]})
    for code, pat, why, fix in SOFT:
        rx = re.compile(pat)
        for ep, ln, line in rows:
            m = rx.search(line)
            if m:
                soft.append({"code": code, "ep": ep, "line": ln, "hit": m.group(0),
                             "why": why, "fix": fix, "text": line.strip()[:80]})
    for pat, why in NO_TOUCH:
        rx = re.compile(pat)
        for ep, ln, line in rows:
            m = rx.search(line)
            if m:
                notouch.append({"ep": ep, "line": ln, "hit": m.group(0), "why": why})
    return hard, soft, notouch


def report(path, hard, soft, notouch, nfiles):
    L = []
    L.append(u"# scan_review_risk \u00b7 \u8fc7\u5ba1\u98ce\u9669\u6e05\u5355\uff08\u89c6\u9891\u53f7\u5bbd\u7ebf \u00b7 \u53ea\u63d0\u793a\u4e0d\u6539\u6587\u4ef6\uff09")
    L.append(u"")
    L.append(u"- \u8303\u56f4\uff1a`" + path + u"`\uff08" + str(nfiles) + u" \u4ef6\uff09")
    L.append(u"- \u53e3\u5f84\uff1a**\u6b63\u5219\u547d\u4e2d != FAIL**\uff1b\u672c\u5668**\u9000\u51fa\u7801\u6052 0**\uff0c\u53ea\u51fa\u300c\u98ce\u9669\u6e05\u5355 + \u6539\u5199\u6cd5\u5efa\u8bae\u300d")
    L.append(u"- \u4e09\u5c42\uff1a\u5fc5\u6539 " + str(len([x for x in hard if x["level"] == u"\u5fc5\u6539"]))
             + u" \u00b7 \u5efa\u8bae\u6539 " + str(len([x for x in hard if x["level"] != u"\u5fc5\u6539"]))
             + u" \u00b7 \u9700\u4eba\u5de5\u590d\u6838 " + str(len(soft)) + u" \u00b7 \u5de5\u5177\u4e0d\u78b0 " + str(len(notouch)))
    L.append(u"")
    L.append(u"## \u4e00\u3001\u5fc5\u6539\uff08\u6b63\u5219\u53ef\u5224 \u00b7 \u6539\u5199\u6cd5\u53ef\u7559\uff09")
    hits = [x for x in hard if x["level"] == u"\u5fc5\u6539"]
    L += [(u"- **%s** EP%s L%s\u300c%s\u300d \u2014 %s \u2192 %s" % (x["code"], x["ep"] or u"?", x["line"], x["hit"], x["why"], x["fix"])) for x in hits] or [u"- \uff08\u65e0\uff09"]
    L.append(u"")
    L.append(u"## \u4e8c\u3001\u5efa\u8bae\u6539")
    hits = [x for x in hard if x["level"] != u"\u5fc5\u6539"]
    L += [(u"- **%s** EP%s L%s\u300c%s\u300d \u2014 %s \u2192 %s" % (x["code"], x["ep"] or u"?", x["line"], x["hit"], x["why"], x["fix"])) for x in hits] or [u"- \uff08\u65e0\uff09"]
    L.append(u"")
    L.append(u"## \u4e09\u3001\u9700\u4eba\u5de5\u590d\u6838\uff08\u6b63\u5219\u53ea\u63d0\u793a \u00b7 \u5fc5\u987b LLM / \u4eba\u5de5\u5224\uff09")
    L += [(u"- **%s** EP%s L%s\u300c%s\u300d \u2014 %s \u2192 %s" % (x["code"], x["ep"] or u"?", x["line"], x["hit"], x["why"], x["fix"])) for x in soft] or [u"- \uff08\u65e0\uff09"]
    L.append(u"")
    L.append(u"## \u56db\u3001\u5de5\u5177\u4e0d\u78b0\uff08\u5df2\u7531 CH \u95f8\u95e8\u7ba1 \u00b7 \u4ec5\u5217\u793a\uff09")
    L += [(u"- EP%s L%s\u300c%s\u300d \u2014 %s" % (x["ep"] or u"?", x["line"], x["hit"], x["why"])) for x in notouch] or [u"- \uff08\u65e0\uff09"]
    return u"\n".join(L) + u"\n"


def selftest():
    bad = []
    t = (u"\u7b2c1\u96c6\n"
         u"\u9752\u5e02\u516c\u5b89\u5c40\u5c40\u957f\u6765\u4e86\u3002\n"
         u"\u5979\u8bf4\uff1a\u4f60\u600e\u4e48\u4e0d\u8bf4\u8bdd\u3002\n"
         u"\u7b2c2\u96c6\n\u5b69\u5b50\u88ab\u6454\u5728\u5730\u4e0a\u3002\n")
    hard, soft, nt = run(t)
    codes = [x["code"] for x in hard]
    if "RV01" not in codes:
        bad.append("RV01 should hit")
    if not any(x["code"] == "RV08" for x in hard):
        bad.append("RV08 should hit")
    if any(x["ep"] != 1 for x in hard if x["code"] == "RV01"):
        bad.append("RV01 ep index")
    t2 = u"\u7b2c1\u96c6\n\u5979\u628a\u4e0b\u8de4\u78d5\u5934\u90fd\u505a\u4e86\u3002\n"
    h2, s2, nt2 = run(t2)
    if nt2 == []:
        bad.append("NO_TOUCH should hit")
    if h2:
        bad.append("NO_TOUCH must not enter hard")
    if bad:
        sys.stdout.write("selftest FAILED: " + "; ".join(bad) + "\n")
        return 1
    sys.stdout.write("selftest: 5/5 pass\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="scan_review_risk.py -- \u8fc7\u5ba1\u98ce\u9669\u6e05\u5355\uff08\u9000\u51fa\u7801\u6052 0\uff09")
    ap.add_argument("path", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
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
    text, nf = collect(a.path)
    hard, soft, nt = run(text)
    rep = report(a.path, hard, soft, nt, nf)
    if a.out:
        with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(rep)
    if a.json:
        sys.stdout.write(json.dumps({"hard": hard, "soft": soft, "no_touch": nt},
                                    ensure_ascii=False, indent=1) + "\n")
    elif not a.quiet:
        sys.stdout.write(rep)
    return 0


if __name__ == "__main__":
    sys.exit(main())