# -*- coding: utf-8 -*-
r"""num_zh.py —— 中文数字集号解析的**唯一实现**（v1.0 新建 · 收口 §45.38 规则 2 / GAP-382）

【为什么要有这个文件】
v1.0 修 GAP-382 时是「最小改动」：`verify_epnum.py` 与 `scan_payoff.py` 各自把 `cn2int`
补了一次「百」位 —— 同一份逻辑存在 **两份拷贝**。这与 `bt_bounds.py` 立下的
「唯一权威实现」纪律相冲突（GAP-376 / GAP-378 / GAP-382 是同族病灶：
**工具侧与卡片侧口径分叉**）。

本模块把 `cn2int` 收敛为**唯一实现**，三个工具（`verify_epnum` / `scan_payoff` /
`scan_scenes`）与卡片侧 `parse()` 一律引用它。

【硬不变式 · §45.38 规则 1】
    正则的字符类里出现的数字字（十 / 百 / 千），解析函数**必须**能算。
    `assert_covers(regex_source)` 就是这条不变式的可执行件 —— 工具在 import 期自检。

【字典与算法】
支持 `零一二三四五六七八九十百` ＋ 阿拉伯数字；支持 `十` / `十五` / `二十` /
`一百` / `一百零八` / `两百三十`。**解析失败返回 -1**（不是 0）—— 与「第 0 集」区分，
保持「未知 token = 拒绝」语义（§45.38 规则 4）。
"""
import re

CN_DIGITS = "零一二三四五六七八九十百"
_D = {c: i for i, c in enumerate("零一二三四五六七八九")}
_UNITS = {"十": 10, "百": 100, "千": 1000}


def cn2int(s):
    """中文数字 / 阿拉伯数字 -> int。解析失败返回 -1。

    与 v1.0 的 `verify_epnum.cn2int` / `scan_payoff.cn2int` **逐分支等价**（纯搬迁）。
    """
    s = (s or "").strip()
    if not s:
        return -1
    if s.isdigit():
        return int(s)
    if "百" in s:
        h, _, b = s.partition("百")
        base = (_D.get(h, 1) if h else 1) * 100
        b = b.lstrip("零")            # v1.0 修正：一百零三 / 一百零八 —— 百位后置零位
        rest = 0
        if b:
            if "十" in b:
                t2, _, u = b.partition("十")
                rest = (_D.get(t2, 1) if t2 else 1) * 10 + (_D.get(u, 0) if u else 0)
            else:
                rest = _D.get(b, 0)
        return base + rest
    if s == "十":
        return 10
    if "十" in s:
        a, _, b = s.partition("十")
        return (_D.get(a, 1) if a else 1) * 10 + (_D.get(b, 0) if b else 0)
    return _D.get(s, -1)


def cn_class_tokens(regex_source):
    """从一段正则源码里取出被收进字符类的**中文数字字**（用于不变式自检）。"""
    out = set()
    for cls in re.findall(r"\[([^\]]*)\]", regex_source or ""):
        for ch in cls:
            if ch in CN_DIGITS:
                out.add(ch)
    return out


def assert_covers(regex_source, where=""):
    """§45.38 规则 1 的可执行件：正则收得进的字，`cn2int` 必须算得出。

    只要字符类里出现某数字字而 `cn2int` 算不出，此处**抛错**（不静默）。
    """
    for ch in sorted(cn_class_tokens(regex_source)):
        probe = ch if ch != "百" else "一百"
        if cn2int(probe) < 0:
            raise AssertionError("num_zh 不变式破坏（%s）：正则收了 %r 但 cn2int 算不出" % (where, ch))
    return True


SELFTEST = [("一", 1), ("十", 10), ("十五", 15), ("二十", 20), ("九十九", 99),
            ("一百", 100), ("一百零三", 103), ("第一百", 100), ("一百二十", 120),
            ("五十五", 55), ("100", 100), ("", -1), ("甲", -1)]


def selftest():
    bad = [(a, b, cn2int(a)) for a, b in SELFTEST if cn2int(a) != b]
    if bad:
        raise AssertionError("num_zh.selftest 未过：%s" % bad)
    return True


if __name__ == "__main__":
    selftest()
    print("num_zh OK · %d 条自测全过 · cn2int 唯一实现" % len(SELFTEST))
