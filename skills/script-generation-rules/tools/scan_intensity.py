# -*- coding: utf-8 -*-
r"""scan_intensity.py -- 强度与节奏（三强）扫描器 I01-I08
用法：
  python scan_intensity.py <剧本文件> [--lexicon <intensity-craft.md>] [--json] [--selftest]
说明：
  唯一词表源 = references/intensity-craft.md 的 ```vx 围栏块（§七）。
  支持 冷宫型 生成稿 / 通用 .txt 拆解稿（自动跳过卷首与卷首四段式）。
  指标口径见 references/intensity-craft.md §六；基线 = 14 部已播样本 762 集。
"""
import io, os, re, sys, json

DEFAULT_LEX = r"C:\Users\EDY\.codex\skills\short-drama-script\references\intensity-craft.md"


def load_lexicon(path):
    if not os.path.exists(path):
        return {}
    s = io.open(path, encoding="utf-8", errors="replace").read()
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
                groups[cur] += [w for w in re.split(r"[\s\u3001|\uff5c]+", L) if w]
    return groups


NUM = u"0-9\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u767e\u96f6\u3007"
P_EP_LINE = re.compile(u"(?m)^[#>*]{0,6}[\\s\u3000]*\u7b2c\\s*([" + NUM + u"]{1,4})\\s*\u96c6[\\s\u3000]*$")
P_EP = re.compile(u"\u7b2c\\s*([" + NUM + u"]{1,4})\\s*\u96c6")
P_NUM = re.compile(u"(?m)^[\\s\u3000]*(\\d{1,3})\\s*[\u3001.\uff0e]\\s*$")


def split_eps(text):
    # v1.0 · GAP-597：检查点 B2「EP1-EP3 先出」使 1-4 集批次稿成为常规输入，
    #   而旧逻辑只在 >=5 集时才切分，否则把「**卷首 ＋ 全部正文**」当一个段
    #   → I06 平淡段把人物设定行也算进去（实测 p90 虚高 21、卷首占 15 行）。
    for pat, need in ((P_EP_LINE, 5), (P_EP, 5), (P_NUM, 5), (P_EP_LINE, 2), (P_EP, 2)):
        m = list(pat.finditer(text))
        if len(m) >= need:
            return [(m[i].end(), (m[i + 1].start() if i + 1 < len(m) else len(text))) for i in range(len(m))]
    for pat in (P_EP_LINE, P_EP):                      # 单集批次稿：从集头之后算起，卷首一律排除
        m = list(pat.finditer(text))
        if m:
            return [(m[0].end(), len(text))]
    return [(0, len(text))]


def lines_of(ep):
    return [L.strip() for L in ep.split("\n") if L.strip() and not L.strip().startswith("#")]


