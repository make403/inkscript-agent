# -*- coding: utf-8 -*-
# scan_payback.py  ——  v1.0 新建 · 小爽点密度扫描器
# 服务硬红线：CH45 小爽点密度（每 2-3 集 >=1 次当场小反制；连续受委屈 <=2 集）
# 用法：
#   python scan_payback.py <剧本文件> [--hero 沈蔓] [--json] [--selftest]
# 判据说明：本器用「反制词表 x 主角台词」做机器代理，属初筛；报出的「小反制」须人工确认。
import io, os, re, sys, json

EP_RE = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集")
SCENE_RE = re.compile(r"^\d+\s*[-\u2013\u2014]\s*\d+\s*[\uff1a:]")
HERO_RE = re.compile(r"^人物[\uff1a:]\s*([^\u3001\uff0c,\u3002]+)")
DIA_RE = re.compile(r"^([^\u25b3\uff08\uff09:：]{1,10})(?:\uff08[^\uff09]{0,8}\uff09)?[\uff1a:](.+)$")

PAYBACK_WORDS = ["凭什么", "你说清楚", "把话收回去", "轮不到", "轮不着", "我不签", "我不欠",
                 "你再说一遍", "你敢", "我不同意", "不用你管", "我自己来", "我记住了", "我记着",
                 "你等着", "我不干了", "对不起是你说", "谁说不行", "我偏", "我不怕", "有本事",
                 "我这就去", "我收回来", "作废", "我不认", "少来", "说不过去",
                 "不像话", "不糊涂", "没这个理", "要个说法", "我有证据", "你别管", "对不上"]
# v1.0 补：动作型反制（△ 行）—— 旧版只看主角台词，会漏掉「塞回 / 拍桌 / 亮单据」这类当场反制
COUNTER_ACT = ["塞回", "推回去", "退回去", "拍在", "拍桌", "摔在", "亮出", "摊开",
               "作废", "对不上", "当众摊"]
GRIEVANCE_WORDS = ["两百块", "不敢", "算了", "我忍", "别说了", "对不起", "都是我", "我的错",
                   "不该", "麻烦你", "我知道错了"]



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

def parse(path):
    raw = io.open(path, encoding="utf-8-sig", errors="replace").read()
    eps, cur, hero = [], None, None
    for ln in raw.splitlines():
        s = ln.strip().strip("\u3000").strip()
        if not s:
            continue
        m0 = EP_RE.match(s)
        if m0:
            n = zh2int(m0.group(1))
            eps.append({"n": (n if n is not None else len(eps) + 1), "dia": [], "act": [], "hero": hero})
            cur = len(eps) - 1
            continue
        if cur is None:
            continue
        m = HERO_RE.match(s)
        if m and hero is None:
            hero = re.sub(r"[\uff08(].*?[\uff09)]", "", m.group(1)).strip()
            for e in eps:
                e["hero"] = hero
            continue
        if s.startswith("\u25b3"):
            eps[cur]["act"].append(s[1:].strip()); continue
        if SCENE_RE.match(s):
            continue
        m = DIA_RE.match(s)
        if m:
            eps[cur]["dia"].append({"who": m.group(1).strip(), "text": m.group(2).strip()})
    return eps, hero


def scan(eps, hero):
    per = []
    for e in eps:
        hero_hit, other_hit, act_hit, gr = [], [], [], 0
        for d in e["dia"]:
            if any(w in d["text"] for w in PAYBACK_WORDS):
                (hero_hit if (not hero or d["who"] == hero) else other_hit).append(
                    d["who"] + "：" + d["text"][:24])
            if hero and d["who"] == hero and any(w in d["text"] for w in GRIEVANCE_WORDS):
                gr += 1
        for a in e.get("act", []):
            if any(w in a for w in COUNTER_ACT):
                act_hit.append(a[:24])
        pb = hero_hit + other_hit + act_hit
        per.append({"ep": e["n"], "payback": pb, "hero_hit": hero_hit,
                    "other_hit": other_hit, "act_hit": act_hit, "grievance_lines": gr})
    return per


def run_lengths(per):
    """连续受委屈：只在**集号连续**的区间内累计（跨批样本集号跳跃则重置 —— v1.0 修）"""
    longest, cur, prev = 0, 0, None
    for p in per:
        if prev is not None and p["ep"] != prev + 1:
            cur = 0
        if not p["payback"]:
            cur += 1; longest = max(longest, cur)
        else:
            cur = 0
        prev = p["ep"]
    return longest


def selftest():
    sample = "\n".join(["第1集", "1-1：日 内 客厅", "人物：甲、乙", "乙：你怎么又买排骨！", "甲：算了，我忍。",
                        "第2集", "2-1：日 内 客厅", "甲：我忍。", "乙：你说话啊。", "甲：我忍。",
                        "第3集", "3-1：日 内 客厅", "甲：我忍。",
                        "第4集", "4-1：日 内 客厅", "甲：凭什么？你说清楚！"])
    p = os.path.join(os.environ.get("TEMP", "."), "_pb_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    eps, hero = parse(p)
    assert len(eps) == 4, "集数解析失败"
    per = scan(eps, hero)
    assert per[3]["payback"], "反制检测失败"
    assert run_lengths(per) == 3, "连续受委屈 run 计算失败: %d" % run_lengths(per)
    os.remove(p)
    print("[selftest] OK  集数=4 主角=%s 最长连续受委屈=3 反制命中=有" % hero)


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    hero = None
    if "--hero" in args:
        i = args.index("--hero"); hero = args[i + 1]; del args[i:i + 2]
    if not args:
        raise SystemExit("用法：python scan_payback.py <剧本文件> [--hero 主角名] [--json] [--selftest]")
    path = args[0]
    eps, autohero = parse(path)
    if not eps:
        raise SystemExit("没解析到任何集：确认文件里有『第N集』行")
    hero = hero or autohero
    per = scan(eps, hero)
    total = sum(len(p["payback"]) for p in per)
    hero_total = sum(len(p["hero_hit"]) for p in per)
    act_total = sum(len(p["act_hit"]) for p in per)
    other_total = sum(len(p["other_hit"]) for p in per)
    longest = run_lengths(per)
    res = {"file": os.path.basename(path), "hero": hero, "episodes": len(eps),
           "per_episode": per, "total_payback": total, "hero_hit": hero_total,
           "act_hit": act_total, "other_hit": other_total, "longest_no_payback": longest}
    res["verdict"] = "RED 红" if longest > 2 else ("YELLOW 黄" if longest == 2 else "GREEN 绿")
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1)); return
    print("== scan_payback ==", res["file"], "| 集数", res["episodes"], "| 主角", hero)
    for p in per:
        mark = "".join("✓" for _ in p["payback"]) or "-"
        print("  EP%-3d 小反制 %-3s %s" % (p["ep"], mark, ("｜".join(p["payback"])[:60] if p["payback"] else "")))
    print("  小反制总数 =", total, "| 最长连续无小反制 =", longest, "集（CH45 要求 <=2）")
    print("  判读：", res["verdict"])
    print("  注：词表代理属初筛，命中项须人工确认。「小反制」= 当场让施害者语塞/被外人看见/下不来台，不必翻盘。")


if __name__ == "__main__":
    main()
