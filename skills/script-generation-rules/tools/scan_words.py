# -*- coding: utf-8 -*-
r"""scan_words.py -- 字数扫描器（v1.0 新增 · v1.0 修订 · CH01 / CH02 / CH03 / CH09 的唯一执行件）

用法：
  python scan_words.py <剧本文件> [--json] [--strict] [--quiet]
  python scan_words.py --selftest

唯一口径（v1.0 · 与 references/formula-library.md §14.1 及 templates/self-check.md「计数口径」一字不差）：
  ① 只数汉字（CJK，U+4E00–U+9FFF）—— 标点 / 空格 / 阿拉伯数字 / 拉丁字母不计。
     换算：含标点 ≈ CJK × 1.16（历史含标点记录按此折算后方可比 · GAP-535）。
  ② 统计前剔除：集标行（第N集）/ 场次头行（N-M：时间 内外 地点）/「人物：」行 /【】标注行
     （仅剔除【金句】【钩子】【桥段】【素材点】【伏笔】【情绪】【强度】等元数据标注；
       【字幕】【特写】【闪回】等正文行按「描述」计）。
  ②-1 集标行容错（v1.0 · GAP-695）：允许 Markdown 装饰前缀 —— `## 第1集` / `**第1集**` / `> 第1集`
     与裸行 `第1集` 等价；**未解析出任何一集时一律判 FAIL（exit 3），不再静默 PASS**。
  ②-2 屏幕字 / 字幕口径（v1.0 · GAP-696）：**屏幕字、字幕、题字、字卡一律按「描述」计** ——
     `【字幕：…】` 形态（既定）＋ `字幕：…` / `（屏幕字幕）…` / `（屏幕字幕）角色名：…` 形态（本版新增识别）。
     ⚠ 形态口径：屏幕字**必须**用 `【…】`（`templates/script-format.md §二` 第八类）；
     用「括注 ＋ 冒号」形态属自创行类（`CH34` 不通过），本器只提示、不给判超限。
  ③ 台词行 = 角色名（情绪）：台词 —— 只数冒号之后的汉字；角色名 / 情绪提示不计。
     **△/▲/【/〔 起首的行一律按「描述」计**（行内含冒号也不例外 · v1.0 · GAP-595，与 scan_voice.py 对齐）。
  ④ 内心独白 / 画外音（`角色OS：` / `角色（画外音）：` / `角色vo：` / （心声）/（OS）/（内心））
     整行单列 os_chars，不计入台词、不计入描述：取数 = 标记之后到行尾的汉字。
     v1.0 · GAP-677：旧正则 `\bvo[:：]` 在中文名后不成立（CJK 与 `v` 之间无词边界），
     会把 `苏秀兰vo：台词` 误计入台词；本版改为「行首标注位」匹配，并补 `角色OS：` 主写法。
     语料 139 部实测：`角色OS：` 2443 行 / `（画外音）` 81 行 / `vo` 1 行。

判定标准（§14.1 (7) 三层级 + (8) 判定语义阶梯 · 四档）：
  ② 单集（1–3 场）：台词 155–290 | 描述 140–345 | 总字 370–570 | 占比 ≥25%
       红线(上)  361 / 472 / 707       绝对值(上) 416 / 563 / 832
       红线(下)  110 /  —  / 300       绝对值(下)  80 /  —  / 235    占比 红线 25% / 绝对 20%
  ① 单场（仅本集 >=2 场）：台词 ≤200(绝对 245) | 描述 ≤260(绝对 325) | 总字 ≤415(绝对 500)
  ③ 单场均衡参考（非红线）：290/n | 345/n | 570/n
  规则 A 1 场集只判 ②层；规则 B 整集上限不随场数放大；规则 C 超绝对值判超限 / 超红线登记放行 /
        偏长偏短区不判；规则 D ①层与 n 无关，n >= 4 生成侧不允许、拆解侧只登记不判。
  方向开关：**描述只判上限**（不设下限）· **占比只判下限**（不设上限）。

输出（七段）：
  ① 逐集 / 逐场：总字 · 台词 · 描述 · 占比 · 场数
  ② ②层（整集）上下限命中
  ③ ①层（单场，仅 n>=2）逐场命中
  ④ 相容校验 ①–④（单场内部 / 单集内部 / 单场≤单集 / 整集≤单集红线 361-472-707）
  ⑤ 告警：2 场集 Σ > 710 时报「Σ 超限」（并附「两级同时满足的写法存在」）
  ⑥ 方向开关实际生效记录
  ⑦ 屏幕字 / 字幕行（按「描述」计）行数 ＋ 形态提示
"""
import io, os, re, sys, json, zipfile

