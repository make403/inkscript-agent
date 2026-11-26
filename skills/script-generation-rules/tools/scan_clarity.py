# -*- coding: utf-8 -*-
r"""scan_clarity.py -- 开篇交底扫描器（CH51 四问 / CH57 交底直给度）
用法：
  python scan_clarity.py <剧本文件> [--free 2] [--json] [--selftest]
判据（v1.0 新增 · GAP-601）：
  CH51：EP1-EP2 内让观众答得出四问 —— ① 人物关系 ② 人物背景 ③ 故事主线 ④ 发展动机
  CH57：四问每一问至少 1 句「说全句」= 去标点 >=12 字 + 含事实的陈述句（非纯疑问）+ 命中该问锚点
阈值依据：12 字 = scan_voice V01 台词平均字数 p05（11.8，111 部实测）
锚点来源：corpus/scripts 110 部 / 107,914 条台词行的高频可截图词 + 常用称谓
说明：本器只做初筛；每条命中须人工确认「单拎出来能不能回答那一问」（口径见 voice-craft.md T13）。
"""
import io, os, re, sys, json

PUNC = u"，。！？、；：“”‘’…—（）《》〈〉 \t\u3000"
EP_RE = re.compile(u"^[#>*]{0,6}\\s*第\\s*([0-9一二三四五六七八九十百零两]{1,6})\\s*集\\s*$")
SCENE_RE = re.compile(u"^(\\d+\\s*[-\\u2013\\u2014]\\s*\\d+)\\s*[：:]\\s*(.*)$")
DIA_RE = re.compile(u"^([^\\u25b3\\u3010\\uff08\\uff09:：]{1,10})(?:\\uff08[^\\uff09]{0,8}\\uff09)?[：:](.+)$")
_ZH = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}

def zh2int(t):
    t = (t or "").strip()
    if t.isdigit():
        return int(t)
    if not t:
        return None
    if t == '十':
        return 10
    if t.startswith('十'):
        return 10 + _ZH.get(t[1], 0)
    if '十' in t:
        a, _, b = t.partition('十')
        return _ZH.get(a, 0) * 10 + (_ZH.get(b, 0) if b else 0)
    n = 0
    for c in t:
        if c not in _ZH:
            return None
        n = n * 10 + _ZH[c]
    return n

# ---- 四问锚点词表（初筛用 · 逐组独立）----
Q1_REL = [u"婆婆", u"公公", u"儿媳", u"媳妇", u"嫂子", u"小姑", u"小叔", u"妯娌", u"丈夫", u"老公",
          u"妻子", u"老婆", u"婆家", u"娘家", u"亲家", u"岳母", u"女婿", u"儿子", u"女儿", u"闺女",
          u"哥哥", u"弟弟", u"姐姐", u"妹妹", u"孙子", u"孙女", u"外孙", u"奶奶", u"爷爷", u"姥姥",
          u"爸", u"妈", u"叔", u"婶", u"姨", u"舅", u"夫妻", u"两口子", u"一家人", u"后妈", u"继母",
          u"养母", u"亲妈", u"嫁", u"结婚"]
Q2_BG = [u"工资卡", u"生活费", u"零花钱", u"退休金", u"养老金", u"公积金", u"工资", u"月薪", u"奖金",
         u"存款", u"欠", u"债", u"借", u"房本", u"房产证", u"房子", u"老宅", u"拆迁", u"退休",
         u"下岗", u"失业", u"裁员", u"辞职", u"裸婚", u"上门", u"入赘", u"二婚", u"离婚", u"丧偶",
         u"住院", u"吃药", u"手术", u"乡下", u"老家", u"外地", u"进城", u"户口", u"当年", u"两年前",
         u"三年前", u"十年前", u"从小", u"出生", u"收养", u"抱错", u"遗产", u"赡养", u"彩礼", u"嫁妆",
         u"每个月", u"一个月", u"两年", u"三年"]
