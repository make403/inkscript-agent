# -*- coding: utf-8 -*-
r"""scan_link.py -- 集间咬合初筛器（CH73 主线单集推进与集间咬合闸 · 只判相邻集）

用法：
  python scan_link.py <剧本文件> [--json] [--selftest]

判据（v1.0 新增 · GAP-631 / GAP-632 · **代理指标 · 非语义判定**）：
  对每一对相邻集 (EP n, EP n+1) 出四项：
    ① 集尾-开场咬合（人物）-- 上集末场「人物：」∩ 本集首场「人物：」是否非空
    ② 集尾-开场咬合（文本）-- 上集最后 3 条实义行 ↔ 本集首场前 4 条实义行 是否共享 ≥1 个二字实词
    ③ 地点（信息项，不判红）-- 上集末场地点 vs 本集首场地点
    ④ 独立集告警（红）-- 本集首场是「新地点 + 全陌生人」（与上一集全无人物 / 文本交集）

判定：
  ① 空 -> 黄　② 0 -> 黄　④ 命中 -> 红；无红且无黄 -> 绿。
  无「人物：」行的场次，① 记 n/a（不判黄），只靠 ②③。

说明：本器只做**代理指标初筛**，不是语义判定；每条命中/未命中都须人工确认后写进自检报告。
（本器容忍 Markdown 标题式集号 `## 第 3 集` 与反引号场头。）
"""
import io, os, re, sys, json

EP_RE   = re.compile(u"^[#>*]{0,6}\\s*第\\s*([0-9一二三四五六七八九十百零两]{1,6})\\s*集\\s*$")
SCENE_RE= re.compile(u"^\\s*(\\d{1,3}\\s*[-\\u2013\\u2014\\uff0d]\\s*\\d{1,2})\\s*(.*)$")
SCENE_TAIL = (u"\u65e5", u"\u591c", u"\u5185", u"\u5916", u"\u6668", u"\u660f", u"\u65e9", u"\u665a")

def scene_head(s):
    """v1.0（GAP-738）：场头判定放宽到「无冒号」形态 `N-M 场地 日/内`。

    旧版正则要求场号后必须紧跟 `：`/`:`；实测本司语料 **160 部中 70 部（44%）** 用无冒号写法，
    旧版场次识别恒为 0 → ① 恒 n/a、③ 恒 False、④ 永不触红（**假绿**）。
    口径与 `build_voice_corpus._is_scene_head` / `scan_scenes` 六型 A 保持一致。
    """
    m = SCENE_RE.match(s or u"")
    if not m:
        return None
    rest = m.group(2)
    if rest.startswith((u"\uff1a", u":")):
        return m
    if len(s) <= 60 and any(c in rest for c in SCENE_TAIL):
        return m
    return None
DIA_RE  = re.compile(u"^([^\\u25b3\\u3010\\uff08\\uff09:：]{1,12})(?:\\uff08[^\\uff09]{0,10}\\uff09)?[：:](.+)$")
_ZH = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}
TIMES = set(u"日 夜 晨 清晨 早 早上 上午 中午 下午 傍晚 黄昏 晚 晚上 日间 夜间 白天 凌晨".split())
INOUT = set(u"内 外 内外".split())
STOP_CHARS = set(u"的了着在是我你他她它们和就都也还又很没不有这那吗呢吧啊么之其个们什怎样并且然后因为所以把被给让对从向到于与及如果可会要能")


def zh2int(t):
    t = (t or "").strip()
    if t.isdigit(): return int(t)
    if not t: return None
    if t == u'十': return 10
    if t.startswith(u'十'): return 10 + _ZH.get(t[1], 0)
    if u'十' in t:
        a, _, b = t.partition(u'十')
        return _ZH.get(a, 0) * 10 + (_ZH.get(b, 0) if b else 0)
    n = 0
    for c in t:
        if c not in _ZH: return None
        n = n * 10 + _ZH[c]
    return n


def is_cjk(ch):
    return u'\u4e00' <= ch <= u'\u9fff'


