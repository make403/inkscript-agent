# -*- coding: utf-8 -*-
r"""verify_payoff.py —— 兑现点（P/F）与 `payoff_curve` 对账闸门（v1.0 · GAP-284 … GAP-301 / GAP-313 / GAP-314 / GAP-316 / GAP-317）

用途：§42.6 升级门槛 条件 3 的第 4 个抽核项（**兑现点 P/F**）的**可执行件**。

检查项：
  S0 `payoff_curve` 字段齐备（T / P / F / settle 均为整数数组）
  S1 每个 P/F 集号在 [1, N] 内；`source = machine-certified` 时**另须**源文命中兑现词
     （用**剧卡 `PH_main` 指示的族**词表 · §45.10）→ 附引句。
     **`source = human-verified` 不适用词表口径**（GAP-319）：老卡的 P/F 是人工按**剧情语义**
     标的「局部追悔动作」（如「替她定责」「电影票」），天然超出现行五族词表 → 只记说明、不判 FAIL。
  S2 `note` 内 BTn 的「段内连续」值 == 由 P/F 重算值（口径同 `verify_built.py` ③）
  S3 `note` 内**规范声明**的 `PF = n` == len(P) + len(F)（**v1.0 收窄** · 见下）
  S4 首兑 = min(P ∪ F)：硬线 ≤ 10 —— **入库样本默认只记「提醒」**（§33.2 ① 只约束**生成侧新稿**）
  S5 复合口径禁令：note 出现「PF（含 T）」「PF（含 settle）」类写法 → FAIL
  S6 `payoff_source` ∈ {none, machine-candidate, machine-certified, human-verified}；
     **= machine-candidate 时整部不得判达标**（只作候选）
  S7 **候选 != 曲线（GAP-289）**：曲线非空时 `source` 必须 ∈ {human-verified, machine-certified}
  S8 **机器自证**（GAP-297 … GAP-300 · `machine-certified` 专用 · 六要件见 §45.12）
  S9 段界唯一口径（GAP-301）：S2 段划分与 `verify_built.py` ③ 同源

**适用范围（v1.0 · GAP-313 · 与 `verify_built` / `verify_epnum` / `verify_scenes` 统一）**
  * 无剧卡 → SKIP。
  * `payoff_curve` **缺键 / None**：`card_status` 达**入库深度**（`built` / `machine-built` /
    `machine-certified`）→ FAIL（入库样本必须有曲线）；否则 → **SKIP「未达入库深度」**。
    旧版对全部 48 部一律判 FAIL（34 部误判）。
  * `payoff_curve` 为 **`list` / `str` 历史格式**（GAP-317）→ **SKIP「历史格式」**（不判 FAIL）。
  * **源文不可得** → **SKIP**（口径与 `verify_epnum` / `verify_scenes` 一致；旧版判 FAIL）。

**源文目录（v1.0 · GAP-313 / GAP-314）**
  `--feed <dir>` **可重复**；缺省时由 `feed_path.py` 聚合 corpus 同级**全部 `_feed-*`**。
  旧版写死单目录 → G/S 批源文一律「不可得」。

**S3 收窄（v1.0 · GAP-316）**
  旧版 `PF\s*=\s*(\d+)` 会把**假设句**（如 D-HG-035 note 的
  「若全计则 PF = 9 > 5，会反被判兑现过密」）当成曲线自述 → 误判。
  新版只认**规范声明**：`PF = P n ＋ F n = m` 或 `PF = m`，取**首个非假设性**命中
  （前 24 字符含 `若` / `则` / `全计` / `假` 的跳过）。

用法：
    python verify_payoff.py <corpus_root> [--feed <dir>]... [--strict-first] [--fallback-bounds] [drama_id ...]
退出码：0 = 无 FAIL；1 = 存在 FAIL
"""
import io, os, re, sys, glob, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_payoff import split_source, scan_block_form, forms_of, cast, effective_cast
from bt_bounds import bt_bounds
from feed_path import find_source, feed_label

STRICT_FIRST = "--strict-first" in sys.argv
FALLBACK = "--fallback-bounds" in sys.argv

NAMES = ["BT1", "BT2", "BT3", "BT4", "BT5", "BT6", "BT7"]
DEEP = ("built", "machine-built", "machine-certified")
OK_SRC = ("none", "machine-candidate", "machine-certified", "human-verified")
CURVE_SRC = ("human-verified", "machine-certified")
CERT_EPS = ("F", "P")

PF_DECL = re.compile(r"PF\s*=\s*(?:P\s*\d+\s*[\uFF0B+]\s*F\s*\d+\s*=\s*)?\*{0,2}(\d+)")


