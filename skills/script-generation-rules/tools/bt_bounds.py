# -*- coding: utf-8 -*-
"""bt_bounds(N) —— BT 七段段界唯一实现（v1.0 · GAP-172 + GAP-193）。

纪律：
  1) 机器卡与人工卡必须调用本函数，禁止各自实现；
  2) 半值一律向上 floor(x + 0.5)，禁止用 round()（Python round 是 banker 舍入，
     62 × 0.75 = 46.5 → round() = 46 而 floor(x+0.5) = 47，会跨实现偏移 1 集）；
  3) N > 100 沿用 100 集档界，仅把 BT7 末段延长到 N（末段封顶）；
  4) 全段各须 ≥ 2 集（v1.0 由「仅 BT1/BT2」扩为「BT1–BT7 一律」），
     靠向右吸收满足；被吸收掉的段界须记入 beat_adjust_log，不得静默丢弃。
"""

import math

BASE = (3, 10, 21, 42, 62, 83)


def bt_bounds(N):
    """返回七段末集列表 [e1..e7]。"""
    if N < 12:
        raise ValueError("N < 12 不适用七段结构（样本须标 out_of_range_low 并登记）")
    rnd = lambda x: int(math.floor(x + 0.5))
    if N <= 100:
        c = N / 100.0
        e = [rnd(b * c) for b in BASE] + [N]
    else:
        e = list(BASE) + [N]
    e[0] = max(2, min(e[0], N))
    for i in range(1, 7):
        e[i] = max(e[i - 1] + 2, e[i])
    e[6] = min(e[6], N)
    if e[6] < e[5] + 2 and N >= 12:
        e[6] = N
    return e


def bt_bounds_with_log(N):
    """返回 (段界, 调整记录) —— 调整记录供剧卡 beat_adjust_log 使用。"""
    raw = [int(math.floor(b * (N / 100.0) + 0.5)) for b in BASE] + [N] if N <= 100 else list(BASE) + [N]
    fixed = bt_bounds(N)
    log = []
    for i, (a, b) in enumerate(zip(raw, fixed)):
        if a != b:
            log.append({"bt": i + 1, "raw": a, "final": b})
    return fixed, log


REGRESSION = {100: [3, 10, 21, 42, 62, 83, 100], 80: [2, 8, 17, 34, 50, 66, 80],
              75: [2, 8, 16, 32, 47, 62, 75], 58: [2, 6, 12, 24, 36, 48, 58],
              104: [3, 10, 21, 42, 62, 83, 104], 26: [2, 4, 6, 11, 16, 22, 26],
              24: [2, 4, 6, 10, 15, 20, 24], 120: [3, 10, 21, 42, 62, 83, 120]}


def _selftest():
    bad = []
    for N, want in sorted(REGRESSION.items()):
        got = bt_bounds(N)
        if got != want:
            bad.append("N=%s 期望 %s 实得 %s" % (N, want, got))
    print("bt_bounds 回归: %d/%d 通过" % (len(REGRESSION) - len(bad), len(REGRESSION)))
    for b in bad:
        print("  ✗ " + b)
    return not bad


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(0 if _selftest() else 1)
