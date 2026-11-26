# -*- coding: utf-8 -*-
r"""scan_paywall.py -- 卡点标注扫描器（v1.0 新建 · 收口 GAP-381 / §45.37）

【为什么要有它】
来源文档写「本剧零卡点标注」时，**没人分得清**这句话是「真没有」还是「有标注但识别器不认」。
GAP-381 的案例（D-HG-067）就是后者：源文 4 处方括号标注，识别器**一种都不认**，
报表上却与「真零」长得一模一样。本工具把这两件事**物理分开**。

【口径：pay_ep = 收费起点（付费墙开始的那一集）；end_ep = 免费段最后一集 = pay_ep - 1】
三处独立实证（§45.37 规则 6）：
  · T07 卷首自述「一卡卡点：第11集，第12集开始收费」；正文裸标记 卡点 恰在 第十二集 头之前 -> pay_ep=12
  · G04 「【建议付费卡点1】第十一集」后紧跟 11-1 场次 -> pay_ep=11
  · F04 剧卡自述「目标 EP13」；正文【付费卡点】恰在 第十三集 头之前 -> pay_ep=13

【两级口径】
  T1 强标注（**必须能解析**）
     ① 括号标注型  -- 任意括号内含「卡点」，前缀 <=8 字，后缀**只允许数字/圈号**
        （挡住知识文档里的「（付费卡点密集区）」这类图表标签）
     ② 集头后缀型  -- 集头行自带括号标注（「第八集（收费卡点）」「第十集（卡点集）」）
     ③ 破折号包裹型 -- 「——付费卡点——」「——复充卡点——」
     ④ 裸标记型    -- 整行恰为一个卡点标签（「卡点」「备用卡点」「一卡卡点」…）
     ⑤ 卷首声明型  -- 「免费集数：N」/「一卡卡点：第11集，第12集开始收费」/「首充：11」
  T2 弱出现（**只计数、不判错**）
     正文散文里的「卡点」（剧评、知识文档、大纲里的「卡点密集区」「强卡点」）--
     这不是标注，**不得**计入未识别告警。

【定集规则】
  0) 源文**零集头**（HDR 命中 0）-> 该文档没有集级锚点，「卡点」一律降为 T2（GAP-385）
  R1 标记行自身写出「第N集」        -> pay_ep = N（显式优先 · 中文/阿拉伯数字均可）
  R2 下一条非空行是集头              -> pay_ep = 该集号（**前式 · 主口径**）
  R3 当前集号已知                    -> pay_ep = 当前集号 + 1（尾式 · 与 R2 等价）
  R4 都不成立                        -> unparsed（必须登记并扩词表）
  集头后缀型                        -> pay_ep = 该集头集号

【硬纪律 §45.37】
  1) 「零命中」必须可区分于「未识别」-> 本工具**必须**同时给 seen 与 parsed。
  2) 卡点标注 != 平台真实卡点 -> 只产出「提醒候选」，**不得覆盖**平台卡点口径。
  3) 词表可扩展，且**新增写法必须带正例 / 反例各一条**（见 SELFTEST）。
  4) 集号解析一律走 num_zh.cn2int（唯一实现）-- **不得**在本地再写一份。
  5) 批处理读结果前必须校验子进程退出码（防止陈旧 JSON 冒充新结果 · GAP-386）。
  6) 口径变更必须带三处独立实证（见文件头）。

用法：
    python scan_paywall.py <feed_dir | 单个 .clean.txt> [--json out.json] [--only F04] [--quiet]
退出码：0 = 无未解析 T1；1 = 存在 T1 未解析（须登记并扩词表）
"""
import io, os, re, sys, json, glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_epnum import HDR, cn2int        # 集号锚点唯一实现（v1.0 起真引 num_zh）
from num_zh import assert_covers

BR_O = "[（(【〔\\[]"
BR_C = "）)】〕\\]"
DIGS = "0-9A-Za-z\u2460-\u2473 "              # 阿拉伯 · 拉丁 · 圈号①-⑳ · 空格（【推荐卡点 A】）
CN = "一二三四五六七八九十百零"
DASH = "-\u2014\uff0d\u2013"
CARD = "卡点"

RE_BR_CARD = re.compile(BR_O + "[^" + BR_C + "\\n]{0,8}" + CARD + "[" + DIGS + "]{0,2}[" + BR_C + "]")
RE_BR_CARD_LOOSE = re.compile(BR_O + "[^" + BR_C + "\\n]{0,8}" + CARD + "[^" + BR_C + "\\n]{0,6}[" + BR_C + "]")
RE_DASH_CARD = re.compile("[" + DASH + "]{2,}[^" + DASH + "\\n]{0,8}" + CARD + "[^" + DASH + "\\n]{0,2}[" + DASH + "]{2,}")
RE_EP = re.compile("第\\s*([0-9]{1,3}|[" + CN + "]+)\\s*集")
RE_FREE = re.compile("免费集数\\s*[:：]\\s*([0-9]{1,3})")
RE_HEAD_CARD = re.compile("(首充|一卡|二卡|三卡|四卡|五卡|一充|二充|三充|复充|" + CARD + ")[^\\n:：]{0,6}[:：][^\\n]{0,60}")
RE_NUM_SEG = re.compile("第?\\s*([0-9]{1,3}|[" + CN + "]+)\\s*集")
RE_RANGE = re.compile("([0-9]{1,3})\\s*[-–—~～至]\\s*([0-9]{1,3})")   # 大纲区间「（1-10）」
RE_BARE = re.compile(CARD)

