# -*- coding: utf-8 -*-
# scan_continuity.py  ——  v1.0 新建 · 跨集一致性初筛器（v1.0 修 GAP-598）
# 服务硬红线：CH48 施害者行为守恒 / CH49 招式变奏 / CH54 跨集事实一致
# v1.0（GAP-598）：[2] 金额口径由「判红项」降为「须人工核对项（黄）」——
#   旧逻辑「同一量词下 >=3 种数值」＝ 判红，实测连 44 集爆款 D-HG-008 也判红
#   （两百块 / 十八块六 / 两千八 本就不是同一笔钱）→ RED 失去区分度。
#   判读口径改为：RED 只由 bridge_repeat（CH49 原样复现）驱动；
#   金额口径清单继续逐条报出，按 CH54「逐条消解或在 表 14 登记裁定」执行。
# 用法：
#   python scan_continuity.py <剧本文件> [--json] [--bridge-window 5] [--selftest]
# 说明：本器只做「机器初筛」，报出的每一条都必须人工确认后在 表 14 消解或登记裁定。
import io, os, re, sys, json, collections

EP_RE = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集")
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
SCENE_RE = re.compile(r"^\s*\d{1,3}\s*[-\u2013\u2014\uff0d]\s*\d{1,2}\s*(.*)$")
SCENE_TAIL = ("\u65e5", "\u591c", "\u5185", "\u5916", "\u6668", "\u660f", "\u65e9", "\u665a")

def is_scene_head(s):
    """v1.0（GAP-738）：场头判定放宽到「无冒号」形态 `N-M 场地 日/内`（旧版恒 0 命中）。"""
    m = SCENE_RE.match(s or "")
    if not m:
        return None
    rest = m.group(1)
    if rest.startswith(("\uff1a", ":")):
        return m
    if len(s) <= 60 and any(c in rest for c in SCENE_TAIL):
        return m
    return None
DIA_RE = re.compile(r"^([^\u25b3\uff08\uff09:：]{1,10})(?:\uff08[^\uff09]{0,8}\uff09)?[\uff1a:](.+)$")
NUM_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?|[一二三四五六七八九十百千万两]+)\s*(万元|万块|万|元|块钱|块|个月|月|天|年|岁|公里|平)")

CRY_KNEEL = {"哭": ["哭", "掉眼泪", "抹眼泪", "嚎"], "跪": ["跪", "扑通"], "泼": ["撒泼", "耍泼", "泼妇", "闹上门"]}


def parse(path):
    raw = io.open(path, encoding="utf-8-sig", errors="replace").read()
    lines = raw.splitlines()
    eps, cur, order = {}, None, []
    who_cur = None
    for ln in lines:
        s = ln.strip().strip("\u3000").strip()
        if not s:
            continue
        m = EP_RE.match(s)
        if m:
            n = zh2int(m.group(1))
            key = str(n if n is not None else len(order) + 1)
            while key in eps:
                key = str(int(key) + 1)
            eps[key] = {"n": int(key), "dia": [], "act": [], "bridge": [], "raw": []}
            order.append(key); cur = key
            continue
        if cur is None:
            continue
        eps[cur]["raw"].append(s)
        if s.startswith("\u25b3") or s.startswith("\u3010"):
            eps[cur]["act"].append(s); continue
        if is_scene_head(s):
            who_cur = None; continue
        m = DIA_RE.match(s)
        if m and not s.startswith("人物") and not is_scene_head(s):
            who = m.group(1).strip()
            text = m.group(2).strip()
            eps[cur]["dia"].append({"who": who, "text": text, "line": s})
            continue
        eps[cur]["act"].append(s)
    return [eps[k] for k in order]


def find_numbers(eps):
    out = []
    for e in eps:
        for item in e["dia"] + e["act"]:
            txt = item["text"] if isinstance(item, dict) else item
            for m in NUM_RE.finditer(txt):
                out.append({"ep": e["n"], "value": m.group(1), "unit": m.group(2), "ctx": txt[:40]})
    return out


def num_conflicts(nums):
    """CH54 供人工核对的「金额口径清单」。
    口径（v1.0 修）：本函数只做**候选列出**，不判定「同一笔钱」。
    报告项须按 CH54 在 表 14 逐条消解或登记裁定。
    """
    by_unit = collections.defaultdict(set)
    for n in nums:
        by_unit[n["unit"]].add(n["value"])
    mixed = {"万元", "万块", "万", "元", "块钱", "块"}
    flags = []
    for unit, vals in by_unit.items():
        if unit in mixed and len(vals) >= 3:
            flags.append({"unit": unit, "values": sorted(vals), "note": "同一金额量词下出现 >=3 种数值 —— 须人工核对是否同一笔钱（本项为提示，不单独判红）"})
    return flags


def dup_dialogue(eps):
    seen = collections.defaultdict(list)
    for e in eps:
        for d in e["dia"]:
            t = re.sub(r"[，。！？、；：…—\s]", "", d["text"])
            if len(t) >= 6:
                seen[t].append({"ep": e["n"], "who": d["who"]})
    return [{"text": k, "hits": v} for k, v in seen.items() if len(v) >= 2]


def bridge_repeat(eps, window=5):
    seq = []
    for e in eps:
        for item in e["raw"]:
            for b in re.findall(r"B(\d{1,2})", item):
                seq.append({"ep": e["n"], "B": "B" + b.zfill(2)})
    out = []
    for i in range(len(seq)):
        for j in range(i + 1, len(seq)):
            if seq[j]["ep"] - seq[i]["ep"] > window:
                break
            if seq[j]["B"] == seq[i]["B"] and seq[j]["ep"] != seq[i]["ep"]:
                out.append({"B": seq[i]["B"], "eps": [seq[i]["ep"], seq[j]["ep"]]})
    return out


