#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""synthesize_checkup.py -- 《爆款体检卡》合成器（v1.0 新增 · 仿生迭代 I1 检查点的执行件）

用途：把现成的 12 个扫描器**软加载**跑一遍，合成一张《爆款体检卡》，
      再补 5 个「机器可复算锚点」，让守恒对账（scan_iter_delta）有真基线可依。

软加载纪律（v1.0 新增）：
  · 缺哪个扫描器 -> 该行标 `SKIP（扫描器缺失）`，**不得让体检卡崩**；
  · 需要输入但用户没给 -> 标 `SKIP（未提供输入）`；
  · 正则 / 扫描器**只出风险与提示**，判定归人工与 CH 闸门。

5 个机器可复算锚点（**不许用 LLM 抽**）：
  ① 总集数（数集头）  ② 卡点集号（`tools/card_bounds.py`）  ③ BT 段界（`tools/bt_bounds.py`）
  ④ 三项体量（`tools/scan_words.py --json`）  ⑤ 每集 IT 计数（`tools/scan_intensity.py --json`）

用法：
  python -P -B tools/synthesize_checkup.py --script <剧本文件> [--card <设定卡>] [--outline <分集大纲>]
       [--platform 视频号] [--out <体检卡.md>] [--json] [--quiet]
  python -P -B tools/synthesize_checkup.py --selftest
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
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EP_RX = re.compile(u"(?m)^[#>*`\\-\\s]{0,8}\\s*\u7b2c\\s*([0-9]{1,4})\\s*\u96c6")

SCANNERS = [
    ("scan_words.py",           u"\u5b57\u6570\uff08CH01/02/03/09\uff09",      "script"),
    ("scan_voice.py",           u"\u8bed\u8a00\u5de5\u827a V01\u2013V13\uff08CH35\uff09", "script"),
    ("scan_intensity.py",       u"\u5f3a\u5ea6\u4e0e\u8282\u594f I01\u2013I08\uff08CH36\u2013CH42\uff09", "script"),
    ("scan_opening.py",         u"\u5f00\u7bc7\u7834\u5c40\uff08CH72\uff09",       "script"),
    ("scan_clarity.py",         u"\u5f00\u7bc7\u4ea4\u5e95\uff08CH51/CH57\uff09",  "script"),
    ("scan_link.py",            u"\u4e3b\u7ebf\u5355\u96c6\u63a8\u8fdb\u4e0e\u96c6\u95f4\u54ac\u5408\uff08CH73\uff09", "script"),
    ("scan_payback.py",         u"\u538b\u62bc\u4e0e\u53cd\u5236\uff08CH45\uff09", "script"),
    ("scan_paywall.py",         u"\u5361\u70b9\u6807\u6ce8\uff08\u00a745.37\uff09", "script"),
    ("scan_label.py",           u"\u6807\u7b7e\u53ef\u89c1\u5ea6\uff08CH43/CH44\uff09", "script"),
    ("scan_text_consistency.py", u"\u6587\u5b57\u5448\u73b0\u81ea\u6d3d\uff08CH56\uff09", "script"),
    ("scan_continuity.py",      u"\u8de8\u96c6\u4e8b\u5b9e\u4e0e\u4f0f\u7b14\uff08CH54\uff09", "script"),
    ("scan_outline.py",         u"\u4eba\u7269\u5c0f\u4f20 / \u4e16\u754c\u89c2 / \u5927\u7eb2\uff08CH76\u2013CH78\uff09", "outline"),
]

VERDICT_RX = [
    ("RED", re.compile(u"RED|\\b\u7ea2\u6863\\b|\u5224\u7ea2")),
    ("FAIL", re.compile(u"FAIL|\\u4e0d\u901a\u8fc7")),
    ("WARN", re.compile(u"YELLOW|\u9ec4\u6863|\u8b66\u544a|WARN|\u63d0\u793a")),
    ("PASS", re.compile(u"PASS|\u901a\u8fc7|GREEN|\u7eff\u6863|OK")),
]
CAND_RX = re.compile(u"^(?:结果|判读|结论|VERDICT)\\s*[:：]")