BARE_LABEL = set([CARD, "备用" + CARD, "付费" + CARD, "收费" + CARD, CARD + "集",
                  "一卡" + CARD, "二卡" + CARD, "三卡" + CARD, "四卡" + CARD, "五卡" + CARD,
                  "首充" + CARD, "二充" + CARD, "三充" + CARD, "复充" + CARD])

assert_covers(RE_EP.pattern, "scan_paywall.RE_EP")


def _ep_int(tok):
    v = int(tok) if tok.isdigit() else cn2int(tok)
    return v if 0 < v <= 400 else None


def _eps_in(line, rx=None):
    return [v for v in (_ep_int(m.group(1)) for m in (rx or RE_EP).finditer(line)) if v]


def _epnum_of(line):
    m = HDR.match(line.strip())
    return _ep_int(m.group(1)) if m else None


def _resolve(line, nxt, cur, own):
    """定集规则 R1/R2/R3；own = 该行本身是集头（集头后缀型）。"""
    if own:
        return own, "header-suffix"
    ex = _eps_in(line)
    if ex:
        return ex[-1], "explicit"
    if nxt:
        return nxt, "prefix"
    if cur:
        return cur + 1, "tail"
    return None, "no-context"


def scan_text(t):
    ev, t1, t2 = [], 0, 0
    lines = t.split("\n")
    anchored = any(HDR.match(x.strip()) for x in lines if x.strip())
    head = t[:3000]
    if anchored:
        mf = RE_FREE.search(head)
        if mf:
            n = int(mf.group(1))
            t1 += 1
            ev.append({"pay_ep": n + 1, "end_ep": n, "label": "免费集数卷首声明",
                       "form": "frontmatter-free", "text": mf.group(0)})
        for m in RE_HEAD_CARD.finditer(head):
            seg = m.group(0)
            nums = _eps_in(seg, RE_NUM_SEG)
            t1 += 1
            ev.append({"pay_ep": nums[0] if nums else None, "end_ep": (nums[0] - 1) if nums else None,
                       "label": m.group(1) + "卡点（卷首声明）",
                       "form": "frontmatter-card", "text": seg.strip()[:60]})
    cur, n, outline = 0, len(lines), 0
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            continue
        own = _epnum_of(s)
        if own:
            cur = own
        marks = []
        br = RE_BR_CARD.search(s)
        if br is None and own:
            br = RE_BR_CARD_LOOSE.search(s)
        dsh = RE_DASH_CARD.search(s)
        if br:
            marks.append("br")
        if dsh:
            marks.append("dash")
        if s in BARE_LABEL:
            marks.append("bare")
        if (not anchored) or (not marks):
            if RE_BARE.search(s):
                t2 += 1
            continue
        nxt = None
        for j in range(i + 1, min(i + 7, n)):
            sj = lines[j].strip()
            if not sj:
                continue
            nxt = _epnum_of(sj)
            break
        pay, form = _resolve(s, nxt, cur, own)
        if br and (not own) and (not _eps_in(s)) and len(s) >= 25 and br.end() >= len(s) - 1:
            rg = RE_RANGE.search(s)
            if rg:
                form, pay = "outline-range", int(rg.group(2)) + 1
            else:
                form, pay = "outline-tail", None
                outline += 1
        for mk in marks:
            t1 += 1
            m = br or dsh
            ev.append({"pay_ep": pay, "end_ep": (pay - 1) if pay else None,
                       "label": (m.group(0)[:24] if m else s[:24]),
                       "form": form + ":" + mk, "text": s[:80]})
    parsed = sum(1 for e in ev if e["pay_ep"])
    return {"t1": t1, "parsed": parsed, "unparsed": t1 - parsed - outline, "bare": t2,
            "outline": outline, "anchored": anchored, "events": ev}


def scan_file(path):
    r = scan_text(io.open(path, encoding="utf-8", errors="replace").read())
    r["id"] = os.path.basename(path).split(".")[0]
    r["file"] = os.path.basename(path)
    r["seen"] = r["t1"]
    r["verdict"] = ("no_marker" if r["t1"] == 0 else
                    ("unparsed_syntax" if r["unparsed"] > 0 else
                     ("ok_outline" if r.get("outline") else "ok")))
    return r