def bigrams(text):
    t = u"".join(ch for ch in (text or "") if is_cjk(ch))
    out = set()
    for i in range(len(t) - 1):
        a, b = t[i], t[i + 1]
        if a in STOP_CHARS or b in STOP_CHARS: continue
        if a == b: continue
        out.add(a + b)
    return out


def parse_loc(s):
    """v1.0（GAP-738）：先剥场号前缀，再按冒号取余；无冒号形态整段落入地点解析。"""
    t = re.sub(u"^\\s*\\d{1,3}\\s*[-\\u2013\\u2014\\uff0d]\\s*\\d{1,2}", u"", s or u"")
    if u"\uff1a" in t:
        t = t.split(u"\uff1a", 1)[1]
    elif u":" in t:
        t = t.split(u":", 1)[1]
    toks = [x for x in re.split(u"[\\s/\uff0f]+", t.strip()) if x]
    loc = [x for x in toks if x not in TIMES and x not in INOUT]
    return u" ".join(loc).strip()

def load(path):
    eps, cur, scene = {}, None, None
    for raw in io.open(path, encoding="utf-8", errors="ignore"):
        s = raw.rstrip("\n").rstrip("\r").strip().strip("`").strip().strip("*").strip()
        if not s: continue
        m = EP_RE.match(s)
        if m:
            n = zh2int(m.group(1))
            if n is None: continue
            cur, scene = n, None
            eps.setdefault(n, {"scenes": [], "solid": []})
            continue
        if cur is None: continue
        ms = scene_head(s)
        if ms:
            scene = {"sid": ms.group(1).replace(" ", ""), "loc": parse_loc(s),
                     "chars": [], "has_chars": False, "lines": []}
            eps[cur]["scenes"].append(scene)
            continue
        if s.startswith(u"人物：") or s.startswith(u"人物:"):
            if scene is not None:
                scene["chars"] = [c.strip() for c in re.split(u"[、,，/／]+", s[3:]) if c.strip()]
                scene["has_chars"] = True
            continue
        if scene is None:
            scene = {"sid": "", "loc": "", "chars": [], "has_chars": False, "lines": []}
            eps[cur]["scenes"].append(scene)
        kind, who, text = "action", "", s
        if s.startswith(u"△") or s.startswith(u"▲"):
            text = s.lstrip(u"△▲ ").strip()
        else:
            md = DIA_RE.match(s)
            if md:
                who = md.group(1).strip(); text = md.group(2).strip()
                kind = "vo" if who.upper().endswith("VO") else "dialogue"
        item = {"kind": kind, "who": who, "text": text, "raw": s}
        scene["lines"].append(item)
        eps[cur]["solid"].append(item)
    return eps, sorted(eps.keys())


def first_scene(ep):
    return ep["scenes"][0] if ep["scenes"] else None


def last_scene(ep):
    return ep["scenes"][-1] if ep["scenes"] else None


def ep_all_chars(ep):
    out = set()
    for sc in ep["scenes"]:
        out.update(sc["chars"])
    return out


def scan_pair(prev, cur):
    ps, cs = last_scene(prev), first_scene(cur)
    r = {"prev_last_sid": ps["sid"] if ps else "", "cur_first_sid": cs["sid"] if cs else "",
         "prev_last_loc": ps["loc"] if ps else "", "cur_first_loc": cs["loc"] if cs else ""}
    # ① 人物交集
    pc, cc = (set(ps["chars"]) if ps else set()), (set(cs["chars"]) if cs else set())
    if not (ps and ps["has_chars"]) or not (cs and cs["has_chars"]):
        r["c1"] = "n/a"; r["c1_inter"] = []
    else:
        inter = sorted(pc & cc)
        r["c1"] = "OK" if inter else "EMPTY"; r["c1_inter"] = inter
    # ② 文本二字实词交集
    tail = u"".join(x["text"] for x in prev["solid"][-3:])
    head = u"".join(x["text"] for x in (cs["lines"][:4] if cs else []))
    bt, bh = bigrams(tail), bigrams(head)
    shared = sorted(bt & bh)
    r["c2"] = "OK" if shared else "ZERO"; r["c2_shared"] = shared[:8]
    # ③ 地点
    r["c3_same"] = bool(ps and cs and ps["loc"] and ps["loc"] == cs["loc"])
    # ④ 独立集告警
    new_loc = bool(cs and cs["loc"]) and (not ps or not ps["loc"] or ps["loc"] != cs["loc"])
    strangers = bool(cs and cs["has_chars"] and cc) and not (cc & ep_all_chars(prev))
    r["c4"] = bool(new_loc and strangers and r["c2"] == "ZERO")
    return r