# ---------------------------------------------------------------- 阈值（唯一权威）
T = {
    "dia": dict(lo_abs=80,   lo_red=110, lo=155, hi=290, hi_red=361, hi_abs=416),
    "desc": dict(lo_abs=None, lo_red=None, lo=140, hi=345, hi_red=472, hi_abs=563),   # 只判上限
    "tot": dict(lo_abs=235,  lo_red=300, lo=370, hi=570, hi_red=707, hi_abs=832),
}
SCENE_LIMIT = {"dia": (200, 245), "desc": (260, 325), "tot": (415, 500)}
RATIO = dict(lo_abs=0.20, lo_red=0.25, lo=0.34, hi=0.64)          # 只判下限
EPS = re.compile(r"[\u4e00-\u9fff]")

EP_RE    = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集")
EPCH_RE  = re.compile(r"^\s*EP\s*([0-9]{1,4})\s*$", re.I)
SCN_RE   = re.compile(r"^\s*(\d{1,4})\s*[-－—–]\s*(\d{1,3})\s*[：:]\s*(.*)$")
SCN2_RE  = re.compile(r"^\s*场次\s*[A-Z]?\s*[:：]")
CAST_RE  = re.compile(r"^\s*(人物|角色)\s*[:：]")
# v1.0 · GAP-677：改「行首标注位」匹配 —— 旧写法 `\bvo` 在中文名后不成立（`苏秀兰vo：` 识别不到）。
# 主写法：`角色OS：` / `角色（画外音）：` / `角色vo：` / `（心声）（OS）（内心）`；`△`/`【` 起首的行不算。
OS_RE    = re.compile(r"^\s*[^：:△▲【〔]{0,20}(（\s*(?:心声|OS|画外音|内心)\s*）|(?:OS|VO))\s*[:：]", re.I)
# v1.0 · GAP-696：屏幕字 / 字幕 / 题字行 —— 一律按「描述」计（形态口径见 script-format §二 第八类）
SUB_RE   = re.compile(
    r"^\s*(?:"
    r"[（(]\s*(?:屏幕|画面|时间|地点)?\s*(?:字幕|题字|字卡|字板)[^）)\r\n]{0,12}[）)]"
    r"|(?:屏幕|画面|时间|地点)?\s*(?:字幕|题字|字卡|字板)\s*[：:]"
    r"|[^：:（(【〔\r\n]{1,12}[（(]\s*(?:屏幕|画面|时间|地点)?\s*(?:字幕|题字|字卡|字板)\s*[）)]"
    r")")
META_TAG = ("金句", "钩子", "桥段", "素材点", "伏笔", "情绪", "强度", "标注", "付费卡点", "付费点")
DIA_RE   = re.compile(r"^\s*([^：:\r\n【】]{1,24}?)\s*(（[^）]{0,20}）)?\s*[：:]\s*(.+)$")

def cjk(s): return len(EPS.findall(s or ""))

def read_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        out = []
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        for para in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
            out.append("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", para, re.S)))
        txt = "\n".join(out)
        for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
            txt = txt.replace(a, b)
        return txt
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp936"):
        try:
            return io.open(path, encoding=enc).read()
        except UnicodeDecodeError:
            continue
    return io.open(path, encoding="utf-8", errors="replace").read()

