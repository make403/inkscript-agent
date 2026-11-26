# -*- coding: utf-8 -*-
"""card_bounds(N, platform[, first_card][, cards]) —— 卡段（按平台付费卡点切批）段界唯一实现。

口径（用户裁定 2026-10-13 · 生成侧；**2026-10-16 修订**）：
  剧本正文按【卡段】分批交付 —— 第一批 = 一卡段，第二批 = 二卡段，依次类推。
  批次边界一律落在卡点集上；批内不拆、批间不叠、连续覆盖 1…N。

★★ 一卡卡点 = **剧情锚点优先**（v1.0 · `GAP-739` · 用户裁定 2026-10-16）★★
  用户原话：「**卡点是根据节奏来的，不是每一部的卡点都在第八集** —— 换成按照
  剧情走向和节奏以及高潮点、钩子来自动设置一卡的卡点」。
  → 本脚本的平台值只是「**建议区间内的占位默认**」，**不是生成时照抄的值**。
  → 生成侧正确顺序：① 先在分集大纲里**按剧情算出**一卡应是哪一集（= 本剧第一个
     「谷底 ＋ 反转变量已入画」的大高潮位集尾，且末镜过 `CH75` 三要件）→ ② 把它作为
     `--first-card` 传进来 → ③ 用 `check_first_card()` 校验是否落在平台建议区间内。
  → 判据落在硬红线 **`CH89` 一卡锚点闸**：**直接取平台默认值当一卡 = 不通过**。
  → **区间（v1.0 放宽）**：视频号 **EP6–EP13**（原 EP8–EP10 · 用户裁定 2026-10-16）· 红果 EP11 · 小程序 EP3。

平台表（`formula-library §9.3` · 卡点不缩放 —— 与 BT 段界互不换算）：
  平台    一卡建议区间   占位默认         之后步进   来源
  视频号  EP6–EP13       9（免费段 1–8）  6（推定）  公司口径 · 2026-10-16 用户裁定（放宽）· 非语料实证
  红果    EP11（固定）   11               10        已由 D-HG-005 实测证实
  小程序  EP3（固定）    3                6         （20 集档 = 3 集步进，须在剧卡 paywall_step 登记偏离）

纪律：
  1) 机器卡与人工排批必须调用本函数，禁止各自实现；
  2) 末批封顶到 N（最后一个卡点集可能落不到 N 上，须把 N 补成末段末集）；
  3) 段界必须满足：首段起点 = 1、相邻段无缝、末段终点 = N、无重叠 —— _selftest() 全量断言；
  4) **生成侧不得省略 `first_card`** —— 省略即等于「照抄平台默认」，须按 `CH89` 登记理由。
"""

PLATFORMS = {
    "视频号": {"free": 8, "step": 6},
    "红果": {"free": 10, "step": 10},
    "小程序": {"free": 2, "step": 6},
}
# 一卡建议区间（v1.0 新增）：单点区间 = 平台 / 实证固定；区间值 = 由剧情在区间内自选
FIRST_RANGE = {
    "视频号": (6, 13),   # 用户裁定区间· 非语料实证
    "红果": (11, 11),    # D-HG-005 实测
    "小程序": (3, 3),
}
FIRST_RANGE_NOTE = {
    "视频号": "公司口径 · 2026-10-16 用户裁定（区间放宽）· 非语料实证（区间内由剧情定）",
    "红果": "D-HG-005 实测固定值",
    "小程序": "平台默认固定值",
}
ALIAS = {"shipinhao": "视频号", "video": "视频号",
         "hongguo": "红果", "card10": "红果",
         "miniapp": "小程序"}


def _norm(platform):
    if platform in PLATFORMS:
        return platform
    key = str(platform).strip().lower()
    if key in ALIAS:
        return ALIAS[key]
    raise ValueError("未知平台：%s（可用：视频号 / 红果 / 小程序）" % platform)


