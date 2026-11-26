# -*- coding: utf-8 -*-
r"""scan_gap_xref.py —— 「台账 ↔ formula-library §36–§42 快照 ↔ corpus/INDEX.md」三处 GAP 引用对账
（**v1.0 新增 · GAP-428** · 只报差异 · **绝不修改任何文件**）

为什么必须有：`tools/scan_gap_ledger.py` 只扫 `GAP登记.md` 自身，不扫
  ① `references/formula-library.md` 的 **历史快照**（§36 / §36.B–D / §37–§42 · 自 v1.0 起已冻结、只读）
  ② `corpus/INDEX.md` 的 **GAP 引用段**（§9.x 各批登记表）
→ 三处之间的漂移**无人可查**（v1.0 立项自查时确认）。

报三类差异（其余一律不报）：
  A. **台账有 · 快照无 · 且落在冻结区间内（号 ≤ 136）** —— 真差异（快照本应含 1…136）
  B. **快照有 · 台账无** —— 真差异（台账是唯一权威，快照不得多号）
  C. **INDEX 引用了台账里不存在的号** —— 真差异（悬空引用）
另只报**计数**的通告项：
  D. **台账有 · 快照无 · 号 > 136** —— 正常（快照自 v1.0 冻结，此后新增号本就不在快照内）

用法：
    python tools/scan_gap_xref.py <rules_root> [corpus_root]
    python tools/scan_gap_xref.py --selftest

退出码：0 = 无 A/B/C 差异；1 = 有差异；2 = 输入缺失 / 用法错误。
"""
import io, os, re, sys, glob

FLOOR = 136
HDR_SNAP = r"^##\s*三十六"
HDR_SNAP_END = r"^##\s*四十五"


def rd(p):
    return io.open(p, encoding="utf-8", errors="replace").read()


def nums(text):
    """抽出全部 GAP 号（去重 · 升序）"""
    return sorted(set(int(x) for x in re.findall(r"GAP-(\d+)", text)))


def snapshot_span(lines):
    """返回 formula-library 历史快照区间的 [a, b) 行下标；未命中返回 (None, None)"""
    a = b = None
    for i, l in enumerate(lines):
        if a is None and re.match(HDR_SNAP, l):
            a = i
            continue
        if a is not None and re.match(HDR_SNAP_END, l):
            b = i
            break
    return a, b


def classify(led, snap, idx):
    """三处号集合 -> 差异分类"""
    A = sorted(n for n in led if n not in snap and n <= FLOOR)
    B = sorted(n for n in snap if n not in led)
    C = sorted(n for n in idx if n not in led)
    D = sorted(n for n in led if n not in snap and n > FLOOR)
    return {"A": A, "B": B, "C": C, "D": D}


# ============================== selftest ==============================
def selftest():
    ok = 0
    bad = []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            bad.append(name)

    # 1-3 nums()
    chk("nums 基本", nums("GAP-12 GAP-345") == [12, 345])
    chk("nums 去重升序", nums("GAP-9 GAP-2 GAP-9") == [2, 9])
    chk("nums 忽视反引号与中括号", nums("`GAP-428` · [GAP-1]") == [1, 428])
    # 4 无命中
    chk("nums 无命中", nums("无编号") == [])
    # 5-7 snapshot_span()
    L = ["# t", "## 三十六、快照", "| GAP-1 |", "## 三十九、x", "GAP-200", "## 四十五、y", "GAP-999"]
    a, b = snapshot_span(L)
    chk("span 起点", a == 1)
    chk("span 终点", b == 5)
    chk("span 覆盖中间节", nums("\n".join(L[a:b])) == [1, 200])
    # 8 未命中
    chk("span 未命中", snapshot_span(["# a", "# b"]) == (None, None))
    # 9 A 类：台账有 · 快照无 · ≤136
    r = classify({1, 2, 300}, {1, 2, 3, 300}, set())
    chk("A 冻结区间内缺号", r["A"] == [])
    r = classify({1, 2, 99, 300}, {1, 2, 300}, set())
    chk("A 命中 99", r["A"] == [99])
    # 10 B 类：快照有 · 台账无
    r = classify({1, 300}, {1, 300, 77}, set())
    chk("B 命中 77", r["B"] == [77])
    # 11 C 类：INDEX 悬空引用
    r = classify({1, 300}, {1, 300}, {1, 300, 999})
    chk("C 命中 999", r["C"] == [999])
    chk("C 无悬空", classify({1}, {1}, {1})["C"] == [])
    # 12 D 类只报计数（不报为差异）
    r = classify({1, 300, 400}, {1}, set())
    chk("D 只看计数", r["D"] == [300, 400] and r["A"] == [])
    # 13 FLOOR 边界
    r = classify({FLOOR}, {1}, set())
    chk("FLOOR 含端点", r["A"] == [FLOOR])
    r = classify({FLOOR + 1}, {1}, set())
    chk("FLOOR+1 落 D", r["A"] == [] and r["D"] == [FLOOR + 1])
    # 14 混合
    r = classify({1, 50, 200, 429}, {1, 7}, {7, 429, 888})
    chk("混合 A", r["A"] == [50])
    chk("混合 B", r["B"] == [7])
    chk("混合 C", r["C"] == [7, 888])
    chk("混合 D", r["D"] == [200, 429])
    print("== scan_gap_xref --selftest ==")
    print("%d / %d 通过" % (ok, ok + len(bad)))
    for x in bad:
        print("  FAIL", x)
    return 0 if not bad else 1


