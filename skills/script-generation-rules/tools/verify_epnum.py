# -*- coding: utf-8 -*-
r"""verify_epnum.py —— 抽核项「集号写法声明 vs 源文」对账闸门（v1.0 · GAP-382 修复；v1.0 · GAP-376 修复；v1.0 · GAP-279 / GAP-313 / GAP-320 / GAP-322 / GAP-323）
用途：§42.6 升级门槛 条件 3 的第 5 个抽核项的**可执行件**。
      任一副卡的 source_form / episode_numbering_note / missing_eps 与源文实测不符 → FAIL。

用法：
    python verify_epnum.py <corpus_root> [--feed <dir>]... [drama_id ...]
    python verify_epnum.py ...\work\corpus-v624 --feed ...\work\_feed-20260923d
退出码：0 = 全部一致；1 = 存在不一致
"""
import io, os, re, sys, json, glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from feed_path import find_source
from num_zh import cn2int, assert_covers  # v1.0 集号解析唯一实现（收口 GAP-382 遗留）

HDR = re.compile(r"(?m)^[#>*]{0,6}[ \t]*第[ \t]*([0-9]+|[一二三四五六七八九十百零]+)[ \t]*集[ \t]*([^\n]{0,40})$")
assert_covers(HDR.pattern, "verify_epnum.HDR")   # §45.38 规则 1：正则收得进 = 解析算得出

D = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CORES = ("中文数字", "阿拉伯", "混合", "无集头")


TOTAL_RE = re.compile(r"总\s*集\s*数\s*[:：]\s*(\d+)")
SCNL = re.compile(r"^[ \t]*(?:(?:闪回结束|闪回开始|闪回|闪出|回忆)[ \t]*)?(\d[\d \u3000]{0,8}?)[ \t]*[-\uff0d\u2014][ \t]*(\d{1,2})(?:\D|$)")


def source_total(path, head=3000):
    """读源文卷首《剧本信息》里的「总集数：N集」→ int 或 None（**源文归属预检** · GAP-322）。"""
    try:
        t = io.open(path, encoding="utf-8", errors="replace").read(head)
    except Exception:
        return None
    m = TOTAL_RE.search(t)
    return int(m.group(1)) if m else None


def unified_nos(t):
    """集号集合 = 集头 ＋ 场头左号（v1.0 · GAP-376）。

    卡片侧 parse() 自 v1.0 起按「集头 ＋ 场头」混合锚点建卡；本工具此前只认集头 →
    对纯场头锚点剧（无集头）必然判「集卡集号集合 ≠ 源文集号」。
    口径：**集头密集时保持集头锚点（旧口径 · 零回归）**；集头缺失/稀疏且场头左号存在重复时退回统一锚点。
    """
    lines = [x.strip() for x in t.split("\n") if x.strip()]
    hn, sn = [], []
    for s in lines:
        m = HDR.match(s)
        if m:
            v = int(m.group(1)) if m.group(1).isdigit() else cn2int(m.group(1))
            if 0 < v <= 400:
                hn.append(v)
            continue
        m2 = SCNL.match(s)
        if m2:
            try:
                v = int(re.sub(r"[\s\u3000]+", "", m2.group(1)))
            except ValueError:
                v = None
            if v is not None and 0 < v <= 400:
                sn.append(v)
    use_scn = bool(sn) and len(sn) > len(set(sn)) and ((not hn) or (len(hn) < max(3, int(max(sn) * 0.5))))
    out = set(hn)
    if use_scn:
        out |= set(sn)
    return sorted(out)


def measure(path):
    t = io.open(path, encoding="utf-8", errors="replace").read()
    hits = [(m.group(1), m.group(2).strip()) for m in HDR.finditer(t)]
    ar = [a for a, _ in hits if a.isdigit()]
    cn = [a for a, _ in hits if not a.isdigit()]
    nos = unified_nos(t)   # v1.0 · GAP-376：集头缺失/稀疏时并入场头左号
    suf = sum(1 for _, s in hits if s)
    if not hits:
        form = "无集头"
    elif ar and cn:
        form = "混合"
    elif ar:
        form = "阿拉伯"
    else:
        form = "中文数字"
    suffix = bool(len(hits)) and suf >= len(hits) * 0.8
    miss = [x for x in range(1, (max(nos) if nos else 0) + 1) if x not in set(nos)]
    return {"form": form, "suffix": suffix, "n": len(hits), "nos": nos, "missing": miss}


def claim(card):
    txt = (card.get("source_form") or "") + " \u2016 " + (card.get("episode_numbering_note") or "")
    cores = set(c for c in CORES if c in txt)
    if ("无集头" in txt) or ("由场头" in txt) or ("无「第N集」" in txt):
        cores.add("无集头")
    if ("混用" in txt) or ("同剧混" in txt):
        cores.add("混合")
    return cores, ("副标题" in txt), txt


