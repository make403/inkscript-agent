# -*- coding: utf-8 -*-
r"""feed_path.py —— 源文目录解析的**唯一实现**（v1.0 新增 · GAP-313 / GAP-314）

源文（`*.clean.txt`）在历史上落盘于**多批 feed**，同一部剧的 `source_file` 只存在于其中一批：

    work\_feed-20260923    F01–F12
    work\_feed-20260923b   G01–G15
    work\_feed-20260923c   K01–K06 / S01–S02
    work\_feed-20260923d   T01–T14

**闸门口径（唯一）**：
  1) 显式 `--feed <dir>`（**可重复**）→ 只用给出的目录，**按给出顺序**；
  2) 未给出时 → 聚合 `corpus_root` 同级的**全部 `_feed-*` 目录**（字典序）；
  3) 仍找不到 → 记「源文不可得」→ 闸门判 **SKIP**（不是 FAIL）。

纪律：
  * `verify_epnum` / `verify_scenes` / `verify_payoff` **一律调用本模块**，禁止各自实现 ——
    否则同一张卡在不同闸门下的 SKIP / FAIL 口径会分叉（GAP-313）。
  * 只解析**目录**，不猜文件名；找不到就是找不到，**不得伪造证据路径**。
"""
import os, glob

PREFIX = "_feed-"


def resolve_feeds(corpus_root, given=None):
    """返回 feed 目录列表（去重 · 保序）。"""
    if given:
        out = []
        for d in given:
            if d and d not in out:
                out.append(d)
        return out
    parent = os.path.dirname(os.path.abspath(corpus_root))
    return sorted(d for d in glob.glob(os.path.join(parent, PREFIX + "*")) if os.path.isdir(d))


def find_source(corpus_root, source_file, given=None):
    """返回 (绝对路径 or None, 命中目录 or None)。"""
    if not source_file:
        return None, None
    for d in resolve_feeds(corpus_root, given):
        p = os.path.join(d, source_file)
        if os.path.exists(p):
            return p, d
    return None, None


def feed_label(corpus_root, given=None):
    """给人看的 feed 摘要（用于 SKIP 行说明口径）。"""
    fs = resolve_feeds(corpus_root, given)
    if not fs:
        return "无 _feed-* 目录"
    return " ＋ ".join(os.path.basename(d) for d in fs)
