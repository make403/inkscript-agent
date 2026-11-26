# -*- coding: utf-8 -*-
"""scan_gap_ledger.py -- GAP 台账自检器（v1.0 新增 · GAP-423 / 425）

用途：把 `docs/GAP登记-*.md`（**唯一 GAP 台账**）当成交付物来校验 —— 自动 Agent 读台账做判断前，
      先跑本工具确认「台账本身自洽」。台账的末列在 v1.0 之前是**纯状态**、v1.0 之后常被写成
      **落地描述**；本工具用**分类器**把两种写法都归到可判定的类别上，只对**真·未收口词汇**判 FAIL。

五条检查（§45.63 纪律 1–3 ＋ §45.62）：
  C1 状态合法性 —— 末列不得出现「待评审 / 优先修 / 待并入 / 待做」（v1.0 已逐行收口，共 46 行）；
  C2 双行次序   —— 同号两行 = 登记行 ＋ 结案行，**结案行必须终态**；
  C3 未收口必带处置 —— 分类为「待办 / 待核」者，处置列须有实质文本（不得空、不得只写「见 …」）；
  C4 号域无缺   —— 1 … max 连续；缺号必须全部落在 ALLOWED_HOLES 白名单内；
  C5 同号 ≤2 行 —— 一号三行即 FAIL（会污染「缺口数」统计）。

分类器（classify）· 取值：
  core      已落地 / 部分落地 / 待办 / **待核** / 候选登记 / 驳回      → 合规（6 值枚举）
  legacy    终态-历史（已修 / 已转正文 / 已并入 / 已修补 / 可结案 / 同上 …）
            终态-历史＋待办尾注（「已修（v1.0）· 回填待办」类）        → WARN（写法不规范）
  pending   待办-历史 / 候选登记-历史                                 → WARN
  disp      处置文本（既非状态词、也非状态词尾注）                      → WARN（v1.0+ 批次常见写法）
  illegal   待评审 / 优先修 / 待并入 / 待做                           → **FAIL**

惯例（§零 历史段）：`GAP-1 … GAP-136` 为自公式库迁入的**快照**，**只做 C4/C5**（豁免 C1/C2）；
空号声明行（`| **GAP-a … GAP-b**（…）|`）为**区间声明**，不进号集，只校验其区间 ⊆ ALLOWED_HOLES。

用法：
  python tools/scan_gap_ledger.py <corpus_root|docs_root|ledger.md>
  python tools/scan_gap_ledger.py --selftest
退出码：0 = 通过（可含 WARN）；1 = 有 FAIL；2 = 参数/读文件错误
"""
import io, os, re, sys, glob

ALLOWED_HOLES = set(range(137, 148)) | set(range(562, 569))   # v1.0 / v1.0 登记：未使用空号（§零·补）
CORE = [
    ("已落地",   re.compile(r"^已落地（v[\d.]+[^）]*）$")),
    ("部分落地", re.compile(r"^部分落地（v[\d.]+[^）]*）$")),
    ("待办",     re.compile(r"^待办（P[0-2][^）]*）$")),
    ("待核",     re.compile(r"^待核（[^）]*）$")),
    ("候选登记", re.compile(r"^候选登记$")),
    ("驳回",     re.compile(r"^驳回（非 GAP）$")),
]
TERMINAL_OK = {"已落地", "部分落地", "候选登记", "驳回", "终态-历史", "终态-历史＋待办尾注", "处置文本"}
PENDING     = {"待办", "待核", "待办-历史"}
ILLEGAL_RX  = re.compile(r"待评审|优先修|待并入|待做")
LEGACY_RX   = re.compile(r"^已|^可结案|^同上|已转正文|已修|已落地|已并入|已修补|已升级|已登记|登记（候选）")
ROW = re.compile(r"^\|\s*\*\*(GAP-(\d+))([^*]*)\*\*")
ZERO_HEAD, ZONE_START = "## 零 · 历史段", "## 一、P0"


def strip_md(s):
    return s.replace("**", "").replace("`", "").strip()


