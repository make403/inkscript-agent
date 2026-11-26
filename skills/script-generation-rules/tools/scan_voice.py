# -*- coding: utf-8 -*-
r"""scan_voice.py -- 语言工艺扫描器（V01-V14 · v1.0 增 V14 省略号收尾率 · 阈值按 111 部实测）
用法：
  python scan_voice.py <剧本文件> [--lexicon <voice-lexicon.md>] [--json]
说明：
  唯一词表源 = references/voice-lexicon.md 的 ```vx 围栏块。
  支持 冷宫型 生成稿 / 通用 .txt/.docx 拆解稿（自动跳过卷首与表格行）。
"""
import io, os, re, sys, json

DEFAULT_LEX = r"C:\Users\EDY\.codex\skills\short-drama-script\references\voice-lexicon.md"

def load_lexicon(path):
    if not os.path.exists(path):
        raise SystemExit("找不到词表：" + path)
    s = io.open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"```vx[ \t]*\r?\n(.*?)\r?\n```", s, re.S)
    if not m:
        raise SystemExit("词表里找不到 ```vx 块：" + path)
    groups = {}
    cur = None
    for raw in m.group(1).splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if ln.startswith("#"):
            cur = ln[1:].strip().split()[0]
            groups[cur] = []
            continue
        if cur is None:
            continue
        for w in re.split(r"[\s、\|,，]+", ln):
            w = w.strip()
            if w:
                groups[cur].append(w)
    return groups

# v1.0（GAP-653）：与 tools/build_voice_corpus.py 的 META_FIELD 对齐 ——
#   旧版漏掉「出场人物 / 主要人物 / 说明 / 结尾钩子 / 原稿没有」，这些行会被当台词计入 V01–V10。
SKIP_PREFIX = ("人物", "主要人物", "出场人物", "人物表", "角色表", "题材", "总集数", "免费集数",
               "每集预估", "剧情简介", "主要场景", "场景", "时间", "地点", "对标剧", "备用名",
               "身份", "外观", "发型方案", "服饰", "标志物", "参考图片", "剧本信息",
               "故事大纲", "分集大纲", "大纲", "人物小传", "标题", "集数", "说明", "备注",
               "结尾钩子", "钩子", "原稿没有")

MIND_WORDS = ["心想", "心里想", "暗自", "不禁", "仿佛", "似乎", "意识到", "察觉到", "内心",
              "感到", "明白过来", "若有所思", "意味深长", "默默地", "她想起", "他想起",
              "她知道", "他知道", "她觉得", "他觉得", "心一沉", "心里一沉"]

_ZH = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}

def zh2int(t):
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

EP_RE = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集[^。，！？\r\n]{0,24}$")
ACT_MARKS = ("\u25b3", "\u25b2", "\u5165")  # △ ▲ (third unused reserve)
SCREEN_PREFIX = ("\u5b57\u5e55",)  # 字幕

def _is_dia(s):
    i = s.find("\uff1a")
    if i < 0:
        i = s.find(":")
    if i <= 0 or i > 22:
        return None
    left = s[:i].strip()
    right = s[i + 1:].strip()
    if not right:
        return None
    if any(ch in left for ch in "\u3002\uff0c\uff01\uff1f\u3001\u201c\u201d"):
        return None
    if left.startswith(SKIP_PREFIX):
        return None
    return right

# v1.0 新增：书面语「子串误报盾」——命中前一字落在盾表内则不计
# 依据：109 部实测中「省得以后」被「得以」误命中；盾表为可维护清单
BOOKISH_SHIELD = {"得以": ("省", "使", "觉", "免")}

def count_bookish(line, words):
    n = 0
    for w in words:
        st = 0
        while True:
            i = line.find(w, st)
            if i < 0:
                break
            if i > 0 and line[i - 1] in BOOKISH_SHIELD.get(w, ()):
                st = i + 1
                continue
            n += 1
            st = i + 1
    return n

