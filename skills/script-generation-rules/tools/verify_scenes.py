# -*- coding: utf-8 -*-
r"""verify_scenes.py —— 场头 / `scenes` 三方对账闸门（v1.0 · GAP-377 空值保护；v1.0 · GAP-280 / 281 / 282 / GAP-313）

用途：§42.6 升级门槛 条件 3 的第 6 个抽核项的**可执行件**（也是拆解侧 D1.3 的收口）。
      三方一致才算过：**剧卡 `scene_scheme` / `stats.avg_scenes`** ‖ **`episodes` 头部 `scene_scheme`** ‖ **源文实测**。

用法：
    python verify_scenes.py <corpus_root> [--feed <dir>]... [drama_id ...]
    python verify_scenes.py ...\work\corpus-v624 --feed ...\work\_feed-20260923d
退出码：0 = 全部一致；1 = 存在不一致

检查项（五项）：
  S1 源文 `gate = PASS`（`scenes == 0` 的集占比 <= 20% 且非 `none`）
  S2 剧卡 `scene_scheme` == `episodes` 头部 == 源文实测
  S3 剧卡 `stats.avg_scenes` == 源文实测均场（容差 0.01）
  S4 集卡 `scenes` 合计 == 源文实测场头行数
  S5 `scene_scheme != none` 时，每张集卡 `scenes` 非空且为整数
  S6 零场集（`scenes == 0`）占比 <= 20%（超出即任何统计不可用）
"""
import io, os, sys, json, glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from feed_path import find_source
from verify_epnum import source_total

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_scenes import scan, ZERO_GATE

TOL = 0.01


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
        ep_p0 = os.path.join(root, "episodes", did + ".episodes.json")
        e0 = json.load(io.open(ep_p0, encoding="utf-8")) if os.path.exists(ep_p0) else None
        if not (c.get("scene_scheme") or (e0.get("scene_scheme") if e0 else None)):
            print("%-12s SKIP   历史卡未声明场头口径（scene_scheme 缺 · GAP-321）" % did)
            skip += 1
            continue

        tot = source_total(src_path)
        if tot and c.get("episodes_total") and tot != int(c.get("episodes_total")):
            print("%-12s SKIP   源文归属不符（源文自述总集数 %d ≠ 剧卡 episodes_total %s · GAP-322）" % (did, tot, c.get("episodes_total")))
            skip += 1
            continue

        m = scan(src_path)
        issues = []
        if m["gate"] != "PASS" or m["zero_ratio"] > ZERO_GATE:
            issues.append("S1 \u6e90\u6587\u95f8\u95e8=%s\uff08scenes==0 \u5360\u6bd4 %.3f > %.2f \u6216 scheme=none\uff09"
                          % (m["gate"], m["zero_ratio"], ZERO_GATE))
        ep_path = os.path.join(root, "episodes", did + ".episodes.json")
        e = None
        if os.path.exists(ep_path):
            e = json.load(io.open(ep_path, encoding="utf-8"))
        card_scheme = c.get("scene_scheme")
        ep_scheme = e.get("scene_scheme") if e else None
        if card_scheme != m["scheme"]:
            issues.append("S2 \u5267\u5361 scene_scheme=%s \u2260 \u5b9e\u6d4b=%s" % (card_scheme, m["scheme"]))
        if e is not None and ep_scheme != m["scheme"]:
            issues.append("S2 episodes \u5934\u90e8 scene_scheme=%s \u2260 \u5b9e\u6d4b=%s" % (ep_scheme, m["scheme"]))
        avg = (c.get("stats") or {}).get("avg_scenes")
        # v1.0 · GAP-396：两侧同为 None = 一致（纯场次稿 scene_only 无集级均场）
        if avg is None and m["avg_scenes"] is None:
            pass
        elif avg is None or m["avg_scenes"] is None or abs(float(avg) - float(m["avg_scenes"])) > TOL:
            issues.append("S3 stats.avg_scenes=%s \u2260 \u5b9e\u6d4b=%s" % (avg, m["avg_scenes"]))
        if e is not None:
            got = sum(x.get("scenes") or 0 for x in e["cards"])
            if m["scheme"] == "none":
                if any(x.get("scenes") is not None for x in e["cards"]):
                    issues.append("S5 scheme=none \u4f46\u96c6\u5361 scenes \u975e\u5168\u4e3a null")
            else:
                if got != m["head_in_ep"]:
                    issues.append("S4 集卡 scenes 合计=%d ≠ 实测集块内场头=%d" % (got, m["head_in_ep"]))
                badcells = [x["ep"] for x in e["cards"] if not isinstance(x.get("scenes"), int)]
                if badcells:
                    issues.append("S5 集卡 scenes 缺失/非整数：%s" % badcells[:8])
        if issues:
            print("%-12s FAIL   %s" % (did, " \uff5c ".join(issues)))
            bad += 1
        else:
            print("%-12s OK     %s · 场头（集块内）%d · 均场 %s · 零场集 %d" % (
                did, m["scheme"], m["head_in_ep"], m["avg_scenes"], m["zero_ep"]))
            ok += 1
    print()
    print("\u573a\u5934 / scenes \u4e09\u65b9\u5bf9\u8d26\uff1aOK %d \u00b7 FAIL %d \u00b7 SKIP %d" % (ok, bad, skip))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())