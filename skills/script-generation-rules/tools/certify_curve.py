# -*- coding: utf-8 -*-
r"""certify_curve.py —— **机器自证入库**（v1.0 · GAP-297 … GAP-323 · §45.12）

取代「人工逐点核」（用户决策 2026-09-24：投喂的剧本都是市场已验证的好剧本，**不再要求人工逐点核**）。
但**不是**把机器候选直接写进曲线 —— 那会把已知的**约五成误报**灌进统计链。本工具做的是**分级入库 ＋ 双口径留痕**：

  ① 严格口径（**进 `payoff_curve` · 计入 PF · 决定段内连续与首兑**）
       = **A 层**候选（`tier == "A"` 且 `flags == []` 且 说话人属施害方）中的 `F` / `P`
  ② 宽口径（**只作对照 · 不计 PF**）：严格 ＋ **B 层**（带疑点）降级候选
  ③ `payoff_minor`：B 层明细（**降级留档 · 不丢弃**）

自证**六**要件（`verify_payoff.py` **S8** 强制 · 口径以 §45.12 为准 · **GAP-311** 已把本节自述从「四要件」更正）：
  ① 曲线上每个 P/F 点都能在 `payoff_candidate.points` / `.X` 里找到 **A 层且零标记** 的对应候选；
  ② 该候选带**源文引句**（`sentence` 非空）；
  ③ `payoff_candidate.review == "machine-certified"`；
  ④ `payoff_curve.certify.evidence_sha256` 存在（引句指纹 · **任何人可一键复核**）；
  ⑤ `payoff_minor` 为对象（B 层必须**降级留档**）；
  ⑥ `payoff_curve.wide` 宽口径存在（**只作对照 · 不计 PF**）。

用法：
    python certify_curve.py <corpus_root> [--feed <dir>]... [--write] [--status built] [--fallback-bounds] [drama_id ...]
    不带 --write = **DryRun**（只打印计划，不写文件）
退出码：0 = 全部产出；1 = 有剧卡无法自证（缺 A 层 / 缺候选）；2 = 参数不足
"""
import io, os, re, sys, glob, json, hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bt_bounds import bt_bounds

NAMES = ["BT1", "BT2", "BT3", "BT4", "BT5", "BT6", "BT7"]
LEVELS = ("F", "P")
DUP_MIN = 3
FALLBACK = "--fallback-bounds" in sys.argv   # v1.0 · GAP-315：强制 bt_bounds 段界口径

NOTE = ('**机器自证入库（§45.12 · `tools/certify_curve.py`）**：**A 层**候选（零标记 ＋ 施害方说话人 ＋ 源文引句）入 `payoff_curve`（`source = machine-certified`），**B 层**降级 `payoff_minor`；**入库不依赖人工逐集复核** → 置信度 **中**（**非「高」**：A 层误报率**未实测**）。轴值依据 = 卷首《剧本信息 / 人设 / 大纲》＋ 结构指标。')


def max_run(eps, pf):
    """段内最长连续无 P/F（口径唯一权威：`verify_built.py` ③ / `verify_payoff.py` S2）。"""
    cur = best = 0
    for x in eps:
        if x in pf:
            cur = 0
        else:
            cur += 1
            best = max(best, cur)
    return best


def segments(card, root):
    """段划分的**唯一口径**（GAP-301）：优先**集卡 `bt` 标签**（与 `verify_built.py` ③ 同源）；缺集卡时回落 `bt_bounds`。"""
    epf = os.path.join(root, "episodes", (card.get("drama_id") or "") + ".episodes.json")
    seg = {}
    if os.path.exists(epf) and not FALLBACK:
        cards = (json.load(io.open(epf, encoding="utf-8")) or {}).get("cards") or []
        for c in cards:
            if c.get("bt") in NAMES and isinstance(c.get("ep"), int):
                seg.setdefault(c["bt"], []).append(c["ep"])
        if seg:
            return [(nm, sorted(seg[nm])) for nm in NAMES if seg.get(nm)]
    n = int(card.get("episodes_total") or 0)
    bounds = bt_bounds(n)
    out, cur = [], []
    for ep in range(1, n + 1):
        cur.append(ep)
        if ep in bounds:
            out.append((NAMES[bounds.index(ep)], list(cur)))
            cur = []
    return out