def note_pf(note):
    """取 note 内**规范声明**的 PF 计数（跳过假设句）。取不到 → None。"""
    for m in PF_DECL.finditer(note or ""):
        pre = (note or "")[max(0, m.start() - 24):m.start()]
        if any(w in pre for w in ("若", "则", "全计", "假")):
            continue
        return int(m.group(1))
    return None


def curve_source(card, pc):
    """解析曲线来源 → (值, 说明)。缺 `source` 而 `validator` 为人工核过 → 视同 human-verified。"""
    v = pc.get("source") or card.get("payoff_source")
    if v:
        return v, ""
    val = str(card.get("validator") or "")
    if val.startswith("human-v"):
        return "human-verified", "source 缺 · 依 validator=%s 视同 human-verified（GAP-314 · 建议回填）" % val
    return "none", ""


def max_run(eps, pf):
    cur, best = 0, 0
    for x in eps:
        if x in pf:
            cur = 0
        else:
            cur += 1
            best = max(best, cur)
    return best


def segments_of(root, card, n, fallback=False):
    """段划分的**唯一口径**（GAP-301）：优先集卡 `bt` 标签；缺则 `bt_bounds`。
    `--fallback-bounds` = 强制 `bt_bounds`（GAP-315）。"""
    seg = {}
    if not fallback:
        epf = os.path.join(root, "episodes", (card.get("drama_id") or "") + ".episodes.json")
        if os.path.exists(epf):
            cards = (json.load(io.open(epf, encoding="utf-8")) or {}).get("cards") or []
            for c in cards:
                if c.get("bt") in NAMES and isinstance(c.get("ep"), int):
                    seg.setdefault(c["bt"], []).append(c["ep"])
            if seg:
                return {nm: sorted(seg[nm]) for nm in NAMES if seg.get(nm)}
    bounds = bt_bounds(n)
    cur = []
    for ep in range(1, n + 1):
        cur.append(ep)
        if ep in bounds:
            seg[NAMES[bounds.index(ep)]] = list(cur)
            cur = []
    return seg