def parse(path):
    raw = io.open(path, encoding="utf-8-sig", errors="replace").read()
    lines = raw.splitlines()
    start = 0
    for i, ln in enumerate(lines):
        if EP_RE.match(ln.strip()):
            start = i
            break
    eps = {}
    cur = None
    order = []
    for ln in lines[start:]:
        s = ln.strip().strip("\u3000").strip()
        if not s:
            continue
        m = EP_RE.match(s)
        if m:
            v = zh2int(m.group(1))
            key = str(v if v is not None else len(order) + 1)
            if key not in eps:
                eps[key] = {"dia": [], "act": []}
                order.append(key)
            cur = key
            continue
        if cur is None:
            continue
        if cur is None:
            continue
        if s.startswith("#") or s.startswith(">") or s.startswith("|") or s.startswith("---"):
            continue
        if re.match(r"^\d+\s*[-\u2013\u2014]\s*\d+\s*[\uff1a:]", s):
            continue
        if s.startswith(ACT_MARKS):
            eps[cur]["act"].append(s[1:].strip()); continue
        if s.startswith("\u3010") or s.startswith(SCREEN_PREFIX):
            eps[cur]["act"].append(s); continue
        if s.startswith(SKIP_PREFIX):
            continue
        right = _is_dia(s)
        if right is not None:
            eps[cur]["dia"].append(right); continue
        eps[cur]["act"].append(s)
    if not order:
        order.append("1"); eps["1"] = {"dia": [], "act": []}
        for ln2 in lines:
            s2 = ln2.strip().strip("\u3000").strip()
            if not s2 or EP_RE.match(s2):
                continue
            if s2.startswith(ACT_MARKS):
                eps["1"]["act"].append(s2[1:].strip()); continue
            if s2.startswith("\u3010") or s2.startswith(SCREEN_PREFIX):
                eps["1"]["act"].append(s2); continue
            if s2.startswith(SKIP_PREFIX):
                continue
            r2 = _is_dia(s2)
            if r2 is not None:
                eps["1"]["dia"].append(r2); continue
            eps["1"]["act"].append(s2)
    out = {}
    for k in order:
        out[k] = eps[k]
    return out

# ===== v1.0 新增：V11 对仗句 / V12 自我点题 / V13 高频短语（治「AI 味」）=====
ANTITHESIS_RE = [
    re.compile(r"不是.{1,14}[，,].{0,8}是"),        # X 不是 A，X 是 B
    re.compile(r"与其.{1,14}不如"),                  # 与其…不如…
    re.compile(r"宁可.{1,14}(也|都|绝不)"),          # 宁可…也/都/绝不…
]
SELF_TOPIC_WORDS = ["我错在", "我要我自己的", "这世上", "说到底", "原来我", "才明白", "才是真的", "从来没人"]

def _para_repeat(line):
    """同结构并列 >=3 分句（排比）：>=3 分句且 >=2 分句同 2 字起头"""
    segs = [s for s in re.split(r"[，,、]", line) if len(s) >= 2]
    if len(segs) < 3:
        return False
    heads = {}
    for s in segs:
        heads[s[:2]] = heads.get(s[:2], 0) + 1
    return any(v >= 2 for v in heads.values())

def v11_v12(dia):
    """返回 (V11 对仗句数, V12 自我点题数)"""
    a = b = 0
    for d in dia:
        if any(r.search(d) for r in ANTITHESIS_RE) or _para_repeat(d):
            a += 1
        if any(w in d for w in SELF_TOPIC_WORDS):
            b += 1
    return a, b

def v13_phrase_repeat(eps, nmin=4, nmax=6, need_eps=3, need_cnt=2):
    """同一 4-6 字短语在 >=3 集各出现 >=2 次 的短语清单"""
    per_ep = {}
    for k, v in eps.items():
        c = {}
        for d in v.get("dia", []):
            s = re.sub(r"[^\u4e00-\u9fff]", "", d)
            for n in range(nmin, nmax + 1):
                for i in range(len(s) - n + 1):
                    g = s[i:i + n]
                    c[g] = c.get(g, 0) + 1
        per_ep[k] = c
    agg = {}
    for k, c in per_ep.items():
        for g, n in c.items():
            if n >= need_cnt:
                agg.setdefault(g, []).append(k)
    out = sorted([(g, sorted(es, key=lambda x: int(x))) for g, es in agg.items() if len(es) >= need_eps],
                 key=lambda kv: -len(kv[1]))
    return out

CLAUSE_SPLIT = re.compile(r"[，。！？、；：…—\s]+")

def clause_final_particles(line, particles):
    n = 0
    for cl in CLAUSE_SPLIT.split(line):
        cl = cl.strip()
        if cl and cl[-1] in particles:
            n += 1
    return n

def count_any(line, words):
    n = 0
    for w in words:
        n += line.count(w)
    return n