def tier(v, lo_abs, lo_red, lo, hi, hi_red, hi_abs):
    if hi_abs is not None and v > hi_abs: return ("绝对值(上)", "判超限")
    if lo_abs is not None and v < lo_abs: return ("绝对值(下)", "判超限")
    if hi_red is not None and v > hi_red: return ("红线(上)", "登记放行")
    if lo_red is not None and v < lo_red: return ("红线(下)", "登记放行")
    if hi is not None and v > hi:         return ("偏长区", "不判")
    if lo is not None and v < lo:         return ("偏短区", "不判")
    return ("正常带", "合规")

def judge_ep(b):
    r = {}
    for k in ("dia", "desc", "tot"):
        d = T[k]
        if k == "desc":                      # 方向开关：只判上限
            r[k] = tier(b[k], None, None, None, d["hi"], d["hi_red"], d["hi_abs"])
        else:
            r[k] = tier(b[k], d["lo_abs"], d["lo_red"], d["lo"], d["hi"], d["hi_red"], d["hi_abs"])
    ratio = (b["dia"] / b["tot"]) if b["tot"] else 0.0
    r["ratio"] = (tier(ratio, RATIO["lo_abs"], RATIO["lo_red"], RATIO["lo"], None, None, None)[0], "只判下限")
    return r, ratio

def judge_scene(v, key):                     # 方向开关：单场一律只判上限
    hi, hi_abs = SCENE_LIMIT[key]
    return tier(v, None, None, None, hi, None, hi_abs)

def parse(text):
    eps, cur, scn = [], None, None
    def new_ep(eid):
        return dict(ep=eid, scenes=[])
    for raw in text.splitlines():
        ln = raw.rstrip("\r")
        if not ln.strip():
            continue
        if any(t in ln for t in META_TAG) and ("【" in ln or "〔" in ln):
            continue
        m = EP_RE.match(ln) or EPCH_RE.match(ln)
        if m and not SCN_RE.match(ln):
            cur = new_ep(m.group(1)); eps.append(cur); scn = None
            continue
        if cur is None:
            continue
        if SCN_RE.match(ln) or SCN2_RE.match(ln):
            scn = dict(head=ln, dia=0, desc=0, os=0, sub=0, lines=0); cur["scenes"].append(scn)
            continue
        if CAST_RE.match(ln):
            if scn is None:
                scn = dict(head="", dia=0, desc=0, os=0, sub=0, lines=0); cur["scenes"].append(scn)
            scn["desc"] += cjk(ln); continue
        if scn is None:
            scn = dict(head="", dia=0, desc=0, os=0, sub=0, lines=0); cur["scenes"].append(scn)
        if ln.lstrip().startswith(("\u25b3", "\u25b2", "\u3010", "\u3014")):
            scn["desc"] += cjk(ln); scn["lines"] += 1; continue   # v1.0 · GAP-595：△/▲/【/〔 行内含冒号也不得判为台词（对齐 scan_voice.py）
        if SUB_RE.match(ln):                                      # v1.0 · GAP-696：屏幕字 / 字幕行 → 描述
            scn["desc"] += cjk(ln); scn["sub"] += 1; scn["lines"] += 1; continue
        m_os = OS_RE.match(ln)                                    # v1.0 · GAP-677：内心独白 / 画外音整行单列 os_chars
        if m_os:
            scn["os"] += cjk(ln[m_os.end():]); scn["lines"] += 1; continue
        m = DIA_RE.match(ln)
        if m and len(m.group(3).strip()) > 0:
            scn["dia"] += cjk(m.group(3)); scn["lines"] += 1; continue
        scn["desc"] += cjk(ln); scn["lines"] += 1
    return eps

