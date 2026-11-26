#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""scan_iter_delta.py -- 仿生迭代守恒对账器（v1.0 新增 · CH86 的唯一执行件）

用途：给「原稿 <-> 迭代稿」出一张守恒账。**只报差异，绝不改任何文件。**

用法：
  python -P -B tools/scan_iter_delta.py --base <原稿文件或目录> --iter <迭代稿文件或目录> [选项]
  python -P -B tools/scan_iter_delta.py --selftest

选项：
  --base / --iter               必填 · 剧本正文（.md/.txt；目录则递归取全部 .md/.txt 按名排序）
  --outline-base / --outline-iter  可选 · 分集大纲（资产守恒：H / B / MS 编号多重集）
  --card-base / --card-iter        可选 · 设定卡（轴值守恒：骨架免动白名单）
  --golden-base / --golden-iter    可选 · 金句清单（一行一句）
  --platform  视频号|红果|小程序（默认 视频号）· 用于卡点集号对照
  --tol       爽点积分容差（默认 0.05 = 5%）
  --json / --quiet

代理指标声明（本器不新增任何阈值，它只做「同一算法两边跑、比差值」）：
  * 「本集强度级」= 用 scan_intensity.py 的同一词表派生：
        IT5 <- drama 组命中 | IT4 <- conflict 组物理动作词 | IT3 <- conflict 组其余词
        IT2 <- emotion 组 | IT1 <- 其余
    **这是代理指标 · 非语义判定**；只有同一算法在两侧跑出的差值有意义。
  * 全剧情绪曲线积分 = 逐集「本集强度级」梯形积分；集数不同先归一化成每集均值再比。
  * 判据一律写成 d >= -容差（不是 d >= 0）；IT3+IT4 总量不得下降；
    IT4 计数若下降，须给出「拆分去向」（哪几个 IT3/IT2 承接），登记不判 FAIL。

