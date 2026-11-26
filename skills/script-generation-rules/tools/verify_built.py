# -*- coding: utf-8 -*-
r"""verify_built.py —— 入库样本三方对账闸门（v1.0 · GAP-228 / GAP-312 / GAP-313 / GAP-315 / GAP-317）

对每个**入库深度**样本跑三项对账，任一项不一致即判「不可入库」：
  ① 集卡 `bt` 标签  vs  **段界**
  ② 剧卡 `beat_map.*.end` vs `bt_bounds(N)` 段界
  ③ 剧卡 `payoff_curve.note` 里的「段内最长连续无 P/F」逐段值 vs 由集卡 P/F 重算值

**适用范围（v1.0 · GAP-312 / GAP-313）**
  * 无剧卡 → SKIP；**无集卡 → SKIP**（旧版判 MISSING）。
  * `N < 12` → SKIP（七段结构不适用 · `out_of_range_low`）。
  * `card_status` 不在**入库深度**（`built` / `machine-built` / `machine-certified`）
    → SKIP「未达入库深度」。**未达深度的样本不得判 FAIL**（GAP-313 统一口径）。
  * 集卡数 < N（采样卡）→ ① 照判，③ **不判**（抽样不足以重算段内连续）。
  * `--all` = 把**未达深度**的历史卡也跑一遍，结果标 `OK*` / `FAIL*`、
    计入汇总的「历史卡技术债」列，**不影响退出码**。用于暴露老卡内部不一致，不用于入库判定。

**形态兼容（v1.0 · GAP-312 / GAP-317）**
  * `beat_map` 历史形态（整表为 `list` / `BTn` 值为 `[start, end]` / `range` 字符串）
    → ② **不判**（记 `hist`）。旧版对 `list` 形态 `AttributeError` **直接崩溃**。
  * `payoff_curve` 三套历史形态（`dict` v1.0 结构化 / `list[{seq,ep,kind}]` / `str` 箭头链）
    → 非 `dict` 时 ③ **不判**。

**段界口径（v1.0 · GAP-315）**
  * 默认 = **剧卡自述段界**（`end` / `[start, end]` 末值 / `range` 解析）；剧卡不可解析才回落 `bt_bounds(N)`。
  * `--fallback-bounds` = **强制公式口径** `bt_bounds(N)`，并输出剧卡自述与公式的偏差提醒。
  * 理由：`bt_bounds(N)` 是 N/100 连续插值，对 24 / 26 集这类**非长剧体**会给与实测不同的段界；
    无条件改用公式 = 把实测段界判成错，属**静默改统计口径**。

用法：
    python verify_built.py <corpus_root> [--fallback-bounds] [--all] [drama_id ...]
退出码：0 = 入库深度样本无 FAIL；1 = 存在 FAIL
"""
import io, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bt_bounds import bt_bounds

NAMES = ["BT1", "BT2", "BT3", "BT4", "BT5", "BT6", "BT7"]
DEEP = ("built", "machine-built", "machine-certified")
ALL = "--all" in sys.argv
FALLBACK = "--fallback-bounds" in sys.argv


def is_deep(card):
    return str(card.get("card_status") or "") in DEEP


def bt_of(ep, bounds):
    for i, b in enumerate(bounds):
        if ep <= b:
            return NAMES[i]
    return NAMES[-1]


def max_run(eps, pf):
    runs, cur, start = [], 0, (eps[0] if eps else None)
    for x in eps:
        if x in pf:
            if cur > 0:
                runs.append((start, x - 1, cur))
            cur, start = 0, x + 1
        else:
            cur += 1
    if cur > 0:
        runs.append((start, eps[-1], cur))
    return max([r[2] for r in runs], default=0), runs


def parse_range_end(s):
    """从 `1–3` / `1-3（绝对区间）` / `**未覆盖**` 取**末集号**；不可解析 → None。"""
    m = re.match(r"\s*(\d+)\s*[\u2013\u2014~-]\s*(\d+)", str(s))
    if m:
        return int(m.group(2))
    m = re.match(r"\s*(\d+)", str(s))
    return int(m.group(1)) if m else None


def card_bounds(card):
    """剧卡自述段界 → (ends or None, 形态标签)。"""
    bm = card.get("beat_map")
    if isinstance(bm, dict):
        vals = [bm.get(nm) for nm in NAMES]
        if all(isinstance(v, dict) and isinstance(v.get("end"), int) for v in vals):
            return [v["end"] for v in vals], "end"
        if any(isinstance(v, list) and v for v in vals):
            ends = [(v[-1] if isinstance(v, list) and v else None) for v in vals]
            if all(isinstance(x, int) for x in ends):
                return ends, "pair"
            return None, "pair-partial"
        return None, "dict-empty"
    if isinstance(bm, list):
        if not bm:
            return None, "list-empty"
        got = {}
        for row in bm:
            if not isinstance(row, dict):
                return None, "list-unknown"
            bt = str(row.get("bt") or "")
            if bt in NAMES and bt not in got:
                e = parse_range_end(row.get("range"))
                if e is not None:
                    got[bt] = e
        if len(got) == len(NAMES):
            return [got[nm] for nm in NAMES], "range"
        return None, "list-partial"
    return None, "none"