def check_first_card(c, platform="视频号"):
    """校验一卡集号是否落在平台建议区间。返回 (ok, 说明)。CH89 用。"""
    pf = _norm(platform)
    lo, hi = FIRST_RANGE[pf]
    c = int(c)
    if lo == hi:
        if c == lo:
            return True, "= 平台固定值 EP%d（%s）" % (lo, FIRST_RANGE_NOTE[pf])
        return False, "须为 EP%d（%s）· 实得 EP%d" % (lo, FIRST_RANGE_NOTE[pf], c)
    if lo <= c <= hi:
        return True, "落在建议区间 EP%d–EP%d ✓" % (lo, hi)
    return False, ("落在建议区间 EP%d–EP%d 之外（实得 EP%d）→ 须在分集大纲写明"
                   "【区间外理由】并登记（`CH89`）" % (lo, hi, c))


def card_points(N, platform="视频号", first_card=None, cards=None):
    """返回卡点集列表 [c1, c2, ...]；末位恒为 N（末批封顶）。

    cards       —— 显式卡点集（优先级最高 · 剧情逐卡锚点）；
    first_card  —— 只显式给一卡，其余按平台步进推（**生成侧推荐用法**）；
    都不给      —— 用平台占位默认（= 照抄平台值，须按 `CH89` 登记理由）。
    """
    N = int(N)
    if N < 1:
        raise ValueError("N < 1 无卡段可切")
    pf = _norm(platform)
    cfg = PLATFORMS[pf]

    if cards:
        pts = sorted(set(int(x) for x in cards))
        if not pts:
            raise ValueError("cards 为空")
        for p in pts:
            if p < 1 or p > N:
                raise ValueError("卡点集越界：%d（须落在 1…%d）" % (p, N))
        if pts[-1] != N:
            pts.append(N)
        return pts

    c = int(first_card) if first_card else cfg["free"] + 1
    if c < 1:
        raise ValueError("first_card < 1：%s" % first_card)
    pts = []
    while c < N:
        pts.append(c)
        c += cfg["step"]
    pts.append(N)
    return pts


def card_bounds(N, platform="视频号", first_card=None, cards=None):
    """返回 [(起, 止), ...]（1-based · 逐段连续覆盖 1…N）。"""
    segs = []
    s = 1
    for e in card_points(N, platform, first_card=first_card, cards=cards):
        segs.append((s, e))
        s = e + 1
    return segs


def card_name(k):
    """第 k 批的名称：1 = 一卡段，2 = 二卡段 …"""
    cn = "一二三四五六七八九十"
    if 1 <= k <= 10:
        return cn[k - 1] + "卡段"
    return "%d 卡段" % k


REGRESSION = {
    ("视频号", 45): [(1, 9), (10, 15), (16, 21), (22, 27), (28, 33), (34, 39), (40, 45)],
    ("视频号", 9): [(1, 9)],
    ("视频号", 5): [(1, 5)],
    ("视频号", 66): [(1, 9), (10, 15), (16, 21), (22, 27), (28, 33), (34, 39), (40, 45), (46, 51), (52, 57), (58, 63), (64, 66)],
    ("红果", 45): [(1, 11), (12, 21), (22, 31), (32, 41), (42, 45)],
    ("红果", 11): [(1, 11)],
    ("小程序", 45): [(1, 3), (4, 9), (10, 15), (16, 21), (22, 27), (28, 33), (34, 39), (40, 45)],
    ("小程序", 3): [(1, 3)],
}

# v1.0 新增：剧情锚点用例（一卡在裁定区间内自选）
ANCHOR_CASES = [
    ("视频号", 45, 8, [(1, 8), (9, 14), (15, 20), (21, 26), (27, 32), (33, 38), (39, 44), (45, 45)]),
    ("视频号", 45, 10, [(1, 10), (11, 16), (17, 22), (23, 28), (29, 34), (35, 40), (41, 45)]),
    ("视频号", 51, 8, [(1, 8), (9, 14), (15, 20), (21, 26), (27, 32), (33, 38), (39, 44), (45, 50), (51, 51)]),
]


def coverage_ok(N, platform, first_card=None, cards=None):
    segs = card_bounds(N, platform, first_card=first_card, cards=cards)
    if not segs or segs[0][0] != 1 or segs[-1][1] != N:
        return False
    for (s1, e1), (s2, e2) in zip(segs, segs[1:]):
        if s1 > e1 or s2 != e1 + 1:
            return False
    return True