退出码：0 = 通过（可含 WARN）；1 = 有 FAIL；2 = 参数 / 读文件错误
"""
import argparse

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
import io
import json
import math
import os
import re
import sys

FAIL = []
WARN = []
OKS = []

# ---------------------------------------------------------------- 读文件

CJK = re.compile(u"[\u4e00-\u9fff]")
EP_RX = re.compile(u"(?m)^[#>*`\\-\\s]{0,8}\\s*\u7b2c\\s*([0-9]{1,4})\\s*\u96c6")
SCENE_RX = re.compile(u"(?m)^[#>*`\\-\\s]{0,8}\\s*([0-9]{1,4})\\s*[-\\u2013\\u2014]\\s*([0-9]{1,3})\\s*(?:[:\uff1a]\\s*)?(?=[\u4e00-\u9fff]|$)")
H_RX = re.compile(r"\bH\d{2}\b")
B_RX = re.compile(r"\bB\d{2}\b")
MS_RX = re.compile(r"\bMS\d{2}\b")
AXIS_RX = re.compile(
    r"\b(EF\d{2}|NM\d{1,2}(?:-[A-Z]\d?)?|TX\d+(?:\.\d+)?|TZ\d{1,2}|CR\d{2}|RL\d{2}|ST\d{2}"
    r"|PH\d{2}|P[1-7]|V[1-5]|M[1-5]|BT[1-7])\b")

SKELETON_NOTE = ("\u9aa8\u67b6\u53d8\u66f4\u767b\u8bb0", "\u8fed\u4ee3\u767b\u8bb0",
                 "\u514d\u52a8\u767d\u540d\u5355")


def read_text(p):
    with io.open(p, encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def collect(path):
    """文件 -> 文本；目录 -> 递归 .md/.txt 按相对路径排序拼接。"""
    if os.path.isdir(path):
        hits = []
        for root, _dirs, files in os.walk(path):
            for fn in files:
                if fn.lower().endswith((".md", ".txt")):
                    full = os.path.join(root, fn)
                    hits.append(full)
        hits.sort()
        return "\n".join(read_text(h) for h in hits), hits
    return read_text(path), [path]


# ---------------------------------------------------------------- 结构化

def split_eps(text):
    """-> [(ep_no, body)]；无集标返回 []。"""
    marks = [(m.start(), int(m.group(1))) for m in EP_RX.finditer(text)]
    if not marks:
        return []
    out = []
    for i, (pos, no) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        head_end = text.find("\n", pos)
        body = text[head_end + 1:end] if head_end >= 0 else ""
        out.append((no, body))
    return out


def cjk(s):
    return len(CJK.findall(s))


def scene_count(body):
    return len(set(m.group(0).strip() for m in SCENE_RX.finditer(body)))


def proxy_levels(text, lexicon_path):
    """逐集「本集强度级」（代理指标 · 见文件头声明）。"""
    groups = load_lexicon(lexicon_path)
    phys = set("\u6247 \u63cd \u63a8 \u62fd \u626f \u63ea \u6495 \u6454 \u7838 \u6380 \u62a2 \u593a \u8d76 \u8f70 \u6485 \u7f5a \u638e \u6293 \u8e22 \u8e39 \u6cfc".split())
    drama = set(groups.get("drama", []))
    conflict = set(groups.get("conflict", []))
    emotion = set(groups.get("emotion", []))
    lv = {}
    for no, body in split_eps(text):
        best = 0
        for line in body.split("\n"):
            if not line.strip():
                continue
            g5 = any(w in line for w in drama)
            g4 = any(w in line for w in phys)
            g3 = any(w in line for w in conflict)
            g2 = any(w in line for w in emotion)
            cur = 5 if g5 else (4 if g4 else (3 if g3 else (2 if g2 else 1)))
            if cur > best:
                best = cur
        lv[no] = best
    return lv


def load_lexicon(path):
    """与 scan_intensity.py 同源：只读 references/intensity-craft.md 的 ```vx 围栏块。"""
    if not path or not os.path.exists(path):
        return {}
    s = read_text(path)
    blocks = re.findall(r"```vx\s*\n(.*?)```", s, re.S)
    groups = {}
    for b in blocks:
        cur = None
        for L in b.split("\n"):
            L = L.strip()
            if not L:
                continue
            if L.startswith("#"):
                cur = L.lstrip("#").strip().split()[0]
                groups[cur] = []
            elif cur:
                groups[cur] += [w for w in re.split(u"[\u3000\\s\u3001|\uff5c]+", L) if w]
    return groups


def trapezoid(vals):
    if not vals:
        return 0.0
    if len(vals) == 1:
        return float(vals[0])
    s = 0.0
    for i in range(len(vals) - 1):
        s += (vals[i] + vals[i + 1]) / 2.0
    return s


def tokens(rx, text):
    return sorted(rx.findall(text or ""))


def diff_mset(a, b):
    from collections import Counter
    ca, cb = Counter(a), Counter(b)
    added = sorted((cb - ca).elements())
    removed = sorted((ca - cb).elements())
    return added, removed

# ---------------------------------------------------------------- 对账

def check_axis(card_base, card_iter):
    """骨架免动白名单（轴值 + 结局格 + 主 PH + 主角身份 / 核心关系 / 核心矛盾）。"""
    if not (card_base and card_iter):
        OKS.append("轴值守恒：未提供设定卡 -> SKIP")
        return {"status": "SKIP"}
    tb, ti = read_text(card_base), read_text(card_iter)
    sb, si = set(tokens(AXIS_RX, tb)), set(tokens(AXIS_RX, ti))
    removed = sorted(sb - si)
    added = sorted(si - sb)
    acked = any(k in ti for k in SKELETON_NOTE) or any(k in ti for k in SKELETON_NOTE)
    if removed and not acked:
        FAIL.append(u"\u8f74\u503c\u5b88\u6052 FAIL\uff1a\u9aa8\u67b6\u514d\u52a8\u767d\u540d\u5355\u5b57\u6bb5\u88ab\u6539\u6389\u4e14\u65e0\u767b\u8bb0 -> "
                    + ", ".join(removed) + u"\uff08\u9700\u5728\u8bbe\u5b9a\u5361\u5199\u300c\u9aa8\u67b6\u53d8\u66f4\u767b\u8bb0\u300d\uff09")
    elif removed:
        WARN.append(u"\u8f74\u503c\u5b88\u6052\uff1a\u9aa8\u67b6\u5b57\u6bb5\u53d8\u52a8\u5df2\u767b\u8bb0 -> " + ", ".join(removed))
    else:
        OKS.append(u"\u8f74\u503c\u5b88\u6052\uff1a\u9aa8\u67b6\u514d\u52a8\u767d\u540d\u5355\u65e0\u5220\u9664")
    if added:
        WARN.append(u"\u8f74\u503c\u65b0\u589e\uff08\u4e0d\u5224\u8fdd\u89c4\u00b7\u8bb0\u65b0\u589e\uff09 -> " + ", ".join(added))
    return {"status": "OK" if not removed else ("WARN" if acked else "FAIL"),
            "removed": removed, "added": added, "acked": bool(acked)}


def check_structure(base_text, iter_text):
    be, ie = split_eps(base_text), split_eps(iter_text)
    if not be or not ie:
        FAIL.append(u"\u7ed3\u6784\u5b88\u6052 FAIL\uff1a\u4e24\u4fa7\u5fc5\u987b\u90fd\u80fd\u8bc6\u522b\u51fa\u96c6\u6807\uff08base=%d \u96c6 / iter=%d \u96c6\uff09"
                    % (len(be), len(ie)))
        return {"status": "FAIL", "base_n": len(be), "iter_n": len(ie)}
    bn = [n for n, _ in be]
    inn = [n for n, _ in ie]
    if bn != inn:
        kind = u"\u53d9\u4e8b\u987a\u5e8f\u88ab\u91cd\u6392" if sorted(bn) == sorted(inn) else u"\u96c6\u53f7\u5e8f\u5217\u53d8\u4e86"
        WARN.append(u"\u7ed3\u6784\u5b88\u6052\uff1a%s -> " % kind + ",".join(str(x) for x in inn))
    sc_b = {n: scene_count(b) for n, b in be}
    sc_i = {n: scene_count(b) for n, b in ie}
    if sum(sc_b.values()) == 0 or sum(sc_i.values()) == 0:
        WARN.append(u'结构守恒：场次头识别为 0（基稿 %d · 迭代稿 %d），可能不是「N-M 地点 时/内外」写法 -> 场次项跳过，须人工核'
                    % (sum(sc_b.values()), sum(sc_i.values())))
        return {'status': 'SKIP', 'base_n': len(be), 'iter_n': len(ie)}

    drift = [n for n in sc_b if n in sc_i and sc_b[n] != sc_i[n]]
    if drift:
        WARN.append(u"\u7ed3\u6784\u5b88\u6052\uff1a\u573a\u6b21\u6570\u53d8\u5316 %d \u96c6 -> " % len(drift)
                    + ",".join("EP%d(%d->%d)" % (n, sc_b[n], sc_i[n]) for n in drift[:12]))
    else:
        OKS.append(u"\u7ed3\u6784\u5b88\u6052\uff1a\u9010\u96c6\u573a\u6b21\u6570\u4e00\u81f4")
    return {"status": "OK", "base_n": len(be), "iter_n": len(ie),
            "scene_drift": {str(n): [sc_b[n], sc_i[n]] for n in drift}}


def check_volume(base_text, iter_text):
    be, ie = split_eps(base_text), split_eps(iter_text)
    if not be or not ie:
        return {"status": "SKIP"}
    vb = [cjk(b) for _, b in be]
    vi = [cjk(b) for _, b in ie]
    ab, ai = sum(vb) / float(len(vb)), sum(vi) / float(len(vi))
    d = (ai - ab) / ab if ab else 0.0
    line = u"\u4f53\u91cf\u5b88\u6052\uff1a\u96c6\u5747\u6c49\u5b57 %.0f -> %.0f\uff08%+.1f%%\uff09" % (ab, ai, d * 100)
    if d < -0.10:
        WARN.append(line + u" \u2190 \u4e0b\u964d\u8d85 10%\uff0c\u9700\u5199\u539f\u56e0")
    else:
        OKS.append(line)
    return {"status": "OK", "avg_base": round(ab, 1), "avg_iter": round(ai, 1), "delta": round(d, 4)}


def check_peak(base_text, iter_text, lexicon, tol):
    lb = proxy_levels(base_text, lexicon)
    li = proxy_levels(iter_text, lexicon)
    if not lb or not li:
        return {"status": "SKIP"}
    ab = sum(1 for v in lb.values() if v >= 4) / float(len(lb))
    ai = sum(1 for v in li.values() if v >= 4) / float(len(li))
    ib = len([1 for v in lb.values() if v >= 3])
    ii = len([1 for v in li.values() if v >= 3])
    pb = trapezoid(list(lb.values())) / float(len(lb))
    pi = trapezoid(list(li.values())) / float(len(li))
    d = (pi - pb) / pb if pb else 0.0
    if d < -tol:
        FAIL.append(u"\u723d\u70b9\u5b88\u6052 FAIL\uff1a\u60c5\u7eea\u66f2\u7ebf\u79ef\u5206\uff08\u6bcf\u96c6\u5747\u503c\uff09%.2f -> %.2f\uff08%+.1f%%\uff0c\u5bb9\u5dee %.1f%%\uff09"
                    % (pb, pi, d * 100, tol * 100))
    if ii < ib:
        FAIL.append(u"\u723d\u70b9\u5b88\u6052 FAIL\uff1aIT3+IT4 \u603b\u91cf\u4e0b\u964d %d -> %d" % (ib, ii))
    if ai < ab - tol:
        FAIL.append(u"\u723d\u70b9\u5b88\u6052 FAIL\uff1aIT4 \u5360\u6bd4\u4e0b\u964d %.1f%% -> %.1f%%" % (ab * 100, ai * 100))
    elif ai < ab:
        WARN.append(u"\u723d\u70b9\u5b88\u6052\uff1aIT4 \u5360\u6bd4 %+.1f%%\uff08\u5728\u5bb9\u5dee\u5185\uff09\u3002\u82e5 IT4 \u8ba1\u6570\u4e0b\u964d\uff0c\u987b\u5728\u62a5\u544a\u91cc\u5199\u300c\u62c6\u5206\u53bb\u5411\u300d"
                    % ((ai - ab) * 100))
    else:
        OKS.append(u"\u723d\u70b9\u5b88\u6052\uff1a\u79ef\u5206 %.2f -> %.2f\uff08%+.1f%%\uff09\u00b7 IT4 \u5360\u6bd4 %.1f%% -> %.1f%%"
                   % (pb, pi, d * 100, ab * 100, ai * 100))
    return {"status": "OK", "peak_integral_base": round(pb, 3), "peak_integral_iter": round(pi, 3),
            "delta": round(d, 4), "it34_base": ib, "it34_iter": ii,
            "it4_ratio_base": round(ab, 4), "it4_ratio_iter": round(ai, 4)}


def check_assets(ob, oi, gb, gi):
    if not (ob and oi):
        OKS.append(u"\u8d44\u4ea7\u5b88\u6052\uff1a\u672a\u63d0\u4f9b\u5206\u96c6\u5927\u7eb2 -> SKIP")
        assets = {"status": "SKIP"}
    else:
        tb, ti = read_text(ob), read_text(oi)
        assets = {"status": "OK"}
        for name, rx in ((u"\u94a9\u5b50 H", H_RX), (u"\u6865\u6bb5 B", B_RX), (u"\u7d20\u6750\u70b9 MS", MS_RX)):
            a, r = diff_mset(tokens(rx, tb), tokens(rx, ti))
            assets[name] = {"added": a, "removed": r}
            if r:
                WARN.append(u"\u8d44\u4ea7\u5b88\u6052\uff1a%s \u5220\u9664 %d \u6761 -> " % (name, len(r))
                            + ",".join(r[:15]) + u"\uff08\u6bcf\u5220\u4e00\u6761\u987b\u5199\u7406\u7531\uff09")
            if a:
                OKS.append(u"\u8d44\u4ea7\u5b88\u6052\uff1a%s \u65b0\u589e %d \u6761 -> " % (name, len(a)) + ",".join(a[:15]))
    if gb and gi:
        lb = [x.strip() for x in read_text(gb).split("\n") if x.strip()]
        li = [x.strip() for x in read_text(gi).split("\n") if x.strip()]
        a, r = diff_mset(lb, li)
        assets[u"\u91d1\u53e5"] = {"added": a, "removed": r}
        if r:
            WARN.append(u"\u8d44\u4ea7\u5b88\u6052\uff1a\u91d1\u53e5\u5220\u9664 %d \u53e5\uff08\u300c\u5347\u7ea7\u300d\u7b97\u300c\u5220+\u589e\u300d\u4e24\u7b14\u8d26\uff0c\u4e0d\u7b97\u65e0\u7406\u7531\u5220\u9664\u9700\u5199\u7406\u7531\uff09" % len(r))
    else:
        OKS.append(u"\u8d44\u4ea7\u5b88\u6052\uff1a\u672a\u63d0\u4f9b\u91d1\u53e5\u6e05\u5355 -> \u91d1\u53e5\u9879 SKIP")
    return assets


def episode_ledger(base_text, iter_text):
    be = dict(split_eps(base_text))
    ie = dict(split_eps(iter_text))
    same = mod = new = gone = 0
    for n, body in ie.items():
        if n not in be:
            new += 1
        elif be[n] == body:
            same += 1
        else:
            mod += 1
    for n in be:
        if n not in ie:
            gone += 1
    return same, new, mod, gone

# ---------------------------------------------------------------- 主流程

def here_tools():
    return os.path.dirname(os.path.abspath(__file__))


def card_points(n, platform):
    sys.path.insert(0, here_tools())
    try:
        import card_bounds
    except Exception:
        return None, None
    try:
        return card_bounds.card_points(n, platform), card_bounds.PLATFORMS
    except Exception:
        return None, None


DEFAULT_LEX = os.path.join(os.path.dirname(here_tools()),
                           "references", "intensity-craft.md")


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True,
                                 description="scan_iter_delta.py -- 仿生迭代守恒对账器（只报差异）")
    ap.add_argument("--base")
    ap.add_argument("--iter")
    ap.add_argument("--outline-base")
    ap.add_argument("--outline-iter")
    ap.add_argument("--card-base")
    ap.add_argument("--card-iter")
    ap.add_argument("--golden-base")
    ap.add_argument("--golden-iter")
    ap.add_argument("--platform", default=u"\u89c6\u9891\u53f7")
    ap.add_argument("--tol", type=float, default=0.05)
    ap.add_argument("--lexicon", default=DEFAULT_LEX)
    ap.add_argument("--json", action="store_true")
    ap.add_argument('--out')
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()
    if not (a.base and a.iter):
        sys.stderr.write("need --base and --iter\n")
        return 2
    for p in (a.base, a.iter):
        if not os.path.exists(p):
            sys.stderr.write("not found: %s\n" % p)
            return 2

    base_text, _ = collect(a.base)
    iter_text, _ = collect(a.iter)

    res = {}
    res["structure"] = check_structure(base_text, iter_text)
    res["volume"] = check_volume(base_text, iter_text)
    res["peak"] = check_peak(base_text, iter_text, a.lexicon, a.tol)
    res["assets"] = check_assets(a.outline_base, a.outline_iter, a.golden_base, a.golden_iter)
    res["axis"] = check_axis(a.card_base, a.card_iter)

    same, new, mod, gone = episode_ledger(base_text, iter_text)
    ledger = u"\u672a\u52a8 %d \u00b7 \u65b0\u589e %d \u00b7 \u4fee\u6539 %d \u00b7 \u5220\u9664 %d" % (same, new, mod, gone)
    if gone:
        WARN.append(u"\u96c6\u6570\u9501\u5b9a\uff1a\u8fed\u4ee3\u7a3f\u6bd4\u539f\u7a3f\u5c11 %d \u96c6\uff08\u6052\u9762\u4e3a\u8be5\u5267\u5b9a\u7a3f\u96c6\u6570\uff09" % gone)
    if new:
        WARN.append(u"\u96c6\u6570\u9501\u5b9a\uff1a\u8fed\u4ee3\u7a3f\u6bd4\u539f\u7a3f\u591a %d \u96c6" % new)

    nbase = len(split_eps(base_text))
    units, _ = card_points(nbase, a.platform) if nbase else (None, None)
    res["cards"] = {"n": nbase, "platform": a.platform, "points": units}

    report_lines = []
    report_lines.append(u"# scan_iter_delta \u00b7 \u4eff\u751f\u8fed\u4ee3\u5b88\u6052\u5bf9\u8d26\uff08\u53ea\u62a5\u5dee\u5f02 \u00b7 \u4e0d\u6539\u6587\u4ef6\uff09")
    report_lines.append(u"")
    report_lines.append(u"- \u5bf9\u8d26\u8d26\u76ee\uff1a**" + ledger + u"**")
    if units:
        report_lines.append(u"- \u539f\u7a3f\u96c6\u6570 %d \u00b7 \u5e73\u53f0 %s \u00b7 \u5361\u70b9\u96c6\u53f7 %s\uff08\u8fed\u4ee3\u4e0d\u5f97\u6539\u7b97\u5361\u6bb5\u53e3\u5f84\uff09"
                            % (nbase, a.platform, ",".join(str(x) for x in units)))
    report_lines.append(u"")
    report_lines.append(u"## FAIL\uff08%d\uff09" % len(FAIL))
    report_lines += [(u"- " + x) for x in FAIL] or [u"- \uff08\u65e0\uff09"]
    report_lines.append(u"")
    report_lines.append(u"## WARN\uff08%d\uff09" % len(WARN))
    report_lines += [(u"- " + x) for x in WARN] or [u"- \uff08\u65e0\uff09"]
    report_lines.append(u"")
    report_lines.append(u"## OK\uff08%d\uff09" % len(OKS))
    report_lines += [(u"- " + x) for x in OKS] or [u"- \uff08\u65e0\uff09"]

    rep = "\n".join(report_lines) + "\n"
    if a.out:
        with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(rep)
    if a.json:
        out = {"ledger": {"unchanged": same, "added": new, "modified": mod, "deleted": gone},
               "cards": res["cards"], "structure": res["structure"], "volume": res["volume"],
               "peak": res["peak"], "axis": res["axis"],
               "fail": FAIL, "warn": WARN, "ok": OKS}
        sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    elif not a.quiet:
        sys.stdout.write("\n".join(report_lines) + "\n")

    return 1 if FAIL else 0


def selftest():
    """--selftest：用内联样本断言六条不变式。"""
    global FAIL, WARN, OKS
    ok = 0
    bad = []

    def chk(name, cond):
        nonlocal_ok[0] += 1
        if not cond:
            bad.append(name)

    nonlocal_ok = [0]
    ep = u"\u7b2c%d\u96c6\n1-1\uff1a\u65e5 \u5185 \u5bb6\n\u4eba\u7269\uff1a\u5c0f\u738b\n\u5c0f\u738b\uff1a\u4f60\u5403\u4e86\u5417\u3002\n\u4f60\u522b\u5435\uff01\n"
    t1 = (ep % 1) + (ep % 2) + (ep % 3)
    t2 = (ep % 1) + (ep % 2) + (ep % 3)
    chk("split 3 eps", len(split_eps(t1)) == 3)
    s, n, m, g = episode_ledger(t1, t2)
    chk("ledger all same", (s, n, m, g) == (3, 0, 0, 0))
    t3 = (ep % 1) + (ep % 2) + (ep % 3) + (ep % 4)
    s, n, m, g = episode_ledger(t1, t3)
    chk("ledger +1 new", (s, n, m, g) == (3, 1, 0, 0))
    chk("md ep head tolerated", len(split_eps(u"## \u7b2c1\u96c6\n\u5c0f\u738b\uff1a\u4f60\u597d\u3002\n**\u7b2c2\u96c6**\n\u5c0f\u738b\uff1a\u4f60\u597d\u3002\n")) == 2)
    chk("axis token extract", set(tokens(AXIS_RX, u"EF04 \u00d7 NM02 \u00b7 TX2.1 \u00b7 CR03 \u00b7 P1\u00d7V3")) >= {"EF04", "NM02", "TX2.1", "CR03", "P1", "V3"})
    chk("trapezoid", abs(trapezoid([1, 3]) - 2.0) < 1e-9)
    chk("mset diff", diff_mset(["H01", "H02"], ["H02", "H03"]) == (["H03"], ["H01"]))
    FAIL = []
    WARN = []
    OKS = []
    sys.stdout.write("selftest: %d/%d pass\n" % (len(bad) and (nonlocal_ok[0] - len(bad)) or nonlocal_ok[0], nonlocal_ok[0]))
    if bad:
        sys.stdout.write("FAILED: " + ", ".join(bad) + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())