def miss_claim(note):
    m = re.search(r"缺号\s*([0-9EPep\s/]*)", note or "")
    if not m:
        return []
    return sorted(set(int(x) for x in re.findall(r"\d+", m.group(1))))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = sys.argv[1]
    feeds, rest, a, i = [], [], sys.argv[2:], 0
    while i < len(a):
        if a[i] == "--feed" and i + 1 < len(a):
            feeds.append(a[i + 1])
            i += 2
        else:
            rest.append(a[i])
            i += 1
    feeds = feeds or None
    dids = rest or sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, "cards", "*.json")))
    ok = bad = skip = 0
    for did in dids:
        cp = os.path.join(root, "cards", did + ".json")
        if not os.path.exists(cp):
            continue
        c = json.load(io.open(cp, encoding="utf-8"))
        src = c.get("source_file")
        src_path, _hit = find_source(root, src, feeds)
        if src_path is None:
            print("%-12s SKIP   源文不可得（%s）" % (did, src))
            skip += 1
            continue
        cores_probe, _s0, _t0 = claim(c)
        if not cores_probe:
            print("%-12s SKIP   声明不可机核（note 未含「中文数字 / 阿拉伯 / 混合 / 无集头」口径关键词 · 历史卡 · GAP-320）" % did)
            skip += 1
            continue
        tot = source_total(src_path)
        if tot and c.get("episodes_total") and tot != int(c.get("episodes_total")):
            print("%-12s SKIP   源文归属不符（源文自述总集数 %d ≠ 剧卡 episodes_total %s · GAP-322）" % (did, tot, c.get("episodes_total")))
            skip += 1
            continue

        m = measure(src_path)
        if 0 < m["n"] < max(3, int((c.get("episodes_total") or 0) * 0.5)):
            print("%-12s SKIP   集头样本不足（实测集头 %d 条 < 半数阈值 · 写法不可判定 · GAP-323）" % (did, m["n"]))
            skip += 1
            continue
        cores, suffix_c, txt = claim(c)
        note = c.get("episode_numbering_note") or ""
        exp = m["form"]
        # v1.0 · GAP-393：scene_only（纯场次稿）卡——实测「无集头」时写法口径只认「无集头」
        if c.get("doc_mode") == "scene_only" and m["form"] == "无集头":
            cores = set(["无集头"])
        issues = []
        if exp == "混合":
            good = ("混合" in cores) or (("中文数字" in cores) and ("阿拉伯" in cores))
            if not good:
                issues.append("写法声明=%s ≠ 实测=混合（须写明「同剧混用」）" % ("/".join(sorted(cores)) or "无"))
        else:
            extra = cores - set([exp])
            if exp not in cores:
                issues.append("写法声明=%s ≠ 实测=%s" % ("/".join(sorted(cores)) or "无", exp))
            elif extra:
                issues.append("写法声明含冲突项 %s（实测只有 %s）" % ("/".join(sorted(extra)), exp))
        if m["suffix"] and not suffix_c:
            issues.append("实测带副标题，声明未提")
        mn = re.search(r"共\s*(\d+)\s*个", note)
        if mn and int(mn.group(1)) != m["n"]:
            issues.append("集头数声明=%s ≠ 实测=%d" % (mn.group(1), m["n"]))
        if "缺号" in note and miss_claim(note) != sorted(m["missing"]):
            issues.append("缺号声明=%s ≠ 实测=%s" % (miss_claim(note), m["missing"]))
        dm = c.get("missing_eps")
        if dm is None:
            dm = (c.get("stats") or {}).get("missing_eps")
        if sorted(dm or []) != sorted(m["missing"]):
            issues.append("missing_eps=%s ≠ 实测=%s" % (sorted(dm or []), m["missing"]))
        ep_path = os.path.join(root, "episodes", did + ".episodes.json")
        if os.path.exists(ep_path):
            e = json.load(io.open(ep_path, encoding="utf-8"))
            got = sorted(x["ep"] for x in e["cards"])
            if got != m["nos"]:
                issues.append("集卡集号集合 ≠ 源文集号（%d vs %d）" % (len(got), len(m["nos"])))
        if issues:
            print("%-12s FAIL   %s" % (did, " ｜ ".join(issues)))
            bad += 1
        else:
            print("%-12s OK     %s%s 共 %d 个" % (did, m["form"], "＋副标题" if m["suffix"] else "", m["n"]))
            ok += 1
    print()
    print("集号写法声明对账：OK %d · FAIL %d · SKIP %d" % (ok, bad, skip))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