def read_text(p):
    with io.open(p, encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def count_eps(path):
    try:
        return len(EP_RX.findall(read_text(path)))
    except Exception:
        return 0


def anchors(script, platform):
    out = []
    n = count_eps(script)
    out.append((u"\u603b\u96c6\u6570\uff08\u6570\u96c6\u5934\uff09", str(n), u"\u673a\u5668\u53ef\u590d\u7b97"))
    sys.path.insert(0, HERE)
    try:
        import card_bounds
        pts = card_bounds.card_points(n, platform) if n else []
        out.append((u"\u5361\u70b9\u96c6\u53f7\uff08card_bounds\uff09", ",".join(str(x) for x in pts), u"\u673a\u5668\u53ef\u590d\u7b97"))
    except Exception as e:
        out.append((u"\u5361\u70b9\u96c6\u53f7\uff08card_bounds\uff09", u"SKIP\uff08%s\uff09" % e, u"\u673a\u5668\u53ef\u590d\u7b97"))
    try:
        import bt_bounds
        b = bt_bounds.bt_bounds(n) if n >= 12 else []
        out.append((u"BT \u6bb5\u754c\uff08bt_bounds\uff09", ",".join(str(x) for x in b) or u"SKIP\uff08\u96c6\u6570 < 12\uff09", u"\u673a\u5668\u53ef\u590d\u7b97"))
    except Exception as e:
        out.append((u"BT \u6bb5\u754c\uff08bt_bounds\uff09", u"SKIP\uff08%s\uff09" % e, u"\u673a\u5668\u53ef\u590d\u7b97"))
    return out, n


def run_scanner(name, argv_extra, timeout=180):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return {"status": "SKIP", "note": u"SKIP\uff08\u626b\u63cf\u5668\u7f3a\u5931\uff09", "raw": ""}
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [sys.executable, "-P", "-B", p] + argv_extra
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)
    except Exception as e:
        return {"status": "SKIP", "note": u"SKIP\uff08\u8dd1\u4e0d\u8d77\u6765\uff1a%s\uff09" % e, "raw": ""}
    raw = r.stdout.decode("utf-8", "replace")
    cand = ""
    for L in raw.split("\n"):
        t = L.strip()
        if CAND_RX.match(t):
            cand = t
    v = "PASS"
    for tag, rx in VERDICT_RX:
        if rx.search(cand or raw) or rx.search(r.stderr.decode("utf-8", "replace")):
            v = tag
            break
    if v == "PASS" and r.returncode:
        v = "WARN"
    if not raw.strip():
        err = (r.stderr.decode("utf-8", "replace").strip().split("\n") or [""])[0]
        return {"status": "SKIP", "rc": r.returncode, "raw": raw,
                "note": u"SKIP（无 stdout：%s）" % err[:80]}
    return {"status": v, "rc": r.returncode, "raw": raw, "note": ""}


def first_summary(raw):
    for line in raw.split("\n"):
        t = line.strip()
        if CAND_RX.match(t):
            return t[:110]
    keys = ("合计", "总计")
    for line in raw.split("\n"):
        t = line.strip()
        for k in keys:
            if t.startswith(k):
                return t[:110]
    for line in raw.split("\n"):
        t = line.strip()
        if t and not t.startswith("="):
            return t[:110]
    return ""