def bounds_for(card, n):
    """① 用的段界 → (段界, 来源标签, 形态)。"""
    ends, kind = card_bounds(card)
    if not FALLBACK and ends is not None:
        return ends, "剧卡自述(" + kind + ")", kind
    return bt_bounds(n), "bt_bounds 公式", kind


def check(root, did):
    ep_path = os.path.join(root, "episodes", did + ".episodes.json")
    card_path = os.path.join(root, "cards", did + ".json")
    if not os.path.exists(card_path):
        return did, "SKIP", ["无剧卡"], "-", True
    card = json.load(io.open(card_path, encoding="utf-8"))
    deep = is_deep(card)
    if not (ALL or deep):
        return did, "SKIP", ["未达入库深度（card_status=%s）" % card.get("card_status")], "-", deep
    if not os.path.exists(ep_path):
        return did, "SKIP", ["无集卡（未达全量建卡深度）"], "-", deep
    ep = json.load(io.open(ep_path, encoding="utf-8"))
    cards = ep.get("cards") or []
    n = int(card.get("episodes_total") or len(cards))
    if n < 12:
        return did, "SKIP", ["N=%d < 12 · 七段结构不适用（out_of_range_low）" % n], "-", deep
    issues, notes = [], []
    bounds, bsrc, _ = bounds_for(card, n)

    bad1 = [c.get("ep") for c in cards if c.get("bt") != bt_of(c.get("ep"), bounds)]
    if bad1:
        issues.append("① 集卡 bt 偏离段界（%s）：%s" % (bsrc, bad1[:12]))

    ref = bt_bounds(n)
    ends, kind = card_bounds(card)
    if kind == "end":
        for i, nm in enumerate(NAMES):
            if ends[i] != ref[i]:
                issues.append("② beat_map.%s.end=%s ≠ bt_bounds=%s" % (nm, ends[i], ref[i]))
    elif ends is not None:
        notes.append("② hist(%s) 不判" % kind)
        if FALLBACK:
            dev = ["%s %s≠%s" % (NAMES[i], ends[i], ref[i]) for i in range(len(NAMES)) if ends[i] != ref[i]]
            if dev:
                notes.append("② 与公式偏差（提醒 · 不判 FAIL）：" + " / ".join(dev))
    else:
        notes.append("② hist(%s) 不可解析 · 不判" % kind)

    pc_raw = card.get("payoff_curve")
    pc = pc_raw if isinstance(pc_raw, dict) else {}
    pf = set(pc.get("P") or []) | set(pc.get("F") or [])
    note = pc.get("note", "") or ""
    if not isinstance(pc_raw, dict):
        notes.append("③ payoff_curve 为 %s 形态（历史格式 · GAP-317）· 不判" % type(pc_raw).__name__)
    elif len(cards) < n:
        notes.append("③ 采样集卡 %d/%d · 不判" % (len(cards), n))
    elif not pf:
        notes.append("③ 无 P/F · 不判")
    else:
        seg = {nm: [c["ep"] for c in cards if c.get("bt") == nm] for nm in NAMES}
        for nm in NAMES:
            if not seg[nm]:
                continue
            mx, _ = max_run(seg[nm], pf)
            m = re.search(re.escape(nm) + r"\s*(\d+)\s*/\s*\d+", note)
            if m and int(m.group(1)) != mx:
                issues.append("③ note 中 %s 段内连续=%s ≠ 重算=%s" % (nm, m.group(1), mx))

    return did, ("FAIL" if issues else "OK"), issues + notes, bsrc, deep


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = sys.argv[1]
    dids = [a for a in sys.argv[2:] if a not in ("--all", "--fallback-bounds")]
    if not dids:
        dids = sorted(f[:-5] for f in os.listdir(os.path.join(root, "cards")) if f.endswith(".json"))
    ok = bad = skip = 0
    d_ok = d_bad = 0
    for did in dids:
        d, st, msg, bsrc, deep = check(root, did)
        mark = st if deep else (st + "*" if st in ("OK", "FAIL") else st)
        print("%-12s %-6s %s" % (d, mark, " | ".join(msg)))
        if st == "SKIP":
            skip += 1
            continue
        if deep:
            if st == "OK":
                ok += 1
            else:
                bad += 1
        elif st == "OK":
            d_ok += 1
        else:
            d_bad += 1
    tag = "公式口径 · --fallback-bounds" if FALLBACK else "剧卡自述优先 · 缺则公式"
    print()
    print("入库三方对账（段界口径 = %s）：OK %d · FAIL %d · SKIP %d" % (tag, ok, bad, skip))
    if ALL:
        print("历史卡技术债（`*` 行 · **不计入退出码**）：一致 %d · 不一致 %d" % (d_ok, d_bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())