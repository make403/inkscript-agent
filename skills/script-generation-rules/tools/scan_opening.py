# -*- coding: utf-8 -*-
r"""scan_opening.py -- 开篇破局初筛器（CH72 开篇破局与预判闸 · 只判 EP1）

用法：
  python scan_opening.py <剧本文件> [--ep 1] [--json] [--selftest]

判据（v1.0 新增 · GAP-629 / GAP-630）：
  CH72 四条子项里的三条可初筛：
    ① 常态锚   —— EP1 前 1/3 行内是否出现「她原本的日子 / 她是谁」类表述（关键词代理）
    ② 破局事件 —— EP1 内是否出现「新事件 / 变故」类词（宽表 + 明确变故词收窄表）
    ④ 集尾可拍 —— EP1 最后一条实义行是不是「动作 / 台词」；纯疑问句 + vo 感慨 = 红旗
    ③ 人设可见 —— **不可机器判定**（须人工/自审在设定卡 `ep1_persona_proof` 登记）
    「观众能否预判主角下一步」也**不可机器判定**（`GAP-630`）

说明：本器只做**关键词初筛**，不是语义判定；每条命中/未命中都须人工确认后写进自检报告。
（本器容忍 Markdown 标题式集号 `## 第 3 集` 与反引号场头，比 `scan_clarity.py` 宽。）
"""
import io, os, re, sys, json

PUNC = u"，。！？、；：“”‘’…—（）《》〈〉 \t\u3000"
EP_RE   = re.compile(u"^[#>*]{0,6}\\s*第\\s*([0-9一二三四五六七八九十百零两]{1,6})\\s*集\\s*$")
SCENE_RE= re.compile(u"^\\s*(\\d{1,3}\\s*[-\\u2013\\u2014\\uff0d]\\s*\\d{1,2})\\s*(.*)$")
SCENE_TAIL = (u"\u65e5", u"\u591c", u"\u5185", u"\u5916", u"\u6668", u"\u660f", u"\u65e9", u"\u665a")