def scan(text, groups):
    order = [k for k in ("conflict", "emotion", "drama", "turn", "humil") if k in groups]
    segs = split_eps(text)
    rows = []
    for st, en in segs:
        ep = text[st:en]
        ls = lines_of(ep)
        if len(ls) < 3:
            continue
        cnt = dict((k, 0) for k in order)
        run = 0
        maxrun = 0
        for L in ls:
            hit = 0
            for k in order:
                c = sum(L.count(w) for w in groups[k])
                cnt[k] += c
                hit += c
            if hit == 0:
                run += 1
                maxrun = max(maxrun, run)
            else:
                run = 0
        cnt["excl"] = ep.count(u"\uff01")
        cnt["ques"] = ep.count(u"\uff1f")
        cnt["lines"] = len(ls)
        cnt["maxrun"] = maxrun
        cnt["hit"] = cnt.get("conflict", 0) + cnt.get("emotion", 0) + cnt.get("drama", 0) + cnt.get("turn", 0)
        rows.append(cnt)
    n = len(rows)
    if not n:
        return None, []
    agg = {}
    for k in order + ["excl", "ques", "lines", "maxrun", "hit"]:
        agg[k] = sum(r[k] for r in rows) / float(n)
    agg["n"] = n
    agg["bang"] = agg["excl"] + agg["ques"]
    r = sorted(x["maxrun"] for x in rows)
    agg["flat_p90"] = r[int(len(r) * 0.9) - 1] if len(r) > 1 else r[0]
    agg["flat_max"] = r[-1]
    agg["flat_p50"] = r[len(r) // 2]
    low = len([x for x in rows if x["hit"] < 2])
    agg["low_ratio"] = 100.0 * low / n
    return agg, rows


def verdict(a, strong_motive=True):
    red, yellow = [], []
    def chk(name, ok, isred, note):
        if ok:
            return
        (red if isred else yellow).append("%s %s" % (name, note))
    chk("I01", a["conflict"] >= 1.5, False, u"\u51b2\u7a81\u5bc6\u5ea6 %.2f < 1.5" % a["conflict"])
    chk("I02", a["emotion"] >= 0.7, a["emotion"] < 0.4, u"\u60c5\u7eea\u5cf0\u503c\u5bc6\u5ea6 %.2f < 0.7" % a["emotion"])
    chk("I03", a["drama"] >= 0.10, (a["drama"] == 0 and strong_motive),
        u"\u72d7\u8840\u4e8b\u4ef6\u5bc6\u5ea6 %.2f < 0.10" % a["drama"])
    chk("I04", a["turn"] >= 0.45, False, u"\u53cd\u8f6c\u5bc6\u5ea6 %.2f < 0.45" % a["turn"])
    chk("I05", a["bang"] >= 4.5, False, u"\u5f3a\u5ea6\u6807\u70b9\u5bc6\u5ea6 %.2f < 4.5" % a["bang"])
    chk("I06", a["flat_p90"] <= 20, a["flat_p90"] > 34, u"\u5e73\u6de1\u6bb5 p90 %d > 20" % a["flat_p90"])
    chk("I07", a["hit"] >= 3.0, False, u"\u5f3a\u5ea6\u547d\u4e2d\u603b\u6570 %.2f < 3.0" % a["hit"])
    chk("I08", a["low_ratio"] <= 20, a["low_ratio"] > 40, u"\u4f4e\u5f3a\u5ea6\u96c6\u5360\u6bd4 %.1f%% > 20%%" % a["low_ratio"])
    if red:
        return "RED \u7ea2", red, yellow
    if yellow:
        return "YELLOW \u9ec4", red, yellow
    return "GREEN \u7eff", red, yellow


def selftest():
    # ① 短批次（3 集）必须切集，且**卷首不算进正文**（GAP-597）
    sample = u"\n".join([
        u"我妈的房子", u"",
        u"\u4eba\u7269\u8bbe\u5b9a", u"  沈玉英：", u"    \u8eab\u4efd\uff1a\u5973\u4e3b\uff0c\u9000\u4f11\u5973\u5de5", u"",
        u"\u7b2c1\u96c6", u"1-1\uff1a\u65e5 \u5185 \u5ba2\u5385", u"\u4eba\u7269\uff1a\u7532\u3001\u4e59",
        u"\u25b3\u7532\u628a\u5355\u5b50\u63a8\u8fc7\u53bb\u3002", u"\u7532\uff1a\u4f60\u7b7e\u4e0d\u7b7e\uff1f", u"\u4e59\uff1a\u6211\u4e0d\u7b7e\uff01",
        u"\u7b2c2\u96c6", u"2-1\uff1a\u65e5 \u5185 \u5ba2\u5385", u"\u4eba\u7269\uff1a\u7532\u3001\u4e59",
        u"\u7532\uff1a\u4f60\u5230\u5e95\u60f3\u600e\u4e48\u6837\uff1f", u"\u4e59\uff1a\u4f60\u522b\u903c\u6211\uff01",
        u"\u7b2c3\u96c6", u"3-1\uff1a\u591c \u5185 \u5ba2\u5385", u"\u4eba\u7269\uff1a\u7532\u3001\u4e59",
        u"\u4e59\uff1a\u6211\u8d70\uff01",
    ])
    segs = split_eps(sample)
    assert len(segs) == 3, u"3 \u96c6\u77ed\u6279\u6b21\u672a\u5207\u96c6\uff1a%d" % len(segs)
    assert u"\u6c88\u7389\u82f1" not in sample[segs[0][0]:segs[0][1]], u"\u5377\u9996\u672a\u6392\u9664"
    one = u"\n".join([u"\u6211\u5988\u7684\u623f\u5b50", u"\u4eba\u7269\u8bbe\u5b9a",
                    u"\u7b2c1\u96c6", u"1-1\uff1a\u65e5 \u5185", u"\u4eba\u7269\uff1a\u7532",
                    u"\u7532\uff1a\u4f60\u7ed9\u6211\u4e00\u53e5\u8bdd\uff01"])
    s1 = split_eps(one)
    assert len(s1) == 1 and u"\u7b2c1\u96c6" not in one[s1[0][0]:s1[0][1]], u"\u5355\u96c6\u515c\u5e95\u5931\u8d25"
    # ② 聚合计数
    groups = {u"conflict": [u"\u7b7e\u4e0d\u7b7e", u"\u5230\u5e95"], u"emotion": [u"\u522b\u903c\u6211"],
              u"drama": [u"\u4e0d\u7b7e"], u"turn": [u"\u6211\u8d70"], u"humil": []}
    a, rows = scan(sample, groups)
    assert a[u"n"] == 3, u"\u96c6\u6570\u9519"
    assert a[u"conflict"] > 0 and a[u"turn"] > 0, u"\u5206\u7ec4\u8ba1\u6570\u5931\u8d25"
    # ③ 判读映射
    v, red, yel = verdict(dict(conflict=2.0, emotion=1.0, drama=0.2, turn=1.0, bang=6.0,
                               flat_p90=8, hit=5.0, low_ratio=0.0))
    assert v.startswith("GREEN"), v
    v2, red2, _ = verdict(dict(conflict=2.0, emotion=1.0, drama=0.0, turn=1.0, bang=6.0,
                               flat_p90=8, hit=5.0, low_ratio=0.0), strong_motive=True)
    assert v2.startswith("RED"), v2
    print(u"[selftest] OK  \u77ed\u6279\u6b21\u5207\u96c6=3  \u5377\u9996\u5df2\u6392\u9664  \u805a\u5408=\u53ef  \u5224\u8bfb\u6620\u5c04=GREEN/RED")


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return 0
    if not args:
        print(__doc__)
        return 2
    path = args[0]
    lex = DEFAULT_LEX
    js = "--json" in args
    if "--lexicon" in args:
        lex = args[args.index("--lexicon") + 1]
    if not os.path.exists(path):
        print("\u627e\u4e0d\u5230\u6587\u4ef6\uff1a" + path)
        return 2
    groups = load_lexicon(lex)
    if not groups:
        print("\u8bcd\u8868\u4e3a\u7a7a\uff0c\u8bf7\u68c0\u67e5 " + lex)
        return 2
    text = io.open(path, encoding="utf-8", errors="replace").read()
    a, rows = scan(text, groups)
    if not a:
        print("\u672a\u8bc6\u522b\u5230\u4efb\u4f55\u96c6")
        return 2
    v, red, yellow = verdict(a)
    if js:
        print(json.dumps({"verdict": v, "overall": a, "red": red, "yellow": yellow,
                          "episodes": rows}, ensure_ascii=False, indent=1))
        return 0
    print("VERDICT " + v)
    print("OVERALL " + json.dumps(dict((k, round(vv, 3) if isinstance(vv, float) else vv)
                                       for k, vv in a.items()), ensure_ascii=False))
    print("ep  C    E    D    T   hit  flat lines")
    for i, r in enumerate(rows, 1):
        print("%3d %4d %4d %4d %4d %5d %5d %5d" % (i, r["conflict"], r["emotion"], r["drama"], r["turn"],
                                                   r["hit"], r["maxrun"], r["lines"]))
    for x in red:
        print("  RED    " + x)
    for x in yellow:
        print("  YELLOW " + x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