# 正例 / 反例（§45.37 规则 3：新增写法必须带各一条）
SELFTEST = [
    ("第12集\n甲：乙\n【付费卡点】\n第十三集\n甲\n", 1, [13]),
    ("第29集\n甲：乙\n【推荐卡点 A】\n第三十集\n甲\n", 1, [30]),
    ("第31集\n甲：乙\n【推荐卡点 B】\n第三十二集\n甲\n", 1, [32]),
    ("第九集\n甲：乙\n【收费卡点】\n第十集\n甲\n", 1, [10]),
    ("第八集（收费卡点）\n甲：乙\n第九集\n甲：乙\n", 1, [8]),
    ("第十集（卡点集）\n甲：乙\n第十一集\n甲：乙\n", 1, [10]),
    ("第1集\n甲：乙\n【建议付费卡点1】第十一集\n11-1 日内乾清宫\n", 1, [11]),
    ("第1集\n甲：乙\n【备选首充卡点①】\n第5集\n甲：乙\n", 1, [5]),
    ("第1集\n甲：乙\n【一卡卡点】\n\n第8集\n8-1 夜 内 餐厅\n", 1, [8]),
    ("第1集\n甲：乙\n——付费卡点——\n\n第十二集\n", 1, [12]),
    ("第1集\n甲：乙\n卡点\n\n第十二集\n甲：乙\n", 1, [12]),
    ("第1集\n甲：乙\n备用卡点\n\n第十三集\n", 1, [13]),
    ("免费集数：10\n第1集\n甲：乙\n第11集\n甲：乙\n", 1, [11]),
    ("一卡卡点：第11集，备用卡点12集\n第1集\n甲\n第12集\n甲\n", 1, [11]),
    # 大纲尾注型：段末括号卡点 + 同段区间 -> 区间上界 + 1
    ("某大纲（1-10）：内容很长很长很长很长很长很长很长很长很长很长（卡点）\n第1集\n甲\n", 1, [11]),
    # 反例 1：知识文档图表标签（括号后缀是中文）-- 必须只算 T2
    ("第1集\n甲：乙\n第二峰·揭底（付费卡点密集区）\n", 0, []),
    # 反例 2：散文里的裸词 -- 必须只算 T2
    ("第3集\n甲：乙\n写什么：付费卡点。他跪了。\n", 0, []),
    # 反例 3：修饰型裸词「强卡点」不在白名单 -- 必须只算 T2
    ("第1集\n甲：乙\n强卡点\n40\n", 0, []),
    # 反例 4：零集头文档（无集级锚点）-> 一律降 T2
    ("合规适配点：95%单人镜头，每段镜头卡点精准。\n付费卡点密集区\n", 0, []),
]


def selftest():
    bad = []
    for txt, exp_t1, exp_pay in SELFTEST:
        r = scan_text(txt)
        got = sorted(set(e["pay_ep"] for e in r["events"] if e["pay_ep"]))
        if r["t1"] != exp_t1 or got != sorted(exp_pay):
            bad.append((txt.replace("\n", "/")[:-1], "t1=%d pay=%s" % (r["t1"], got),
                        "期望 t1=%d pay=%s" % (exp_t1, exp_pay)))
    r = scan_text("第1集\n甲：乙\n这场戏的卡点留得很有水平。\n")
    if r["t1"] != 0 or r["bare"] != 1:
        bad.append(("裸词反例", r["t1"], r["bare"]))
    if bad:
        raise AssertionError("scan_paywall.selftest 未过：%s" % bad)
    return True


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    tgt = a[0]
    out = a[a.index("--json") + 1] if "--json" in a else None
    only = set(x.strip() for x in a[a.index("--only") + 1].split(",")) if "--only" in a else None
    quiet = "--quiet" in a
    files = [tgt] if os.path.isfile(tgt) else sorted(glob.glob(os.path.join(tgt, "*.clean.txt")))
    if only:
        files = [f for f in files if os.path.basename(f).split(".")[0] in only]
    selftest()
    res, bad = [], 0
    if not quiet:
        print("%-6s %-14s %4s %6s %8s %6s %7s %s" % ("源ID", "verdict", "T1", "parsed", "unparsed", "大纲尾", "裸词", "事件（源->收费起点）"))
    for f in files:
        r = scan_file(f)
        res.append(r)
        if r["verdict"] == "unparsed_syntax":
            bad += 1
        if not quiet:
            ev = " | ".join("%s->%s" % (e["end_ep"] if e["end_ep"] else "-", e["pay_ep"]) for e in r["events"][:8])
            print("%-6s %-14s %4d %6d %8d %6d %7d %s" % (r["id"], r["verdict"], r["t1"], r["parsed"], r["unparsed"], r.get("outline", 0), r["bare"], ev))
    if out:
        io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(res, ensure_ascii=False, indent=1))
        if not quiet:
            print("\n-> %s" % out)
    if bad:
        print("\n!! %d 份存在 T1 未解析 -- 按 §45.37 规则 1 必须登记并扩词表" % bad)
    nol = sum(1 for r in res if r.get("outline"))
    if nol and not quiet:
        print("大纲尾注型（outline-tail）%d 份：无集号锚点，集级落点需分集表补登 -- GAP-387" % nol)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