def metrics(dia, act, lex):
    P = lex.get("particle", [])
    P = [c for w in P for c in w]
    INTJ = lex.get("interjection", [])
    OS = lex.get("oral_strong", [])
    OW = lex.get("oral_weak", [])
    BK = lex.get("bookish", [])
    MS = lex.get("machine_smell", [])
    lens = [len(re.sub(r"[，。！？、；：…—\s]", "", d)) for d in dia]
    n = len(dia) or 1
    part = sum(clause_final_particles(d, P) for d in dia) + sum(count_any(d, INTJ) for d in dia)
    oral = sum(count_any(d, OS + OW) for d in dia)
    mind = sum(1 for a in act if any(w in a for w in MIND_WORDS))
    _v11, _v12 = v11_v12(dia)
    return {
        "dia_lines": len(dia), "act_lines": len(act),
        "V01_avg_len": round(sum(lens) / len(lens), 1) if lens else 0.0,
        "V02_short_le15": round(100.0 * sum(1 for L in lens if L <= 15) / n, 1),
        "V03_long_ge21": round(100.0 * sum(1 for L in lens if L >= 21) / n, 1),
        "V04_q_ratio": round(100.0 * sum(1 for d in dia if "？" in d or "?" in d) / n, 1),
        "V05_excl_ratio": round(100.0 * sum(1 for d in dia if "！" in d or "!" in d) / n, 1),
        "V06_particle_density": round(part / n, 2),
        "V07_oral_density": round(oral / n, 2),
        "V08_act_mind_density": round(mind / (len(act) or 1), 3),
        "V09_bookish_hits": sum(count_bookish(d, BK) for d in dia),
        "V10_machine_hits": sum(count_any(d, MS) for d in dia) + sum(count_any(a, MS) for a in act),
        "V11_antithesis": _v11,
        "V12_self_topic": _v12,
        # v1.0 新增（GAP-601）：V14 省略号收尾率 —— 只算「整行末尾」，句中出现省略号不计
        "V14_ellipsis_tail": round(100.0 * sum(1 for d in dia if d.rstrip().endswith("……") or d.rstrip().endswith("…")) / n, 1),
    }

# ---------------------------------------------------------------- 阈值（v1.0 重标定）
# 依据：corpus/scripts 内 **109 部 · 约 10.6 万条台词行** 实测分位
#   V01 p05 11.8 p95 23.8 ｜ V02 p05 39.0 ｜ V03 p05 15.4 ｜ V04 p05 14.8
#   V05 p05 2.34 ｜ V06 p05 0.254 ｜ V07 p05 0.220 ｜ V08 p95 0.013
#   密度项（每 100 条台词行）：V09 p90 1.33 p95 2.62 max 10.85
#                              V10 p90 0.82 p95 1.02 max 1.49
#                              V11 p50 1.95 p90 3.96 p95 4.58 max 5.91
#                              V12 p90 0.29 p95 0.35 max 0.65
#                              V13 p90 2.79 p95 3.96 max 7.48
#   V14 省略号收尾率（v1.0 新增 · GAP-601）｜110 部 / 107,914 条台词行实测：
#      全剧 p50 2.4 p90 7.7 p95 9.4 max 26.1 ｜ EP1-2 p50 2.6 p90 8.3 p95 12.5 max 41.4
#      合格线取 p95：全剧 <=9.0 ／ EP1-2 <=12.0；红档 = 2 x p95：全剧 >18.0 ／ EP1-2 >24.0
#      口径：台词行「整行末尾」是 ……/… 才计（句中出现不算）；碎句（<=4 字）另由 scan_clarity 提示。
# ⚠ 旧口径（14 部样本 · V09/V11/V12/V13 判据「==0」）已作废 ——
#   实测中 V11 中位数 19 次/部、V09 中位数 4 次/部，「==0」会把真爆款判红。
# 设计：GREEN = 落在实测正常带 ｜ YELLOW = 超出正常带但未到极端 ｜ RED = 极端（p95 之外）
PER_EP = [
    ("V01_avg_len", "台词平均字数", "12-24", lambda v: 12 <= v <= 24),
    ("V02_short_le15", "短句率%", ">=39", lambda v: v >= 39),
    ("V03_long_ge21", "长句率%", ">=15", lambda v: v >= 15),
    ("V04_q_ratio", "问句率%", ">=15", lambda v: v >= 15),
    ("V05_excl_ratio", "感叹句率%", ">=3", lambda v: v >= 3),
    ("V06_particle_density", "语气助词密度(小句)", ">=0.25", lambda v: v >= 0.25),
    ("V07_oral_density", "口头语密度", ">=0.18", lambda v: v >= 0.18),
    ("V08_act_mind_density", "描述行心理密度", "<=0.025", lambda v: v <= 0.025),
]
RED_EP = [("V04_q_ratio", 10.0), ("V05_excl_ratio", 1.0), ("V06_particle_density", 0.20)]
DENS = [
    ("V09_bookish_hits", "书面语密度", 2.6, 5.0),
    ("V10_machine_hits", "机器味密度", 1.0, 2.0),
    ("V11_antithesis", "对仗句密度", 4.6, 9.0),
    ("V12_self_topic", "自我点题密度", 0.35, 0.7),
]
V13_WARN, V13_RED = 4.0, 8.0
V14_WARN, V14_RED = 9.0, 18.0          # 全剧层：省略号收尾率%
V14_EP_WARN, V14_EP_RED = 12.0, 24.0   # EP1-2（交底段）层