def run(path, quiet=False, strict=False):
    eps = parse(read_text(path))
    report = dict(file=path, episodes=[])
    warn5 = []
    compat = {"c1": [], "c2": [], "c3": [], "c4": []}
    for e in eps:
        n  = len(e["scenes"])
        dia  = sum(s["dia"] for s in e["scenes"])
        desc = sum(s["desc"] for s in e["scenes"])
        os_  = sum(s["os"] for s in e["scenes"])
        sub_ = sum(s["sub"] for s in e["scenes"])
        tot  = dia + desc
        b = dict(dia=dia, desc=desc, tot=tot)
        tj, ratio = judge_ep(b)
        scenes = []
        for s in e["scenes"]:
            st = s["dia"] + s["desc"]
            sd = {"dia": s["dia"], "desc": s["desc"], "tot": st}
            scenes.append(dict(
                head=s["head"], dia=s["dia"], desc=s["desc"], tot=st, os=s["os"], sub=s["sub"], lines=s["lines"],
                j=({k: judge_scene(sd[k], k)[0] for k in ("dia", "desc", "tot")} if n >= 2 else None),
                bal={"dia": round(T["dia"]["hi"] / n), "desc": round(T["desc"]["hi"] / n), "tot": round(T["tot"]["hi"] / n)}))
        # ④ 相容校验
        c1 = (T["dia"]["hi"] + T["desc"]["hi"] >= T["tot"]["hi"])
        c2 = (T["dia"]["hi_abs"] + T["desc"]["hi_abs"] >= T["tot"]["hi_abs"])
        c3 = (SCENE_LIMIT["tot"][0] <= T["tot"]["hi"] and SCENE_LIMIT["dia"][0] <= T["dia"]["hi"]
              and SCENE_LIMIT["desc"][0] <= T["desc"]["hi"])
        c4 = (dia <= T["dia"]["hi_red"] and desc <= T["desc"]["hi_red"] and tot <= T["tot"]["hi_red"])
        compat["c1"].append(c1); compat["c2"].append(c2); compat["c3"].append(c3); compat["c4"].append(c4)
        # ⑤ Σ 超限告警（2 场集）
        if n == 2 and tot > T["tot"]["hi_red"]:
            warn5.append(e["ep"])
        report["episodes"].append(dict(
            ep=e["ep"], n=n, dia=dia, desc=desc, tot=tot, os=os_, sub=sub_, ratio=round(ratio, 3),
            tier=tj, scenes=scenes, sum_ok=c4,
            note=(None if n <= 3 else "n>=4：生成侧不允许；拆解侧只登记不判")))
    report["compat"] = {k: (all(v) if v else None) for k, v in compat.items()}
    report["warn_sum_over"] = warn5
    report["sub_lines"] = sum(x["sub"] for x in report["episodes"])
    fail = [x for x in report["episodes"]
            for k, (lab, act) in x["tier"].items() if act == "判超限"]
    report["parse_ok"] = bool(eps)
    report["ep_count"] = len(eps)
    report["verdict"] = "FAIL" if (fail or not eps) else "PASS"
    if quiet:
        return report
    print("== scan_words.py · 字数扫描（v1.0 · 口径 ＝ 只数汉字）==")
    print("文件：%s   集数：%d" % (path, len(eps)))
    if not eps:
        print("")
        print("[!] 未解析出任何一集 —— 本文件没有识别到集标行。")
        print("    集标行必须单独成行，允许 Markdown 装饰前缀：`第1集` / `## 第1集` / `**第1集**` / `> 第1集`。")
        print("    常见错因：集标写成「第一集。」带句号、「集数：1」、「集次：1」这类自创形式。")
        print("    统计结果为 0，一律判 FAIL（exit 3），不得当 PASS 使用。")
        print("")
    print("")
    print("① 逐集 / 逐场")
    print("  集号 | 场数 | 台词 | 描述 | 总字 | 占比 | ②层判定")
    for x in report["episodes"]:
        lab = " ".join("%s=%s" % (k, x["tier"][k][0]) for k in ("dia", "desc", "tot", "ratio"))
        print("  %-6s | %4d | %4d | %4d | %4d | %.3f | %s" % (x["ep"], x["n"], x["dia"], x["desc"], x["tot"], x["ratio"], lab))
        for s in x["scenes"]:
            if s["j"]:
                print("      └ %-28s 台词 %4d(%s) 描述 %4d(%s) 总 %4d(%s)  [均衡参考 %d/%d/%d]"
                      % (s["head"][:28], s["dia"], s["j"]["dia"], s["desc"], s["j"]["desc"], s["tot"], s["j"]["tot"],
                         s["bal"]["dia"], s["bal"]["desc"], s["bal"]["tot"]))
    print("")
    print("④ 相容校验：①单场内部=%s ②单集内部=%s ③单场≤单集=%s ④整集≤单集红线(361/472/707)=%s"
          % tuple(str(report["compat"][k]) for k in ("c1", "c2", "c3", "c4")))
    print("⑤ 告警（Σ 超单集红线 · 2 场集）：%s" % (("、".join(warn5) + "（非矛盾：两级同时满足的写法存在，如 355+355）") if warn5 else "无"))
    print("⑥ 方向开关：描述＝只判上限 ｜ 占比＝只判下限 ｜ 单场层＝只判上限")
    _sub = report["sub_lines"]
    if _sub:
        _eps = "、".join("第%s集×%d" % (x["ep"], x["sub"]) for x in report["episodes"] if x["sub"])
        print("⑦ 屏幕字 / 字幕行：%d 行（按「描述」计 · %s）" % (_sub, _eps))
        print("    提示：屏幕字一律用 `【字幕：…】` 形态；用「括注 ＋ 冒号」形态属自创行类（CH34 不通过）。本项只提示，不计入超限。")
    else:
        print("⑦ 屏幕字 / 字幕行：无")
    print("")
    if not eps:
        print("结果：FAIL（未解析出任何一集 · 请先修集标行）")
    else:
        print("结果：%s%s" % (report["verdict"], "" if report["verdict"] == "PASS" else "（存在「判超限」项，必须改）"))
    return report