def verdict(r):
    if r["c4"]: return u"RED 红"
    if r["c1"] == "EMPTY" or r["c2"] == "ZERO": return u"YELLOW 黄"
    return u"GREEN 绿"


def _write(path, text):
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)


def selftest():
    good = u"\n".join([
        u"第1集", u"1-1：日 外 菜市场", u"人物：沈知夏、摊主",
        u"△沈知夏攥着零钱站在肉摊前。",
        u"沈知夏：大哥，我还差四块。",
        u"△何淑芬从背后走过来。",
        u"△何淑芬一把攥住她的手腕，没松。",
        u"第2集", u"2-1：日 外 菜市场", u"人物：沈知夏、何淑芬",
        u"△何淑芬攥着她的手腕，压低声音。",
        u"何淑芬：这张卡，从今往后归我管。",
    ])
    bad = u"\n".join([
        u"第1集", u"1-1：日 外 医院", u"人物：沈知夏、顾承安",
        u"△顾承安把一沓钱递进缴费窗口。",
        u"顾承安：两千八，先交上。",
        u"第2集", u"2-1：日 内 写字楼会议室", u"人物：王总、赵秘书",
        u"△王总站在落地窗前抽烟。",
        u"王总：这个季度报表，重做。",
    ])
    nocol = u"\n".join([
        u"\u7b2c1\u96c6", u"1-1 \u5a5a\u793c\u5bb4\u4f1a\u5385 \u65e5 \u5185",
        u"\u25b3\u5170\u829d\u7aef\u5750\u51dd\u89c6\uff0c\u5bbe\u5ba2\u6ee1\u5ea7\u3002",
        u"\u5468\u5c7f\uff1a\u5988\uff0c\u6162\u70b9\u3002",
        u"\u7b2c2\u96c6", u"2-1 \u5a5a\u793c\u5bb4\u4f1a\u5385 \u65e5 \u5185",
        u"\u25b3\u5170\u829d\u62cd\u4e86\u62cd\u5468\u5c7f\u7684\u624b\u80cc\u3002",
        u"\u5468\u5c7f\uff1a\u6211\u4e00\u76f4\u90fd\u6709\u5bb6\u3002",
    ])
    d = os.environ.get("TEMP", ".")
    pg = os.path.join(d, "_link_selftest_good.txt")
    pb = os.path.join(d, "_link_selftest_bad.txt")
    _write(pg, good); _write(pb, bad)
    eg, og = load(pg); eb, ob = load(pb)
    assert og == [1, 2], u"集号解析失败：%r" % og
    rg = scan_pair(eg[1], eg[2]); vg = verdict(rg)
    assert vg.startswith(u"GREEN"), u"正例应判绿，实得：%s" % vg
    assert rg["c1"] == "OK" and rg["c2"] == "OK", u"正例 ①② 应命中：%r" % rg
    rb = scan_pair(eb[1], eb[2]); vb = verdict(rb)
    assert vb.startswith(u"RED"), u"反例应判红，实得：%s" % vb
    assert rb["c4"], u"反例应触发 ④ 独立集告警"
    pn = os.path.join(d, "_link_selftest_nocol.txt")
    _write(pn, nocol)
    en, on = load(pn)
    assert on == [1, 2], u"\u65e0\u5192\u53f7\u573a\u5934\uff1a\u96c6\u53f7\u89e3\u6790\u5931\u8d25\uff1a%r" % on
    assert len(en[1]["scenes"]) == 1, u"\u65e0\u5192\u53f7\u573a\u5934\u672a\u8bc6\u522b\uff1ascenes=%d" % len(en[1]["scenes"])
    assert en[1]["scenes"][0]["loc"] == u"\u5a5a\u793c\u5bb4\u4f1a\u5385", u"\u65e0\u5192\u53f7\u573a\u5934\u5730\u70b9\u89e3\u6790\u9519\uff1a%r" % en[1]["scenes"][0]["loc"]
    rn = scan_pair(en[1], en[2]); vn = verdict(rn)
    assert vn.startswith(u"GREEN"), u"\u65e0\u5192\u53f7\u6b63\u4f8b\u5e94\u5224\u7eff\uff1a%s" % vn
    assert rn["c3_same"], u"\u65e0\u5192\u53f7\u6b63\u4f8b \u2462 \u540c\u5730\u70b9\u5e94\u4e3a True"
    os.remove(pn)
    print(u"[selftest] OK \u65e0\u5192\u53f7\u573a\u5934\uff1a\u573a\u6b21 %d \u00b7 \u5730\u70b9 %r \u00b7 %s\uff08\u2462\u540c\u5730\u70b9=%s\uff09" % (
        len(en[1]["scenes"]), en[1]["scenes"][0]["loc"], vn.split(u" ")[0], rn["c3_same"]))
    os.remove(pg); os.remove(pb)
    print(u"[selftest] OK 正例=%s（①%s ②%s ③同地点=%s）｜ 反例=%s（④=%s）" % (
        vg.split(u" ")[0], rg["c1"], rg["c2"], rg["c3_same"], vb.split(u" ")[0], rb["c4"]))
    return 0


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if not args:
        raise SystemExit(u"用法：python scan_link.py <剧本文件> [--json] [--selftest]")
    path = args[0]
    if not os.path.exists(path):
        raise SystemExit(u"找不到文件：" + path)
    eps, order = load(path)
    if len(order) < 2:
        raise SystemExit(u"解析到的集数 <2（需 ≥2 集才能判集间咬合）：%r" % order)
    rows = []
    for a, b in zip(order, order[1:]):
        r = scan_pair(eps[a], eps[b])
        r["pair"] = u"%d->%d" % (a, b); r["verdict"] = verdict(r)
        rows.append(r)
    if as_json:
        print(json.dumps({"file": os.path.basename(path), "episodes": len(order),
                          "pairs": rows}, ensure_ascii=False, indent=1))
        return 0
    n_red = sum(1 for r in rows if r["verdict"].startswith(u"RED"))
    n_yel = sum(1 for r in rows if r["verdict"].startswith(u"YELLOW"))
    n_grn = sum(1 for r in rows if r["verdict"].startswith(u"GREEN"))
    print(u"== scan_link == %s ｜ 集数 %d ｜ 相邻集对 %d ｜ 判据：CH73（集间咬合 · 代理指标 · 非语义判定）" % (
        os.path.basename(path), len(order), len(rows)))
    print(u"  绿 %d ｜ 黄 %d ｜ 红 %d" % (n_grn, n_yel, n_red))
    for r in rows:
        if r["verdict"].startswith(u"GREEN"):
            continue
        tag = u"①人物%s%s" % (r["c1"], (u"(" + u"/".join(r["c1_inter"]) + u")") if r["c1_inter"] else u"")
        print(u"  [%s] EP%s ｜ %s ｜ ②文本%s%s ｜ ③同地点=%s%s" % (
            r["verdict"].split(u" ")[0], r["pair"], tag, r["c2"],
            (u"(" + u"/".join(r["c2_shared"]) + u")") if r["c2_shared"] else u"",
            r["c3_same"], u" ｜ ④独立集告警（新地点+全陌生人）" if r["c4"] else u""))
    print(u"  注：本器只做代理指标初筛，**不是语义判定**；黄/红须人工确认「本集第一场是否接住上一集结尾」后写进自检报告（GAP-631 / GAP-632）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())