def verdict_ep(m):
    """逐集判读：只判 V01-V08（密度项样本太小，只在整稿层判 —— v1.0）"""
    red = (m["V04_q_ratio"] < 5.0) or (m["V05_excl_ratio"] < 1.0) or (m["V06_particle_density"] < 0.10)
    if red:
        return "RED 红"
    return "GREEN 绿" if all(f(m[k]) for k, _n, _lim, f in PER_EP) else "YELLOW 黄"

def dens(v, lines):
    return round(100.0 * v / (lines or 1), 2)

def verdict(m, lines):
    red = any(m[k] < lim for k, lim in RED_EP)
    red = red or any(dens(m[k], lines) > rd for k, _n, _w, rd in DENS)
    red = red or dens(m.get("V13_phrase_repeat", 0), lines) > V13_RED
    red = red or m.get("V14_ellipsis_tail", 0.0) > V14_RED
    if red:
        return "RED 红"
    warn = [k for k, _n, _lim, f in PER_EP if not f(m[k])]
    warn += [k for k, _n, w, _r in DENS if dens(m[k], lines) > w]
    if dens(m.get("V13_phrase_repeat", 0), lines) > V13_WARN:
        warn.append("V13_phrase_repeat")
    if m.get("V14_ellipsis_tail", 0.0) > V14_WARN:
        warn.append("V14_ellipsis_tail")
    return "GREEN 绿" if not warn else "YELLOW 黄"