SELFTEST = """第1集
1-1：日 内 老宅堂屋
人物：苏秀兰 陈志远
△苏秀兰把一个铁盒推上桌面。
苏秀兰（平静）：这房子，我住四十年了。
陈志远（不耐烦）：妈，签个字，两分钟的事。
【金句：我就想有口热饭，有个地方坐下。】
1-2：日 外 巷口
人物：苏秀兰 王婶
王婶：上个月你妈托人问我借二十块钱买袜子。
苏秀兰（心声）：街坊记得我，儿子不记得。
苏秀兰OS：这巷子，我走了四十年。
苏秀兰vo：那机器我踩了三十年啊。
△风把晾衣绳吹得直响。
"""

def selftest():
    import tempfile
    fd, p = tempfile.mkstemp(suffix=".txt"); os.close(fd)
    io.open(p, "w", encoding="utf-8").write(SELFTEST)
    r = run(p)
    e = r["episodes"][0]
    assert e["n"] == 2, e["n"]
    assert e["os"] > 0, "OS 未单列"
    # v1.0 · GAP-677：两种主写法（`角色OS：` / `角色vo：`）必须都判为 os_chars，普通台词不得误判
    for probe, want in (("\u82cf\u79c0\u5170OS\uff1a\u8fd9\u5df7\u5b50\u3002", True),
                        ("\u82cf\u79c0\u5170vo\uff1a\u90a3\u673a\u5668\u3002", True),
                        ("\u82cf\u79c0\u5170\uff08\u5fc3\u58f0\uff09\uff1a\u8857\u574a\u8bb0\u5f97\u6211\u3002", True),
                        ("\u9648\u5fd7\u8fdc\uff1a\u5988\uff0c\u8fd9\u4e8b\u513f\u4f60\u522b\u7ba1\u3002", False)):
        got = bool(OS_RE.match(probe))
        assert got == want, ("OS_RE 判定错", probe, got)
    assert e["scenes"][1]["os"] >= 3, e["scenes"][1]["os"]
    assert all(x["scenes"][0]["dia"] > 0 for x in r["episodes"])
    assert r["compat"]["c3"] is True and r["compat"]["c4"] is not None
    os.remove(p)
    print("")
    print("[selftest] OK —— 解析 / 分层 / 判档 / 兼容校验 全部可跑")

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); sys.exit(0)
    if a[0] == "--selftest":
        selftest(); sys.exit(0)
    fp = a[0]
    rep = run(fp, quiet="--json" in a, strict="--strict" in a)
    if "--json" in a:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    if not rep.get("parse_ok", True):
        sys.exit(3)
    sys.exit(0 if rep["verdict"] == "PASS" or "--strict" not in a else 1)