def classify(text):
    t = strip_md(text)
    for name, rx in CORE:
        if rx.match(t):
            return name
    if ILLEGAL_RX.search(t):
        return "非法"
    if LEGACY_RX.match(t):
        return "终态-历史＋待办尾注" if ("待办" in t or "待核" in t) else "终态-历史"
    if "待办" in t or "待核" in t:
        return "待办-历史"
    if "候选登记" in t:
        return "候选登记-历史"
    return "处置文本"


def parse(path):
    L = io.open(path, encoding="utf-8").read().split("\n")
    zero_i = next((i for i, x in enumerate(L) if x.startswith(ZERO_HEAD)), -1)
    zone_i = next((i for i, x in enumerate(L) if x.startswith(ZONE_START)), -1)
    assert zero_i >= 0 and zone_i > zero_i, "台账缺少 §零 / §一 段"
    rows, holes = [], []
    for i, ln in enumerate(L):
        m = ROW.match(ln)
        if not m:
            continue
        gid, num, suffix = m.group(1), int(m.group(2)), m.group(3)
        cells = ln.split("|")[1:-1]
        if "…" in suffix or "…" in cells[0]:
            rng = re.findall(r"GAP-(\d+)", cells[0])
            if len(rng) >= 2:
                holes.append((i + 1, int(rng[0]), int(rng[1])))
            continue
        rows.append({"line": i + 1, "id": gid, "num": num,
                     "status": strip_md(cells[-1]), "action": strip_md(cells[-2]) if len(cells) >= 2 else "",
                     "kind": classify(cells[-1]), "legacy": zero_i < i < zone_i})
    return rows, holes


def run(path):
    rows, holes = parse(path)
    by = {}
    for r in rows:
        by.setdefault(r["num"], []).append(r)
    fail, warn, stat = [], [], {}
    for r in rows:
        stat[r["kind"]] = stat.get(r["kind"], 0) + 1
    for n, g in sorted(by.items()):
        if len(g) > 2:
            fail.append((5, "GAP-%03d" % n, "同号 %d 行（上限 2）" % len(g)))
    nums = [r["num"] for r in rows]
    found = sorted(set(range(1, max(nums) + 1)) - set(nums))
    illegal = [n for n in found if n not in ALLOWED_HOLES]
    if illegal:
        fail.append((4, "号域", "缺号 %d 个未经登记：%s" % (len(illegal), illegal[:12])))
    declared = set()
    for _ln, a, b in holes:
        declared |= set(range(a, b + 1))
    if set(found) - declared:
        warn.append((4, "号域", "缺号 %s 未含于任何空号声明行" % sorted(set(found) - declared)[:12]))
    if declared - ALLOWED_HOLES:
        fail.append((4, "空号声明", "声明的空号越界：%s" % sorted(declared - ALLOWED_HOLES)))
    for r in rows:
        if r["legacy"]:
            continue
        if r["kind"] == "非法":
            fail.append((1, r["id"], "未收口状态「%s」（L%d）" % (r["status"][:30], r["line"])))
        elif r["kind"] in PENDING:
            if len(r["action"]) < 8 or r["action"].startswith("见"):
                fail.append((3, r["id"], "未收口须带实质处置文本（现「%s」）" % r["action"][:24]))
        elif r["kind"] in ("终态-历史＋待办尾注", "待办-历史", "候选登记-历史", "处置文本"):
            warn.append((1, r["id"], "%s（L%d）：%s" % (r["kind"], r["line"], r["status"][:26])))
    for n, g in sorted(by.items()):
        if len(g) != 2 or g[0]["legacy"]:
            continue
        first, last = g[0], g[1]
        if last["kind"] not in TERMINAL_OK:
            fail.append((2, "GAP-%03d" % n, "结案行（L%d）非终态：%s" % (last["line"], last["kind"])))
        if first["kind"] in TERMINAL_OK and first["kind"] != "处置文本":
            warn.append((2, "GAP-%03d" % n, "登记行（L%d）已是终态，注意勿重复计数" % first["line"]))
    return rows, holes, fail, warn, stat