def _selftest():
    bad = []
    for (pf, N), want in sorted(REGRESSION.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        got = card_bounds(N, pf)
        if got != want:
            bad.append("%s N=%s 期望 %s 实得 %s" % (pf, N, want, got))
    for pf in PLATFORMS:
        for N in list(range(1, 200)) + [240, 300]:
            if not coverage_ok(N, pf):
                bad.append("%s N=%s 覆盖不连续：%s" % (pf, N, card_bounds(N, pf)))
    # v1.0：剧情锚点路径
    for pf, N, fc, want in ANCHOR_CASES:
        got = card_bounds(N, pf, first_card=fc)
        if got != want:
            bad.append("锚点 %s N=%s 一卡=%s 期望 %s 实得 %s" % (pf, N, fc, want, got))
        if not coverage_ok(N, pf, first_card=fc):
            bad.append("锚点 %s N=%s 一卡=%s 覆盖不连续" % (pf, N, fc))
    # 显式 cards 路径 + 越界防护
    if card_points(45, "视频号", cards=[9, 20, 45]) != [9, 20, 45]:
        bad.append("cards 显式路径异常：" + str(card_points(45, "视频号", cards=[9, 20, 45])))
    try:
        card_points(45, "视频号", cards=[9, 99]); bad.append("cards 越界未报错")
    except ValueError:
        pass
    # 区间校验
    if not check_first_card(6, "视频号")[0] or not check_first_card(13, "视频号")[0]:
        bad.append("视频号 EP6 / EP13 应判在区间内")
    if check_first_card(5, "视频号")[0] or check_first_card(14, "视频号")[0]:
        bad.append("视频号 EP5 / EP14 应判区间外")
    if not check_first_card(11, "红果")[0] or check_first_card(9, "红果")[0]:
        bad.append("红果固定 EP11 判定异常")
    anchor_ok = not [b for b in bad if b.startswith("锚点")]
    print("card_bounds 回归: %d/%d 通过（含 1-199 / 240 / 300 全平台覆盖 ＋ 剧情锚点 %d 例%s ＋ 区间校验）"
          % (len(REGRESSION) - len([b for b in bad if "覆盖" not in b]), len(REGRESSION),
             len(ANCHOR_CASES), " 全过" if anchor_ok else " 有失败"))
    for b in bad[:20]:
        print("  x " + b)
    return not bad


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--selftest" in sys.argv or len(sys.argv) == 1:
        raise SystemExit(0 if _selftest() else 1)
    N = int(sys.argv[1])
    pf = "视频号"
    if "--platform" in sys.argv:
        pf = sys.argv[sys.argv.index("--platform") + 1]
    fc = None
    if "--first-card" in sys.argv:
        fc = int(sys.argv[sys.argv.index("--first-card") + 1])
    cards = None
    if "--cards" in sys.argv:
        cards = [int(x) for x in sys.argv[sys.argv.index("--cards") + 1].replace("\uff0c", ",").split(",") if x.strip()]
    print("平台=%s  总集数=%d" % (pf, N))
    lo, hi = FIRST_RANGE[_norm(pf)]
    if cards:
        print("卡点来源：**显式卡点集**（剧情逐卡锚点）: " + " / ".join(str(x) for x in cards))
    elif fc:
        ok, msg = check_first_card(fc, pf)
        print("卡点来源：**剧情锚点**（一卡 = EP%d）· 区间校验：%s %s" % (fc, "通过" if ok else "不通过", msg))
    else:
        print("卡点来源：**平台占位默认**（一卡 = EP%d）⚠ 未给 --first-card = 照抄平台值，须按 `CH89` 登记理由"
              % (PLATFORMS[_norm(pf)]["free"] + 1))
    print("一卡建议区间：EP%d–EP%d（%s）" % (lo, hi, FIRST_RANGE_NOTE[_norm(pf)]))
    print("卡点集：" + " / ".join(str(x) for x in card_points(N, pf, first_card=fc, cards=cards)))
    for i, (s, e) in enumerate(card_bounds(N, pf, first_card=fc, cards=cards), 1):
        print("  第 %d 批（%s）：EP%d-EP%d（%d 集）" % (i, card_name(i), s, e, e - s + 1))