def scene_head(s):
    """v1.0（GAP-738）：场头判定放宽到「无冒号」形态 `N-M 场地 日/内`。

    旧版要求场号后紧跟冒号 → 本司语料 44% 无冒号，场次行会被当成实义行灌进 `solid`，
    把场头里的词（如「婚礼」）误判成破局事件。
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
SUB_RE  = re.compile(u"【字幕[：:][^】]*】")
_ZH = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}

# ---- ① 常态锚词（她原本的日子 / 她是谁）----
NORM_WORDS = [u"本来", u"一直", u"平常", u"平时", u"每天", u"天天", u"年年", u"常年", u"往常",
              u"照旧", u"一向", u"从来", u"素来", u"习惯了", u"这两年", u"这些年", u"三年前", u"两年前",
              u"七年前", u"十年前", u"当年", u"从小", u"自从", u"我叫", u"我是", u"我今年", u"我这辈子", u"娶我", u"嫁进"]

# ---- ② 破局事件词（宽表）----
BREAK_WIDE = [u"婚礼", u"订婚", u"离婚", u"退婚", u"分手", u"赶出", u"赶走", u"撵", u"换锁", u"去世", u"死",
              u"葬礼", u"出狱", u"坐牢", u"抓走", u"带走", u"失业", u"下岗", u"裁员", u"辞职", u"开除",
              u"住院", u"晕倒", u"抢救", u"通知书", u"上门", u"闯进", u"找上门", u"抢", u"骗", u"欠",
              u"分家", u"过户", u"签字", u"彩礼", u"认亲", u"抱错", u"亲子鉴定", u"重病", u"绝症",
              u"遗产", u"遗嘱", u"拆迁", u"报警", u"起诉", u"中奖", u"重生", u"穿越", u"捡到", u"救下",
              u"车祸", u"怀孕", u"流产", u"失踪", u"摊牌", u"发现", u"得知", u"宣布", u"收回", u"搬进",
              u"搬走", u"调换", u"冒充", u"顶替", u"还钱", u"要钱", u"逼", u"收走", u"扣"]
# ---- ②b 明确变故词（收窄表 · 单看它就算「一件新事」）----
BREAK_TIGHT = [u"婚礼", u"订婚", u"离婚", u"退婚", u"分手", u"赶出", u"赶走", u"换锁", u"去世", u"葬礼",
               u"出狱", u"坐牢", u"下岗", u"裁员", u"辞职", u"开除", u"住院", u"晕倒", u"抢救", u"通知书",
               u"上门", u"闯进", u"找上门", u"分家", u"过户", u"签字", u"彩礼", u"认亲", u"抱错",
               u"亲子鉴定", u"重病", u"绝症", u"遗产", u"遗嘱", u"拆迁", u"报警", u"起诉", u"中奖",
               u"重生", u"穿越", u"捡到", u"救下", u"车祸", u"怀孕", u"流产", u"失踪", u"摊牌",
               u"宣布", u"收回", u"搬进", u"搬走", u"调换", u"冒充", u"顶替", u"抢走", u"骗走", u"讨债"]
# ---- 元话语 / 不可拍收尾（CH72 ④ 红旗）----
META_WORDS = [u"观众", u"镜头", u"此处", u"本集", u"画面切", u"注：", u"备注"]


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


def bare(s):
    return "".join(ch for ch in (s or "") if ch not in PUNC)


def load(path):
    """返回 {ep_int: [ {kind, who, text, raw, scene} ]}, order"""
    eps, order, cur, scene = {}, [], None, None
    for raw in io.open(path, encoding="utf-8", errors="ignore"):
        ln = raw.rstrip("\n").rstrip("\r").strip().strip("`").strip().strip("*").strip()
        if not ln:
            continue
        m = EP_RE.match(ln)
        if m:
            n = zh2int(m.group(1))
            if n is None:
                continue
            cur = n; scene = None
            eps.setdefault(cur, [])
            if n not in order: order.append(n)
            continue
        if cur is None:
            continue
        ms = scene_head(ln)
        if ms:
            scene = ms.group(1).replace(" ", "")
            eps[cur].append({"kind": "scene", "who": "", "text": "", "raw": ln, "scene": scene})
            continue
        if ln.startswith(u"人物：") or ln.startswith(u"人物:"):
            continue
        if ln.startswith(u"△") or ln.startswith(u"▲"):
            eps[cur].append({"kind": "action", "who": "", "text": ln.lstrip(u"△▲ "), "raw": ln, "scene": scene})
            continue
        md = DIA_RE.match(ln)
        if md:
            who, text = md.group(1).strip(), md.group(2).strip()
            kind = "vo" if who.endswith("vo") or who.endswith("VO") else "dialogue"
            eps[cur].append({"kind": kind, "who": who, "text": text, "raw": ln, "scene": scene})
            continue
        eps[cur].append({"kind": "action", "who": "", "text": ln, "raw": ln, "scene": scene})
    order = [k for k in sorted(eps.keys())]
    return eps, order


def scan_ep1(lines):
    """lines = EP1 的实义行（含 action/dialogue/vo）"""
    solid = [x for x in lines if x["kind"] != "scene" and (x["text"] or "").strip()]
    res = {}
    # ① 常态锚（前 1/3）
    head_n = max(1, len(solid) // 3)
    head = solid[:head_n]
    hit_norm = [(i + 1, x, w) for i, x in enumerate(head) for w in NORM_WORDS if w in x["text"]]
    if not hit_norm:
        hit_norm = [(i + 1, x, w) for i, x in enumerate(solid) for w in NORM_WORDS if w in x["text"]]
    # ② 破局事件
    wide, tight = [], []
    for i, x in enumerate(solid):
        for w in BREAK_WIDE:
            if w in x["text"]:
                wide.append((i + 1, x, w)); break
        for w in BREAK_TIGHT:
            if w in x["text"]:
                tight.append((i + 1, x, w)); break
    # ④ 集尾可拍性
    tail = solid[-1] if solid else None
    tail_problem = None
    if tail is None:
        tail_problem = u"EP1 无可解析实义行"
    else:
        t = tail["text"].rstrip()
        if tail["kind"] == "vo" or tail["who"].upper().endswith("VO"):
            tail_problem = u"集尾用 vo 收尾（CH72④ 不通过）"
        elif t.endswith((u"？", u"?")):
            tail_problem = u"集尾是疑问句（CH72④ 要求落在动作 / 未决选择）"
        elif any(w in t for w in META_WORDS):
            tail_problem = u"集尾是元话语 / 不可拍句"
    # 人名条
    subs = [x for x in lines if SUB_RE.search(x.get("raw") or "")]
    res.update({"solid": solid, "norm": hit_norm, "wide": wide, "tight": tight,
                "tail": tail, "tail_problem": tail_problem, "subs": subs})
    return res


def verdict(r):
    flags = []
    if not r["norm"]: flags.append(u"① 常态锚：未命中")
    if not r["wide"]: flags.append(u"② 破局事件：未命中（宽表）")
    if r["tail_problem"]: flags.append(u"④ " + r["tail_problem"])
    if not flags: return u"GREEN 绿（三子项初筛通过；③④ 仍须人工确认）"
    if len(flags) >= 2: return u"RED 红（" + u"；".join(flags) + u"）"
    return u"YELLOW 黄（" + u"；".join(flags) + u"）"


def selftest():
    sample = u"\n".join([
        u"剧名", u"", u"故事大纲", u"  卷首的东西不算交底。", u"", u"正文", u"",
        u"第1集", u"1-1：日 外 菜市场",
        u"人物：沈知夏、摊主",
        u"△沈知夏【字幕：顾家儿媳：沈知夏】攥着零钱数到最后，还差四块。",
        u"沈知夏：大哥，我还差四块，这肉能再切一半吗？",
        u"△摊主把肉一拍，收摊走人。",
        u"沈知夏：我每天都是这个点来买菜的。",
        u"△小姑子拖着行李箱闯进院里，把一张通知单拍在桌上。",
        u"△沈知夏攥紧那张通知单，转身往婆婆屋走去。",
        u"第2集", u"2-1：日 内 家", u"人物：沈知夏、何淑芬",
        u"何淑芬：工资卡在我这儿。",
    ])
    p = os.path.join(os.environ.get("TEMP", "."), "_op_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    eps, order = load(p)
    assert order == [1, 2], u"集号解析失败：%r" % order
    r = scan_ep1(eps[1])
    assert r["solid"], u"EP1 实义行为空"
    assert r["wide"], u"破局宽表未命中"
    assert r["subs"], u"人名条未识别"
    assert r["tail"] is not None
    nocol = u"\n".join([u"\u7b2c1\u96c6", u"1-1 \u5a5a\u793c\u5bb4\u4f1a\u5385 \u65e5 \u5185", u"\u4eba\u7269\uff1a\u5170\u829d\u3001\u5468\u5c7f",
                        u"\u25b3\u5170\u829d\u7aef\u5750\u51dd\u89c6\u3002", u"\u5468\u5c7f\uff1a\u5988\uff0c\u6162\u70b9\u3002"])
    io.open(p, "w", encoding="utf-8", newline="\n").write(nocol)
    eps3, order3 = load(p)
    assert order3 == [1], u"\u65e0\u5192\u53f7\u573a\u5934\uff1a\u96c6\u53f7\u89e3\u6790\u5931\u8d25\uff1a%r" % order3
    assert eps3[1][0]["kind"] == "scene", u"\u65e0\u5192\u53f7\u573a\u5934\u672a\u8bc6\u522b\u4e3a\u573a\u666f\u884c\uff1a%r" % eps3[1][0]
    v = verdict(r)
    assert v.startswith(u"GREEN") or v.startswith(u"YELLOW") or v.startswith(u"RED"), v
    # 反例：集尾 vo 感慨 + 无破局词
    bad = u"\n".join([u"第1集", u"1-1：日 内 家", u"人物：甲、乙",
                      u"甲：吃饭吧。", u"乙vo：这样的日子，哪一天才是头呢……"])
    io.open(p, "w", encoding="utf-8", newline="\n").write(bad)
    eps2, order2 = load(p)
    r2 = scan_ep1(eps2[1])
    v2 = verdict(r2)
    assert u"RED" in v2, u"反例应判红，实得：%s" % v2
    os.remove(p)
    print(u"[selftest] OK 样例=%s ｜ 反例=%s" % (v.split(u"（")[0], v2.split(u"（")[0]))


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return 0
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    ep = 1
    if "--ep" in args:
        i = args.index("--ep"); ep = int(args[i + 1]); del args[i:i + 2]
    if not args:
        raise SystemExit(u"用法：python scan_opening.py <剧本文件> [--ep 1] [--json] [--selftest]")
    path = args[0]
    if not os.path.exists(path):
        raise SystemExit(u"找不到文件：" + path)
    eps, order = load(path)
    if not order:
        raise SystemExit(u"没解析到任何集：确认文件里有『第N集』行")
    if ep not in eps:
        raise SystemExit(u"文件里没有第 %d 集" % ep)
    r = scan_ep1(eps[ep])
    v = verdict(r)
    if as_json:
        print(json.dumps({"file": os.path.basename(path), "ep": ep,
                          "solid_lines": len(r["solid"]),
                          "norm_hits": [h[2] for h in r["norm"]],
                          "break_wide_hits": [h[2] for h in r["wide"]],
                          "break_tight_hits": [h[2] for h in r["tight"]],
                          "subtitle_tags": len(r["subs"]),
                          "tail": (r["tail"] or {}).get("raw"),
                          "tail_problem": r["tail_problem"],
                          "verdict": v}, ensure_ascii=False, indent=1))
        return 0
    print(u"== scan_opening == %s ｜ EP%d ｜ 实义行 %d ｜ 判据：CH72（只判 EP1 · 关键词初筛）" % (
        os.path.basename(path), ep, len(r["solid"])))
    print(u"  ① 常态锚词命中 %d：%s" % (len(r["norm"]), u" / ".join(sorted(set(h[2] for h in r["norm"]))) or u"（无）"))
    for h in r["norm"][:3]:
        print(u"        行%-4d %s" % (h[0], h[1]["text"][:44]))
    print(u"  ② 破局词命中 宽表 %d ｜ 明确变故词 %d：%s" % (
        len(r["wide"]), len(r["tight"]), u" / ".join(sorted(set(h[2] for h in r["tight"]))) or u"（无）"))
    for h in r["wide"][:4]:
        print(u"        行%-4d %s" % (h[0], h[1]["text"][:44]))
    print(u"  ③ 人设可见：**不可机器判定** —— 须人工填设定卡 `ep1_persona_proof`")
    print(u"  ④ 集尾：%s" % ((r["tail"] or {}).get("raw", u"（无）")[:56]))
    print(u"        %s" % (u"OK 可拍" if not r["tail_problem"] else u"✘ " + r["tail_problem"]))
    print(u"  【字幕】人名条：%d 条（EP1 靠人名条交代身份 = 弱交代，须另用台词/动作说全）" % len(r["subs"]))
    print(u"  判读：", v)
    print(u"  注：本器只做关键词初筛，**不是语义判定**；每条命中须人工确认，并在报告里写集-场-行（GAP-629 / GAP-630）。")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