Q3_MAIN = [u"查", u"对账", u"算账", u"账本", u"流水", u"要回来", u"拿回来", u"讨回", u"说清楚",
           u"看清", u"看明白", u"摆到桌上", u"摊开", u"证据", u"真相", u"证明", u"认错", u"道歉",
           u"分家", u"过户", u"签字", u"报案", u"评理", u"记账",
           # v1.0 补：世情 / 后悔流主线常见说法（「让某自己看见 / 给个说法 / 认账」）
           u"自己看见", u"亲眼", u"说法", u"公道", u"认账",
           u"交代", u"明白过来", u"算清楚"]
Q4_MOTIVE = [u"我要", u"我想", u"我不想", u"我不能", u"我就是", u"我只想", u"我必须", u"为了",
             u"不能再", u"总得", u"不能老", u"受不了", u"够了", u"等着",
             u"早晚", u"总有一天", u"留着"]
QUESTIONS = [
    ("Q1", u"人物关系", Q1_REL),
    ("Q2", u"人物背景", Q2_BG),
    ("Q3", u"故事主线", Q3_MAIN),
    ("Q4", u"发展动机", Q4_MOTIVE),
]
MIN_LEN = 12          # >= V01 p05 (11.8)
SHORT_LEN = 4         # 碎句线


def load(path):
    raw = io.open(path, encoding="utf-8-sig", errors="replace").read()
    eps, order, cur, sc = {}, [], None, None
    for ln in raw.splitlines():
        s = ln.strip().strip(u"\u3000").strip()
        if not s:
            continue
        if s.startswith(u"第") or s.startswith(u"#"):        # 卷首四段式不参与交底判定（口径同 CH51）
            m = EP_RE.match(s)
            if m:
                n = zh2int(m.group(1))
                key = str(n if n is not None else len(order) + 1)
                while key in eps:
                    key = str(int(key) + 1)
                eps[key] = {"n": int(key), "lines": []}
                order.append(key); cur = key; sc = None
                continue
            if cur is None or s.startswith(u"#"):
                continue
        if cur is None:
            continue
        m = SCENE_RE.match(s)
        if m:
            sc = m.group(1).replace(" ", "")
            continue
        if s.startswith(u"人物") or s.startswith(u"\u3010"):
            continue
        if s.startswith(u"\u25b3") or s.startswith(u"\u25b2"):
            continue
        d = DIA_RE.match(s)
        if d:
            eps[cur]["lines"].append({"scene": sc, "who": d.group(1).strip(), "text": d.group(2).strip()})
    return eps, order


def bare(s):
    return u"".join(c for c in s if c not in PUNC)


def is_strong(t):
    b = bare(t)
    if len(b) < MIN_LEN:
        return False
    if t.rstrip().endswith((u"？", u"?")):
        return False
    return True


def scan(eps, order, free):
    scope = [k for k in order if int(k) <= free]
    out = []
    for code, name, words in QUESTIONS:
        hits = []
        for k in scope:
            for ln in eps[k]["lines"]:
                if any(w in ln["text"] for w in words):
                    hits.append({"ep": int(k), "scene": ln["scene"], "who": ln["who"],
                                 "text": ln["text"], "len": len(bare(ln["text"])),
                                 "strong": is_strong(ln["text"])})
        strong = [h for h in hits if h["strong"]]
        if not hits:
            state = u"RED 红（零命中）"
        elif not strong:
            state = u"YELLOW 黄（只靠碎句/疑问句承载）"
        else:
            state = u"OK"
        out.append({"code": code, "name": name, "hits": hits, "strong": strong, "state": state})
    return out


def tail_short(eps, order, free):
    scope = [k for k in order if int(k) <= free]
    short, ell = [], []
    for k in scope:
        for ln in eps[k]["lines"]:
            b = bare(ln["text"])
            if len(b) <= SHORT_LEN:
                short.append({"ep": int(k), "scene": ln["scene"], "text": ln["text"]})
            if ln["text"].rstrip().endswith((u"……", u"…")):
                ell.append({"ep": int(k), "scene": ln["scene"], "text": ln["text"]})
    return short, ell