def pick_A(pc):
    """A 层零标记的 F/P 候选（含主表 points 与跨族 X）。"""
    out = {}
    for p in list(pc.get("points") or []) + list(pc.get("X") or []):
        if p.get("tier") != "A" or p.get("level") not in LEVELS:
            continue
        if p.get("flags") or not (p.get("sentence") or "").strip():
            continue
        if isinstance(p.get("ep"), int):
            out.setdefault(p["ep"], p)
    return out


def pick_wide(pc, n):
    """宽口径：候选池里所有 F/P 集号（含带疑点的 B 层）。"""
    out = set()
    for p in list(pc.get("points") or []) + list(pc.get("X") or []):
        if p.get("level") in LEVELS and isinstance(p.get("ep"), int) and 1 <= p["ep"] <= n:
            out.add(p["ep"])
    return sorted(out)


def pick_B(pc, n):
    out = set()
    for p in list(pc.get("points") or []) + list(pc.get("X") or []):
        if p.get("tier") == "B" and p.get("level") in LEVELS and isinstance(p.get("ep"), int) and 1 <= p["ep"] <= n:
            out.add(p["ep"])
    return sorted(out)


def families(card):
    s = str(card.get("PH_main") or "") + " " + str(card.get("PH") or "")
    fams = ["悔罪型", "清算型"]
    for k, v in (("PH02", "打脸型"), ("打脸", "打脸型"), ("PH03", "掉马型"), ("马甲", "掉马型"),
                 ("PH37", "认回型"), ("萌宝", "认回型"), ("亲子", "认回型")):
        if k in s and v not in fams:
            fams.append(v)
    return fams


def build(card, root):
    pc = card.get("payoff_candidate")
    if not isinstance(pc, dict):
        return None, "无 `payoff_candidate`（须先跑 scan_payoff.py）"
    A = pick_A(pc)
    if not A:
        return None, "A 层候选为空（无零标记候选 → **不可自证**，保留在候选态）"
    n = int(card.get("episodes_total") or 0)
    P = sorted(ep for ep, p in A.items() if p["level"] == "P" and 1 <= ep <= n)
    F = sorted(ep for ep, p in A.items() if p["level"] == "F" and 1 <= ep <= n)
    pf = sorted(set(P) | set(F))
    T = sorted(set(x for x in (pc.get("T") or []) if isinstance(x, int) and 1 <= x <= n))
    wide = pick_wide(pc, n)
    B = [e for e in pick_B(pc, n) if e not in set(pf)]
    segs = segments(card, root)
    strict_seg = " ｜ ".join("%s %d/%d" % (nm, max_run(eps, set(pf)), len(eps)) for nm, eps in segs)
    wide_seg = " · ".join("段%d %d/%d" % (i + 1, max_run(eps, set(wide)), len(eps))
                        for i, (nm, eps) in enumerate(segs))
    dup = {}
    for ep in pf:
        dup[A[ep]["verb"]] = dup.get(A[ep]["verb"], 0) + 1
    dups = sorted([(v, k) for k, v in dup.items() if v >= DUP_MIN], reverse=True)
    sha = hashlib.sha256("".join(
        "%d|%s|%s|%s" % (ep, A[ep]["level"], A[ep]["verb"], A[ep]["sentence"]) for ep in pf
    ).encode("utf-8")).hexdigest()[:16]
    fams = families(card)
    first = pf[0] if pf else 0
    lines = [
        "**口径（§45.12 机器自证入库 · v1.0）**：入曲线的点 = **A 层**（`tier=A` 且 `flags=[]` 且 **说话人属施害方**）"
        "且带**源文引句**；带疑点的 **B 层**一律**降级**进 `payoff_minor`（**不计入 PF**）。",
        "**严格口径（进 PF）**：**PF = %d**（= P%d ＋ F%d）｜ T **%d** 次 · settle **1** 处 —— 均不计入。"
        "**首兑 EP%d**（硬线 ≤10）。" % (len(pf), len(P), len(F), len(T), first),
        "**段内最长连续无 P/F（严格）**：%s。" % (strict_seg or "—"),
        "**宽口径（严格 ＋ B 层降级 · 只作对照 · **不计 PF**）**：PF宽口径 = %d ｜ 首次兑现（宽口径）EP%s ｜ %s。"
        % (len(wide), (wide[0] if wide else "-"), wide_seg or "—"),
    ]
    if dups:
        lines.append("**⚠ 同义反复提醒（GAP-300）**：%s —— 同一事实的**反复陈述**不应按独立兑现点计数，"
                     "**严格 PF 密度可能虚高**，解读时须对照 `certify.evidence` 逐条看。" %
                     "、".join("动词 `%s` 出现 **%d** 次" % (k, v) for v, k in dups))
    lines.append("**族**：%s。**降级数**：B 层 **%d** 条（`payoff_minor`）。**自证工具** `tools/certify_curve.py`（v1.0）"
                 "｜ **引句指纹** `%s`（任何人可一键复核）。" % ("＋".join(fams), len(B), sha))
    curve = {
        "T": T, "P": P, "F": F, "settle": [n] if n else [],
        "shape": "A 层机器自证（零标记 · 族：%s）" % "＋".join(fams),
        "source": "machine-certified",
        "wide": {"PF": wide, "count": len(wide), "first": (wide[0] if wide else None),
                 "note": "**不计 PF** —— 严格口径 ＋ B 层降级候选的并集，只作对照（§45.12）。"},
        "note": "\n".join(lines),
        "certify": {
            "rule": "§45.12 机器自证入库（GAP-297 … GAP-323）",
            "tool": "tools/certify_curve.py", "version": "v1.0",
            "gate": "tier=A 且 flags=[] 且 说话人属施害方 且 sentence 非空",
            "points_certified": len(pf), "points_demoted": len(B),
            "wide_count": len(wide), "evidence_sha256": sha, "families": fams,
            "dup_verbs": [{"verb": k, "n": v} for v, k in dups],
            "evidence": {str(ep): A[ep]["sentence"] for ep in pf},
        },
    }
    minor = {
        "eps": B, "count": len(B), "source": "machine-certified",
        "note": "**带疑点的 B 层候选**（`imperative` / `hearsay` / `rhetorical` / `abortive` / `no-speaker` / `drift` / `unrealized`）"
                "—— **不计入 PF、不影响段内连续与首兑**，只作**局部桥段与情绪补充**的证据。",
    }
    return (curve, minor, len(wide), (wide[0] if wide else None)), None