# ============================== main ==============================
def find_ledger(root):
    c = sorted(glob.glob(os.path.join(root, "*.md")))
    c = [p for p in c if "GAP" in os.path.basename(p)]
    if c:
        return c[0]
    c = sorted(glob.glob(os.path.join(root, "docs", "*.md")))
    c = [p for p in c if "GAP" in os.path.basename(p)]
    return c[0] if c else None


def find_index(root, corpus):
    cands = []
    if corpus:
        cands.append(os.path.join(corpus, "INDEX.md"))
    up = os.path.dirname(os.path.abspath(root))
    cands.append(os.path.join(up, "corpus", "INDEX.md"))
    cands += sorted(glob.glob(os.path.join(up, "corpus-v*", "INDEX.md")))
    for p in cands:
        if os.path.exists(p):
            return p
    return None


def main(argv):
    if "--selftest" in argv:
        return selftest()
    args = [a for a in argv[1:] if not a.startswith("-")]
    if not args:
        print(__doc__)
        return 2
    root = args[0]
    corpus = args[1] if len(args) > 1 else None
    if not os.path.isdir(root):
        print("[FAIL] rules_root 不存在：" + root)
        return 2
    lp = find_ledger(root)
    fp = os.path.join(root, "references", "formula-library.md")
    ip = find_index(root, corpus)
    for tag, p in (("台账", lp), ("公式库", fp), ("INDEX", ip)):
        if not p or not os.path.exists(p):
            print("[FAIL] %s 缺件：%s" % (tag, p))
            return 2

    led = nums(rd(lp))
    flines = rd(fp).split("\n")
    a, b = snapshot_span(flines)
    if a is None:
        print("[FAIL] formula-library 未找到 §三十六 快照起点")
        return 2
    if b is None:
        b = len(flines)
    snap = nums("\n".join(flines[a:b]))
    idx = nums(rd(ip))
    res = classify(led, snap, idx)

    print("== scan_gap_xref（GAP-428 · 三处 GAP 引用对账 · 只报差异不改文件）==")
    print("台账    : %s（%d 个号 · %d…%d）" % (os.path.basename(lp), len(led), led[0], led[-1]))
    print("快照    : references/formula-library.md §三十六…（%d 个号 · %s）" % (len(snap), ("%d…%d" % (snap[0], snap[-1])) if snap else "空"))
    print("INDEX   : %s（%d 个号）" % (os.path.basename(ip), len(idx)))
    print("-" * 62)
    print("[A] 台账有 · 快照无 · 号 ≤ %d（**真差异**）: %d 个 %s" % (FLOOR, len(res["A"]), res["A"] if res["A"] else ""))
    print("[B] 快照有 · 台账无（**真差异**）            : %d 个 %s" % (len(res["B"]), res["B"] if res["B"] else ""))
    print("[C] INDEX 引用台账不存在的号（**真差异**）  : %d 个 %s" % (len(res["C"]), res["C"] if res["C"] else ""))
    print("[D] 台账有 · 快照无 · 号 > %d（正常 · 只计数）: %d 个" % (FLOOR, len(res["D"])))
    n = len(res["A"]) + len(res["B"]) + len(res["C"])
    print("-" * 62)
    print("结论：真差异 %d 条 → %s" % (n, "OK" if n == 0 else "需人工核对（本工具不改文件）"))
    return 0 if n == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