def cry_quota(eps, per=10):
    """按**真实集号**分桶（每 per 集一档），跨批样本不合并 —— v1.0 修"""
    out = []
    buckets = collections.defaultdict(list)
    for e in eps:
        buckets[((e["n"] - 1) // per) * per + 1].append(e)
    for start in sorted(buckets):
        end = start + per - 1
        c = collections.Counter()
        for e in buckets[start]:
            for k, words in CRY_KNEEL.items():
                hit = False
                for item in e["dia"] + e["act"]:
                    txt = item["text"] if isinstance(item, dict) else item
                    if any(w in txt for w in words):
                        hit = True
                        break
                if hit:
                    c[k] += 1   # 口径：按「集」去重（每集每类最多记 1 次）
        if c:
            out.append({"range": "%d-%d" % (start, end), "counts": dict(c),
                        "over": sum(c.values()) > 1})
    return out


def selftest():
    sample = "\n".join([
        "第1集", "1-1：日 内 客厅", "人物：甲、乙",
        "\u25b3甲把钱推过去。", "甲：这是三万块钱。", "乙：不对吧，明明是四万。",
        "甲：我今天就把话说明白。", "\u25b3乙哭了起来。",
        "第2集", "2-1：日 内 客厅", "人物：甲、乙",
        "甲：我今天就把话说明白。", "\u25b3乙扑通跪下。",
    ])
    p = os.path.join(os.environ.get("TEMP", "."), "_sc_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    eps = parse(p)
    assert len(eps) == 2, "集数解析失败"
    assert len(eps[0]["dia"]) == 3, "台词解析失败: %r" % eps[0]["dia"]
    assert len(find_numbers(eps)) >= 2, "数字抓取失败"
    assert dup_dialogue(eps), "重复台词检测失败"
    assert cry_quota(eps), "哭跪检测失败"
    nos = "\n".join(["\u7b2c1\u96c6", "1-1 \u5a5a\u793c\u5bb4\u4f1a\u5385 \u65e5 \u5185",
                     "\u25b3\u5170\u829d\u7aef\u5750\u51dd\u89c6\u3002", "\u5468\u5c7f\uff1a\u5988\uff0c\u6162\u70b9\u3002"])
    io.open(p, "w", encoding="utf-8", newline="\n").write(nos)
    epsn = parse(p)
    assert len(epsn[0]["act"]) == 1, "\u65e0\u5192\u53f7\u573a\u5934\u88ab\u8ba1\u5165\u52a8\u4f5c\u884c\uff1a%r" % epsn[0]["act"]
    os.remove(p)
    print("[selftest] OK  集数=2 台词=3 数字>=2 重复台词=有 哭跪=有")


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    win = 5
    if "--bridge-window" in args:
        i = args.index("--bridge-window"); win = int(args[i + 1]); del args[i:i + 2]
    if not args:
        raise SystemExit("用法：python scan_continuity.py <剧本文件> [--json] [--bridge-window 5] [--selftest]")
    path = args[0]
    eps = parse(path)
    if not eps:
        raise SystemExit("没解析到任何集：确认文件里有『第N集』行")
    res = {
        "file": os.path.basename(path), "episodes": len(eps),
        "numbers": find_numbers(eps),
        "number_conflicts": num_conflicts(find_numbers(eps)),
        "dup_dialogue": dup_dialogue(eps),
        "bridge_repeat": bridge_repeat(eps, win),
        "cry_kneel_quota": cry_quota(eps),
    }
    res["verdict"] = ("RED 红" if res["bridge_repeat"]
                      else ("YELLOW 黄" if (res["number_conflicts"] or res["dup_dialogue"]) else "GREEN 绿"))
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1)); return
    print("== scan_continuity ==", res["file"], "| 集数", res["episodes"])
    print("[1] 数字台账（前 20 条）：")
    for n in res["numbers"][:20]:
        print("    EP%-3s %s%s   %s" % (n["ep"], n["value"], n["unit"], n["ctx"]))
    print("[2] 金额口径清单（须人工核对 · CH54 · 提示项不单独判红）：", len(res["number_conflicts"]))
    for f in res["number_conflicts"]:
        print("    %s -> %s  %s" % (f["unit"], "/".join(f["values"]), f["note"]))
    print("[3] 重复台词行（同一句出现 >=2 集 · CH49 初筛）：", len(res["dup_dialogue"]))
    for x in res["dup_dialogue"][:10]:
        print("    %-24s %s" % (x["text"][:24], "，".join("EP%d" % h["ep"] for h in x["hits"])))
    print("[4] 桥段 %d 集内重复（CH49）：" % win, len(res["bridge_repeat"]))
    for x in res["bridge_repeat"][:10]:
        print("    %s  出现集 %s（须变奏，第三次须当场拆穿）" % (x["B"], x["eps"]))
    print("[5] 哭/跪/泼 配额（CH48 · 每 10 集 <=1 次）：")
    for x in res["cry_kneel_quota"]:
        flag = "**超配额**" if x["over"] else "OK"
        print("    %-8s %s  %s" % (x["range"], x["counts"], flag))
    print("  判读：", res["verdict"])
    print("  注：本器只做初筛；报出项必须人工确认后在 表 14 消解或登记裁定。")
    print("  判读口径：RED＝仅 [4] 桥段 5 集内原样复现；YELLOW＝[2] 金额清单 或 [3] 重复台词待核；其余 GREEN。")


if __name__ == "__main__":
    main()