def main():
    if len(sys.argv) < 2:
        print(__doc__); return 2
    root = sys.argv[1]
    feed, write, status, rest, a, i = None, False, "built", [], sys.argv[2:], 0
    while i < len(a):
        if a[i] == "--feed":
            feed = a[i + 1]; i += 2
        elif a[i] == "--write":
            write = True; i += 1
        elif a[i] == "--fallback-bounds":
            i += 1
        elif a[i] == "--status":
            status = a[i + 1]; i += 2
        else:
            rest.append(a[i]); i += 1
    dids = rest or sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, "cards", "*.json")))
    ok = bad = 0
    nfirst_bad = 0
    for did in dids:
        cp = os.path.join(root, "cards", did + ".json")
        if not os.path.exists(cp):
            print("%-12s SKIP   无剧卡" % did); bad += 1; continue
        card = json.load(io.open(cp, encoding="utf-8"))
        got, err = build(card, root)
        if got is None:
            print("%-12s SKIP   %s" % (did, err)); bad += 1; continue
        curve, minor, wc, wf = got
        pf = sorted(set(curve["P"]) | set(curve["F"]))
        flag = "**首兑 %s >10**" % pf[0] if pf and pf[0] > 10 else ""
        if flag:
            nfirst_bad += 1
        print("%-12s %-6s 严格 PF %-3d（P%-2d F%-2d）首兑 %-3s ｜ 宽 PF %-3d 首兑W %-3s ｜ 降级B %-3d %s" % (
            did, "WRITE" if write else "DRY", len(pf), len(curve["P"]), len(curve["F"]),
            (pf[0] if pf else "-"), wc, wf, minor["count"], flag))
        ok += 1
        if write:
            card["payoff_curve"] = curve
            card["payoff_minor"] = minor
            card["card_status"] = status          # 旧字段（GAP-222 三代命名遗留）
            card["episodes_status"] = status      # v1.0 修：两口径字段必须同步（GAP-309）
            card["confidence"] = "中"
            card["confidence_note"] = NOTE        # v1.0 修：与 confidence 口径一致（GAP-310）
            pc = card.get("payoff_candidate") or {}
            pc["review"] = "machine-certified"
            pc["certified_by"] = "tools/certify_curve.py v1.0"
            card["payoff_candidate"] = pc
            io.open(cp, "w", encoding="utf-8", newline="\n").write(
                json.dumps(card, ensure_ascii=False, indent=2) + "\n")
    print("\n机器自证：OK %d · SKIP/FAIL %d ｜ **严格首兑 >10 的剧 %d 部**%s" % (
        ok, bad, nfirst_bad, "" if write else "（DryRun 未写入）"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())