def verdict(items):
    if any(x["state"].startswith(u"RED") for x in items):
        return u"RED 红"
    if any(x["state"].startswith(u"YELLOW") for x in items):
        return u"YELLOW 黄"
    return u"GREEN 绿"


def selftest():
    sample = u"\n".join([
        u"剧名", u"", u"故事大纲", u"  某某某的故事，写在卷首的那一段不算交底。", u"",
        u"正文", u"",
        u"第1集", u"1-1：日 内 客厅", u"人物：甲、乙",
        u"△甲把两百块拍在桌上。",
        u"甲：我是你妈，家里的事我说了算。",
        u"乙：这钱我得记着，等他自己看见的那天。",
        u"第2集", u"2-1：日 内 厨房", u"人物：甲、乙",
        u"甲：你那工资卡在我这儿两年了。",
        u"乙：够。",
    ])
    p = os.path.join(os.environ.get("TEMP", "."), "_cl_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    eps, order = load(p)
    assert len(order) == 2, u"集号解析失败：%r" % order
    items = scan(eps, order, 2)
    d = dict((x["code"], x) for x in items)
    assert any(w in u"".join(h["text"] for h in d["Q2"]["hits"]) for w in [u"工资卡", u"两百块"]) or d["Q2"]["hits"], u"Q2 背景锚点未命中"
    assert d["Q1"]["hits"], u"Q1 关系锚点未命中"
    assert not any(h["ep"] > 2 for x in items for h in x["hits"]), u"免费段外被计入"
    assert verdict(items) in (u"GREEN 绿", u"YELLOW 黄", u"RED 红"), u"判读失败"
    # 卷首不得计入
    assert u"卷首" not in u"".join(h["text"] for x in items for h in x["hits"]), u"卷首文本被计入交底"
    os.remove(p)
    print(u"[selftest] OK  \u96c6\u6570=2 \u56db\u95ee\u5224\u8bfb=%s \u5224\u8bfb=%s" % (
        u"/".join(x["code"] + ":" + x["state"].split()[0] for x in items), verdict(items)))


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return 0
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    free = 2
    if "--free" in args:
        i = args.index("--free"); free = int(args[i + 1]); del args[i:i + 2]
    if not args:
        raise SystemExit(u"用法：python scan_clarity.py <剧本文件> [--free 2] [--json] [--selftest]")
    path = args[0]
    if not os.path.exists(path):
        raise SystemExit(u"找不到文件：" + path)
    eps, order = load(path)
    if not order:
        raise SystemExit(u"没解析到任何集：确认文件里有『第N集』行")
    items = scan(eps, order, free)
    short, ell = tail_short(eps, order, free)
    v = verdict(items)
    dia_n = sum(len(eps[k]["lines"]) for k in order if int(k) <= free)
    if as_json:
        print(json.dumps({"file": os.path.basename(path), "free": free, "dia_lines": dia_n,
                          "questions": items, "short_lines": short, "ellipsis_lines": ell,
                          "verdict": v}, ensure_ascii=False, indent=1))
        return 0
    print(u"== scan_clarity == %s | 免费段 EP1-%d | 台词行 %d | 判据：四问每问 >=1 句「说全句」(>=%d 字陈述句)" % (
        os.path.basename(path), free, dia_n, MIN_LEN))
    for x in items:
        print(u"  %-3s %-6s %-28s 命中 %-3d 强句 %-3d" % (
            x["code"], x["name"], x["state"], len(x["hits"]), len(x["strong"])))
        for h in (x["strong"] or x["hits"])[:4]:
            print(u"        EP%-3d %-6s %s（%d 字）" % (h["ep"], h["scene"] or "-", h["text"][:46], h["len"]))
    print(u"  [提示] 免费段 <=4 字碎句 %d 条 ｜ 省略号收尾 %d 条（纪律见 voice-craft.md T13）" % (len(short), len(ell)))
    for h in short[:6]:
        print(u"        · 碎句 EP%-3d %s" % (h["ep"], h["text"][:36]))
    print(u"  判读：", v)
    print(u"  注：本器只做初筛；每条命中须人工确认「单拎出来能不能回答那一问」，并在报告里写集-场-行。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