def main(argv=None):
    ap = argparse.ArgumentParser(description="synthesize_checkup.py -- \u7206\u6b3e\u4f53\u68c0\u5361\u5408\u6210\u5668")
    ap.add_argument("--script")
    ap.add_argument("--card")
    ap.add_argument("--outline")
    ap.add_argument("--platform", default=u"\u89c6\u9891\u53f7")
    ap.add_argument("--out")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.script:
        sys.stderr.write("need --script\n")
        return 2
    if not os.path.exists(a.script):
        sys.stderr.write("not found: %s\n" % a.script)
        return 2

    anch, n = anchors(a.script, a.platform)

    results = []
    for name, label, need in SCANNERS:
        if need == "outline":
            if not (a.card and a.outline and os.path.exists(a.card) and os.path.exists(a.outline)):
                results.append({"name": name, "label": label, "status": "SKIP",
                                "note": u"SKIP\uff08\u672a\u63d0\u4f9b\u8f93\u5165\uff1a\u9700 --card + --outline\uff09", "summary": ""})
                continue
            extra = ["--card", a.card, "--outline", a.outline]
        elif name == "scan_opening.py":
            extra = [a.script, "--ep", "1"]
        else:
            extra = [a.script]
            if name == "scan_label.py" and a.card and os.path.exists(a.card):
                extra += ["--card", a.card]
        r = run_scanner(name, extra)
        r.update({"name": name, "label": label})
        r["summary"] = first_summary(r.get("raw", ""))
        results.append(r)

    # 三项体量（scan_words --json 复算）
    vol = {}
    p = os.path.join(HERE, "scan_words.py")
    if os.path.exists(p):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            r = subprocess.run([sys.executable, "-P", "-B", p, a.script, "--json"],
                               capture_output=True, timeout=180, env=env)
            d = json.loads(r.stdout.decode("utf-8", "replace"))
            eps = d.get("episodes", [])
            if eps:
                vol = {"n": len(eps),
                       "dia": sum(e.get("dia", 0) for e in eps) / float(len(eps)),
                       "desc": sum(e.get("desc", 0) for e in eps) / float(len(eps)),
                       "tot": sum(e.get("tot", 0) for e in eps) / float(len(eps))}
        except Exception:
            vol = {}
    else:
        vol = {}

    # 每集 IT 计数（scan_intensity --json 复算）
    it = {}
    p = os.path.join(HERE, "scan_intensity.py")
    if os.path.exists(p):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        try:
            r = subprocess.run([sys.executable, "-P", "-B", p, a.script, "--json"],
                               capture_output=True, timeout=180, env=env)
            d = json.loads(r.stdout.decode("utf-8", "replace"))
            eps = d.get("episodes", [])
            it = {"n": len(eps), "verdict": d.get("verdict", ""),
                  "red": d.get("red", []), "yellow": d.get("yellow", [])}
        except Exception:
            it = {}

    L = []
    L.append(u"# \u300a\u7206\u6b3e\u4f53\u68c0\u5361\u300b\uff08v1.0 \u00b7 \u4eff\u751f\u8fed\u4ee3 I1 \u68c0\u67e5\u70b9\uff09")
    L.append(u"")
    L.append(u"- \u5267\u672c\uff1a`" + a.script + u"`")
    L.append(u"- \u5e73\u53f0\uff1a" + a.platform + u"\uff08\u8fc7\u5ba1\u8d70\u5bbd\u7ebf \u00b7 \u89c1 `references/platform-review-rules.md`\uff09")
    L.append(u"- \u751f\u6210\u5668\uff1a`tools/synthesize_checkup.py`\uff08\u8f6f\u52a0\u8f7d 12 \u626b\u63cf\u5668 \u00b7 \u7f3a\u4e86\u4e0d\u5d29\uff09")
    L.append(u"")
    L.append(u"## \u4e00\u3001\u673a\u5668\u53ef\u590d\u7b97\u951a\u70b9\uff085 \u9879 \u00b7 **\u4e0d\u8bb8\u7528 LLM \u62bd**\uff09")
    L.append(u"")
    L.append(u"| # | \u951a\u70b9 | \u503c | \u6765\u6e90 |")
    L.append(u"|---|---|---|---|")
    for i, (k, v, src) in enumerate(anch, 1):
        L.append(u"| %d | %s | %s | %s |" % (i, k, v, src))
    if vol:
        L.append(u"| 4 | \u4e09\u9879\u4f53\u91cf\uff08\u96c6\u5747 \u00b7 scan_words --json\uff09 | \u53f0\u8bcd %.0f / \u63cf\u8ff0 %.0f / \u5408\u8ba1 %.0f\uff08%d \u96c6\uff09 | scan_words |"
                 % (vol["dia"], vol["desc"], vol["tot"], vol["n"]))
    else:
        L.append(u"| 4 | \u4e09\u9879\u4f53\u91cf | SKIP\uff08\u672a\u8dd1\u51fa --json\uff09 | scan_words |")
    if it:
        L.append(u"| 5 | \u6bcf\u96c6 IT \u8ba1\u6570\uff08scan_intensity --json\uff09 | %d \u96c6 \u00b7 %s \u00b7 \u7ea2 %d / \u9ec4 %d | scan_intensity |"
                 % (it["n"], it.get("verdict", ""), len(it.get("red", [])), len(it.get("yellow", []))))
    else:
        L.append(u"| 5 | \u6bcf\u96c6 IT \u8ba1\u6570 | SKIP\uff08\u672a\u8dd1\u51fa --json\uff09 | scan_intensity |")
    L.append(u"")
    L.append(u"## \u4e8c\u300112 \u626b\u63cf\u5668\u8f6f\u52a0\u8f7d\u7ed3\u679c")
    L.append(u"")
    L.append(u"| \u626b\u63cf\u5668 | \u7ba1\u4ec0\u4e48 | \u72b6\u6001 | \u6458\u8981 |")
    L.append(u"|---|---|---|---|")
    for r in results:
        st = r["status"] if r["status"] != "SKIP" else r.get("note", "SKIP")
        L.append(u"| `%s` | %s | %s | %s |" % (r["name"], r["label"], st, r.get("summary", "")))
    L.append(u"")
    L.append(u"## \u4e09\u3001\u672a\u673a\u5668\u6821\u9a8c\uff08\u9700 LLM / \u4eba\u5de5 \u00b7 \u62a5\u544a\u91cc\u5fc5\u987b\u5e26\u6b64\u6c34\u5370\uff09")
    L.append(u"")
    for x in (u"\u91d1\u53e5\uff08\u6b63\u6587\u96f6\u6807\u6ce8 \u00b7 \u7531\u81ea\u68c0\u4ece\u6b63\u6587\u8bc6\u522b\uff09",
              u"\u94a9\u5b50 H / \u6865\u6bb5 B / \u7d20\u6750\u70b9 MS\uff08\u4ec5\u5728\u5185\u90e8\u8bbe\u8ba1\u4ef6\uff09",
              u"\u516d\u8f74\u53d6\u503c\uff08EF/NM/TX/CR/ST/END\uff09\u4e0e\u9aa8\u67b6\u514d\u52a8\u767d\u540d\u5355\u5bf9\u8d26\uff08\u8d70 scan_iter_delta\uff09"):
        L.append(u"- " + x + u" \u2014 **\u672a\u673a\u5668\u6821\u9a8c**")
    L.append(u"")
    L.append(u"> \u4e0b\u4e00\u6b65\uff1a\u8fc7 I1 \u68c0\u67e5\u70b9 \u2014\u2014 LLM \u53ea\u51fa\u5efa\u8bae\uff0c**\u9776\u4f4d\u4f18\u5148\u7ea7\u5fc5\u987b\u7528\u6237\u786e\u8ba4\u540e\u624d\u52a8\u7b14**\u3002")

    rep = u"\n".join(L) + u"\n"
    if a.out:
        with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(rep)
    if a.json:
        sys.stdout.write(json.dumps({"anchors": anch, "volume": vol, "intensity": it,
                                     "scanners": [{"name": r["name"], "status": r["status"],
                                                   "note": r.get("note", ""), "summary": r.get("summary", "")}
                                                  for r in results]},
                                    ensure_ascii=False, indent=1) + "\n")
    elif not a.quiet:
        sys.stdout.write(rep)
    return 0


def selftest():
    bad = []
    if len(EP_RX.findall(u"第1集\n第2集\n## 第3集\n")) != 3:
        bad.append("count_eps")
    a, n = anchors(os.path.join(ROOT, "templates", "episode-example.md"), u"\u89c6\u9891\u53f7")
    if n < 1:
        bad.append("anchors n")
    missing = run_scanner("no_such_scanner_xyz.py", [])
    if missing["status"] != "SKIP" or u"\u626b\u63cf\u5668\u7f3a\u5931" not in missing.get("note", ""):
        bad.append("soft-load SKIP")
    if bad:
        sys.stdout.write("selftest FAILED: " + "; ".join(bad) + "\n")
        return 1
    sys.stdout.write("selftest: 3/3 pass\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())