def check(root, feeds, did):
    cp = os.path.join(root, "cards", did + ".json")
    if not os.path.exists(cp):
        return did, "SKIP", ["无剧卡"]
    c = json.load(io.open(cp, encoding="utf-8"))
    pc = c.get("payoff_curve")
    deep = str(c.get("card_status") or "") in DEEP
    if pc is None:
        if deep:
            return did, "FAIL", ["S0 缺 payoff_curve（入库深度 %s 必须有曲线）" % c.get("card_status")]
        return did, "SKIP", ["未达入库深度（card_status=%s）· 曲线未建" % c.get("card_status")]
    if not isinstance(pc, dict):
        return did, "SKIP", ["S0 payoff_curve 为 %s 形态（历史格式 · GAP-317）· 不判" % type(pc).__name__]

    issues, warns, infos = [], [], []
    for k in ("T", "P", "F", "settle"):
        v = pc.get(k)
        if not isinstance(v, list) or any(not isinstance(x, int) for x in v):
            issues.append("S0 %s 非整数数组" % k)
    src_kind, src_note = curve_source(c, pc)
    if src_note:
        infos.append(src_note)
    if src_kind not in OK_SRC:
        issues.append("S6 payoff_source 非法值 %r" % src_kind)
    nonempty = any(pc.get(k) for k in ("T", "P", "F", "settle"))
    if nonempty and src_kind not in CURVE_SRC:
        issues.append("S7 payoff_curve 非空但 source=%s（原始候选不得入曲线 · GAP-289）" % src_kind)
    n = c.get("episodes_total") or 0
    pf = sorted(set(pc.get("P") or []) | set(pc.get("F") or []))
    if src_kind == "machine-certified":
        pcan = c.get("payoff_candidate") or {}
        Amap = {}
        for p in list(pcan.get("points") or []) + list(pcan.get("X") or []):
            if p.get("tier") == "A" and p.get("level") in CERT_EPS and isinstance(p.get("ep"), int):
                Amap.setdefault(p["ep"], p)
        miss = [ep for ep in pf if ep not in Amap]
        flagged = [ep for ep in pf if ep in Amap and (Amap[ep].get("flags") or [])]
        noev = [ep for ep in pf if ep in Amap and not (Amap[ep].get("sentence") or "").strip()]
        if miss:
            issues.append("S8 曲线点无 A 层候选：%s" % miss[:6])
        if flagged:
            issues.append("S8 A 层候选带 flags：%s" % flagged[:6])
        if noev:
            issues.append("S8 曲线点缺源文引句：%s" % noev[:6])
        if (pcan.get("review") or "") != "machine-certified":
            issues.append("S8 候选 review=%r ≠ machine-certified" % pcan.get("review"))
        if not isinstance(c.get("payoff_minor"), dict):
            issues.append("S8 缺 payoff_minor（B 层须降级留档）")
        if not (pc.get("certify") or {}).get("evidence_sha256"):
            issues.append("S8 缺 certify.evidence_sha256（不可复核）")
        if not isinstance((pc.get("wide") or {}).get("PF"), list):
            issues.append("S8 缺 wide 宽口径（双口径 · §45.12）")

    note = pc.get("note") or ""
    if re.search(r"PF\s*[\uFF08(]\s*含", note):
        issues.append("S5 复合口径（PF 含 T/settle）")
    if pf:
        src_path, hit_dir = find_source(root, c.get("source_file"), feeds)
        if src_path is None:
            if issues:
                return did, "FAIL", issues + ["SKIP-S1 源文不可得（%s · 已判出的问题仍报）" % (c.get("source_file") or "无 source_file")]
            return did, "SKIP", ["源文不可得（%s · feed=%s）" % (c.get("source_file") or "无 source_file", feed_label(root, feeds))]
        oob = [ep for ep in pf if ep < 1 or ep > n]
        if oob:
            issues.append("S1 集号越界：%s" % oob[:6])
        if src_kind == "machine-certified":
            blocks = split_source(src_path)
            hero, others, VA, OA, CR, DG, HM = effective_cast(c)   # v1.0 · GAP-426：与主链同源
            miss = []
            for ep in pf:
                txt = blocks.get(ep)
                if not txt:
                    miss.append("%d 源块缺失" % ep)
                    continue
                hits = []
                for fm in forms_of(c):
                    hits += scan_block_form(txt, hero, others, fm, va=VA, dg=DG)   # v1.0 · GAP-426：透传指代表 / 方向闸门
                if not any(h["level"] in ("F", "P") for h in hits):
                    miss.append("%d 源文无兑现词命中（族：%s）" % (ep, "＋".join(forms_of(c))))
            if miss:
                issues.append("S1 无证据点：%s" % ", ".join(miss[:6]))
        else:
            infos.append("S1 词表口径**不适用于** source=%s（GAP-319）：该卡 P/F 按人工核目的**剧情语义**记录在 note，超出现行五族词表" % src_kind)
        seg = segments_of(root, c, n, FALLBACK)
        for nm in NAMES:
            if not seg.get(nm):
                continue
            mx = max_run(seg[nm], set(pf))
            m = re.search(re.escape(nm) + r"\s*(\d+)\s*/\s*\d+", note)
            if m and int(m.group(1)) != mx:
                issues.append("S2 note %s 段内连续=%s ≠ 重算=%s" % (nm, m.group(1), mx))
        dec = note_pf(note)
        if dec is not None and dec != len(pf):
            issues.append("S3 note PF=%d ≠ len(P)+len(F)=%d" % (dec, len(pf)))
        m = re.search(r"首兑[^\d]{0,6}(\d+)", note)
        if m and int(m.group(1)) != pf[0]:
            issues.append("S4 note 首兑=%s ≠ 实际=%d" % (m.group(1), pf[0]))
        if pf[0] > 10:
            msg = "S4 首兑 %d > 10" % pf[0]
            if STRICT_FIRST:
                issues.append(msg + "（**--strict-first**：生成侧新稿 → 判违规 · §33.2 ①）")
            else:
                warns.append(msg + "（**提醒** · 入库样本默认**不判违规** · §33.2 ① 只约束生成侧新稿）")
    else:
        infos.append("曲线无 P/F · 全部一致性检查不适用")
    extra = warns + infos
    if src_kind == "machine-candidate":
        extra.append("候选 · 不得判达标（payoff_source=%s）" % src_kind)
    return did, ("FAIL" if issues else "OK"), issues + extra


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = sys.argv[1]
    a, feeds, rest, i = sys.argv[2:], [], [], 0
    while i < len(a):
        if a[i] == "--feed" and i + 1 < len(a):
            feeds.append(a[i + 1])
            i += 2
        elif a[i] in ("--strict-first", "--fallback-bounds"):
            i += 1
        else:
            rest.append(a[i])
            i += 1
    dids = rest or sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, "cards", "*.json")))
    if not feeds:
        feeds = None
    ok = bad = skip = 0
    for did in dids:
        d, st, iss = check(root, feeds, did)
        print("%-12s %-5s %s" % (d, st, " | ".join(iss)))
        if st == "FAIL":
            bad += 1
        elif st == "SKIP":
            skip += 1
        else:
            ok += 1
    print()
    print("兑现点对账：OK %d · FAIL %d · SKIP %d" % (ok, bad, skip))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())