def selftest():
    sample = "\n".join([
        "第1集", "1-1：日 内 客厅", "人物：甲、乙",
        "\u25b3甲把单据拍在桌上。",
        "甲：这钱是我挣的，凭什么给你？",
        "乙：你、你怎么这样啊！",
        "甲：我记着这一回。",
        "第2集", "2-1：日 内 客厅", "人物：甲、乙",
        "甲：你说话啊！你倒是说啊？",
        "\u25b3乙低下头，没出声。",
        "甲：我收回来了。",
    ])
    p = os.path.join(os.environ.get("TEMP", "."), "_vc_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    lex = load_lexicon(DEFAULT_LEX)
    eps = parse(p)
    assert set(eps.keys()) == {"1", "2"}, "集号解析失败: %r" % list(eps.keys())
    assert len(eps["1"]["dia"]) == 3, "台词解析失败: %r" % eps["1"]["dia"]
    m = metrics(eps["1"]["dia"] + eps["2"]["dia"], eps["1"]["act"] + eps["2"]["act"], lex)
    assert m["V04_q_ratio"] > 0 and m["V05_excl_ratio"] > 0, "问句/感叹统计失败"
    assert dens(m["V09_bookish_hits"], m["dia_lines"]) >= 0, "密度换算失败"
    assert verdict(m, m["dia_lines"]) in ("GREEN \u7eff", "YELLOW \u9ec4", "RED \u7ea2"), "判读失败"
    assert "V14_ellipsis_tail" in m, "V14 \u672a\u8ba1\u7b97"
    _m2 = metrics(["我不说了……", "你别问了。"], [], lex)
    assert _m2["V14_ellipsis_tail"] == 50.0, "V14 \u53e3\u5f84\u9519\uff1a%r" % _m2["V14_ellipsis_tail"]
    os.remove(p)
    print("[selftest] OK  \u96c6\u53f7 1/2 \u8bcd\u53f0 3 \u95ee\u53e5%.1f \u611f\u53f9%.1f \u5224\u8bfb %s" % (
        m["V04_q_ratio"], m["V05_excl_ratio"], verdict(m, m["dia_lines"])))


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    lexp = DEFAULT_LEX
    if "--lexicon" in args:
        i = args.index("--lexicon"); lexp = args[i + 1]; del args[i:i + 2]
    if not args:
        raise SystemExit("用法：python scan_voice.py <剧本文件> [--lexicon x.md] [--json]")
    path = args[0]
    lex = load_lexicon(lexp)
    eps = parse(path)
    if not eps:
        raise SystemExit("没解析到任何集：确认文件里有『第N集』行")
    per = {}
    allpairs = []
    all_dia = []
    all_act = []
    for k in sorted(eps, key=lambda x: int(x)):
        per[k] = metrics(eps[k]["dia"], eps[k]["act"], lex)
        all_dia += eps[k]["dia"]
        all_act += eps[k]["act"]
    overall = metrics(all_dia, all_act, lex)
    v13 = v13_phrase_repeat(eps)
    overall["V13_phrase_repeat"] = len(v13)
    overall["V13_detail"] = [{"phrase": g, "eps": es} for g, es in v13[:20]]
    lines_n = overall["dia_lines"]
    res = {"file": os.path.basename(path), "episodes": len(eps), "per_episode": per, "overall": overall,
           "lines": lines_n, "verdict": verdict(overall, lines_n)}
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1)); return
    print("== scan_voice ==", res["file"], "| 集数", res["episodes"], "| 台词行", overall["dia_lines"], "| 描述行", overall["act_lines"])
    hdr = "%-4s %6s %6s %6s %6s %6s %6s %6s %6s %5s %5s %4s %4s  %s" % ("集", "V01", "V02", "V03", "V04", "V05", "V06", "V07", "V08", "V09", "V10", "V11", "V12", "判读")
    print(hdr); print("-" * len(hdr))
    def row(tag, m):
        print("%-4s %6.1f %6.1f %6.1f %6.1f %6.1f %6.2f %6.2f %6.3f %5d %5d %4d %4d  %s" % (
            tag, m["V01_avg_len"], m["V02_short_le15"], m["V03_long_ge21"], m["V04_q_ratio"],
            m["V05_excl_ratio"], m["V06_particle_density"], m["V07_oral_density"],
            m["V08_act_mind_density"], m["V09_bookish_hits"], m["V10_machine_hits"],
            m.get("V11_antithesis", 0), m.get("V12_self_topic", 0), verdict_ep(m)))
    for k in sorted(per, key=lambda x: int(x)):
        row(k, per[k])
    print("-" * len(hdr))
    row("全", overall)
    print()
    for k, name, lim, f in PER_EP:
        v = overall[k]
        print("  %-6s %-16s 实测 %-8s 正常带 %-8s %s" % (k, name, v, lim, "OK" if f(v) else "**超正常带**"))
    for k, name, warn, rd in DENS:
        d = dens(overall[k], lines_n)
        tag = "OK" if d <= warn else ("**红**" if d > rd else "**超正常带**")
        print("  %-6s %-16s 实测 %-8s 正常带 <=%-6s %s  (每 100 台词行)" % (k, name, d, warn, tag))
    d13 = dens(overall["V13_phrase_repeat"], lines_n)
    print("  %-6s %-16s 实测 %-8s 正常带 <=%-6s %s  (每 100 台词行)" % (
        "V13", "高频短语(>=3集)", d13, V13_WARN, "OK" if d13 <= V13_WARN else "**超正常带**"))
    for it in overall["V13_detail"][:8]:
        print("           · 高频短语 %s  出现集 %s" % (it["phrase"], ",".join(it["eps"][:8])))
    v14 = overall.get("V14_ellipsis_tail", 0.0)
    print("  %-6s %-16s 实测 %-8s 正常带 <=%-6s %s" % (
        "V14", "省略号收尾率%", v14, V14_WARN,
        "OK" if v14 <= V14_WARN else ("**红**" if v14 > V14_RED else "**超正常带**")))
    ep12 = {k: v for k, v in eps.items() if int(k) <= 2}
    if ep12:
        _m12 = metrics([d for k in sorted(ep12, key=int) for d in ep12[k]["dia"]],
                       [a for k in sorted(ep12, key=int) for a in ep12[k]["act"]], lex)
        v14e = _m12.get("V14_ellipsis_tail", 0.0)
        print("  %-6s %-16s 实测 %-8s 正常带 <=%-6s %s  (EP1-2 交底段)" % (
            "V14e", "省略号收尾率%", v14e, V14_EP_WARN,
            "OK" if v14e <= V14_EP_WARN else ("**红**" if v14e > V14_EP_RED else "**超正常带**")))
    print("  判读：", res["verdict"])

if __name__ == "__main__":
    main()