SELFTEST = [
    ("core·已落地",       classify("已落地（v1.0）"),                                  "已落地"),
    ("core·部分落地",     classify("部分落地（v1.0 · 余项待办 P2）"),                    "部分落地"),
    ("core·待办",         classify("待办（P1 · 目标 v1.0）"),                           "待办"),
    ("core·待核",         classify("待核（依据缺失 · 目标 v1.0）"),                       "待核"),
    ("core·候选登记",     classify("候选登记"),                                          "候选登记"),
    ("core·驳回",         classify("驳回（非 GAP）"),                                    "驳回"),
    ("illegal·待评审",    classify("待评审（P0）"),                                      "非法"),
    ("illegal·优先修",    classify("优先修"),                                            "非法"),
    ("illegal·待并入",    classify("待并入 v1.0"),                                      "非法"),
    ("illegal·待做",      classify("待做（下一批）"),                                     "非法"),
    ("legacy·已修",       classify("已修（v1.0）"),                                     "终态-历史"),
    ("legacy·已转正文",   classify("已转正文（v1.0）"),                                  "终态-历史"),
    ("legacy·已并入",     classify("已并入 v1.0（v1.0 追认）"),                          "终态-历史"),
    ("legacy·可结案",     classify("可结案"),                                            "终态-历史"),
    ("legacy·回填待办",   classify("已修（v1.0）· 回填待办"),                             "终态-历史＋待办尾注"),
    ("disp·处置文本",     classify("落地：首部 = D-HG-024《绝色美人谋》→ D-HG-042 改判 第 2 部依据"), "处置文本"),
    ("disp·同上",         classify("同上"),                                              "终态-历史"),
    ("md·去星号",         classify("**已落地（v1.0）**"),                                "已落地"),
    ("md·去反引号",       classify("`待办（P2 · 目标 v1.0）`"),                          "待办"),
    ("md·空串",           classify(""),                                                  "处置文本"),
    ("row·裸号",          bool(ROW.match("| **GAP-246** | x | y |")),                     True),
    ("row·带名称后缀",    bool(ROW.match("| **GAP-142 结案材料** | x |")),                 True),
    ("row·区间声明",      ROW.match("| **GAP-137 … GAP-147**（x） | y |").group(2),        "137"),
    ("holes·18 个",       len(ALLOWED_HOLES),                                            18),
    ("holes·148 不是空号", 148 in ALLOWED_HOLES,                                          False),
    ("holes·136 不是空号", 136 in ALLOWED_HOLES,                                          False),
]


def selftest():
    bad = 0
    print("---- scan_gap_ledger · --selftest ----")
    for i, (name, got, want) in enumerate(SELFTEST, 1):
        ok = (got == want)
        bad += (not ok)
        print("  %2d. %-18s got=%-24s want=%-24s %s"
              % (i, name, repr(got)[:24], repr(want)[:24], "OK" if ok else "FAIL"))
    print("  --selftest：%d / %d 通过" % (len(SELFTEST) - bad, len(SELFTEST)))
    return 0 if bad == 0 else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__); return 2
    p = args[0]
    if os.path.isdir(p):
        hits = glob.glob(os.path.join(p, "**", "GAP登记*.md"), recursive=True)
        if not hits:
            print("[!] 未找到台账：%s" % p); return 2
        p = sorted(hits)[-1]
    if not os.path.exists(p):
        print("[!] 台账不存在：%s" % p); return 2
    rows, holes, fail, warn, stat = run(p)
    nums = [r["num"] for r in rows]
    print("=== scan_gap_ledger · %s ===" % os.path.basename(p))
    print("行 %d · 唯一号 %d · 号域 %d…%d · 空号声明行 %d · 白名单空号 %d"
          % (len(rows), len(set(nums)), min(nums), max(nums), len(holes), len(ALLOWED_HOLES)))
    print("分类分布：%s" % " ｜ ".join("%s=%d" % kv for kv in sorted(stat.items())))
    print("---- FAIL（%d）----" % len(fail))
    for c, gid, msg in fail[:60]:
        print("  [C%d] %-10s %s" % (c, gid, msg))
    print("---- WARN（%d · 登记不判错）----" % len(warn))
    for c, gid, msg in warn[:12]:
        print("  [C%d] %-10s %s" % (c, gid, msg))
    if len(warn) > 12:
        print("  … 另 %d 条同类 WARN" % (len(warn) - 12))
    print("结论：FAIL %d · WARN %d ｜ %s" % (len(fail), len(warn), "通过" if not fail else "未通过"))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
