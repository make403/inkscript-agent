# -*- coding: utf-8 -*-
r"""scan_scenes.py —— 场头五型 + 兜底 扫描器（**v1.0** · **GAP-382** 修复；**v1.0** · GAP-280 / GAP-365 / **GAP-376** / **GAP-378** 修复）

用途：① 判定 scene_scheme（scene-header / inline / none）；② 逐集计 scenes。
     与 verify_epnum.py 共用集号锚点（HDR），保证「集号 -> 场次」挂载一致。

⚠ **挂载主键**：集卡 `ep` 照实登记**源集号**（跳号），因此逐集 `scenes` 必须按
   `ep_scenes_by_src`（源集号键）挂载；`ep_scenes`（文本块序键）只作对照。

⚠ **v1.0（GAP-365）**：返回值首键新增 **`id`**（源 ID，如 `F01` / `V01`）——
   旧版只给 `file`，桥接按 `row["id"]` 取行**取不到且不报错**，导致 v1.0 四部卡 `scene_forms` 静默落 `null`。
   **规矩**：任何 `--json` 输出必须带行内溯源键；桥接取值前必须断言键存在（见 formula-library §45.28）。

六型 + 兜底（拆解侧 D1.1）：
  A  `N-M 场地 日/夜 内/外`          ^(\d{1,4})\s*[-－—]\s*(\d{1,2})(?:\D|$)
  B  `N-M日 内 场地`（数字紧邻中文，与 A 同一支正则，禁 \b）
  C  `场景N：场地，时间。`            ^场景\s*\d+\s*[：:]
  D  `N-M` 独立行 + 时：/景：/人：     ^\d{1,4}\s*[-－—]\s*\d{1,2}\s*$
  E  `场次N-M 内/日 场地 主要人物：…`  ^场次\s*(\d{1,4})\s*[-－—]\s*(\d{1,2})   <- v1.0 新增
  F  `场景N、场地 日/夜 内/外 人物:…` ^场景\s*(\d{1,4})\s*[、,]   <- **v1.0 新增 · GAP-393**
     **硬条件（四条同时成立才启用，缺一即整型 F = 0）**：① 全剧集头（HDR）= 0；② 左号**无重复**；
       ③ 左号**首值 = 1**；④ 左号**严格单调递增**。命中即判 `doc_mode = scene_only`（整本视作一块，
       `ep_count = 0` / `scenes_total = 场头数` / `avg_scenes = null`），**不参与集级指标**。
  兜底 `日 内` / `夜 外` 行           ^[\s\u3000]*(日|夜)[\s\u3000]*[/／]?(内|外)

scene_scheme 判定（可执行口径）：
  独立场头（A+B+C+D+E）命中 >= 5 -> scene-header
  独立场头 < 5 且兜底命中 >= 5    -> inline
  全不命中                        -> none
  scheme = none 时 scenes 一律 null（禁写默认 1）；`scenes` 只计 A+B+C+D+E，兜底不计。

⚠ 口径：`head_total` = 源文全部命中（含卷首）；`head_in_ep` = **集块内命中**（= `scenes_total`）；
   **卷首导言块的场头不计入任何集级指标**（D2.1），对账与均场一律用 `head_in_ep`。

D0.1 提取后强制自检 3（本工具实现 · v1.0 · GAP-281）：
  `scenes == 0` 的集占比 > 20% -> gate = "BLOCK"（报「场头格式未识别」并停下）

用法：
    python scan_scenes.py <feed_dir> [--json out.json] [--only T01,T08] [--quiet]
    python scan_scenes.py --selftest      # v1.0 · GAP-393 第六型自检（7 条）
退出码：0 = 正常；1 = 命中闸门 BLOCK
"""
import io, os, re, sys, json, glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_epnum import HDR, cn2int  # 集号锚点唯一实现（v1.0 · GAP-382 补「百」位）

HEAD = [
    ("D", re.compile(r"^\d{1,4}\s*[-\uff0d\u2014]\s*\d{1,2}\s*$")),
    ("E", re.compile(r"^场次\s*(\d{1,4})\s*[-\uff0d\u2014]\s*(\d{1,2})")),
    ("C", re.compile(r"^场景\s*\d+\s*[：:]")),
    ("F", re.compile(r"^场景\s*(\d{1,4})\s*[、,]\s*")),   # v1.0 · GAP-393 第六型（硬条件见 scan() scene_only）
    ("A", re.compile(r"^(\d{1,4})\s*[-\uff0d\u2014]\s*(\d{1,2})(?:\D|$)")),
]
FALLBACK = re.compile(r"^[\s\u3000]*(日|夜)[\s\u3000]*[/／]?(内|外)")
SCNL = re.compile(r"^[ \t]*(?:(?:闪回结束|闪回开始|闪回|闪出|回忆)[ \t]*)?(\d[\d \u3000]{0,8}?)[ \t]*[-\uff0d\u2014][ \t]*(\d{1,2})(?:\D|$)")
MIN_HEAD = 5
# v1.0 · GAP-393：第六型 F 独立正则（预扫用，与 HEAD 内 F 同源）
F_RX = re.compile(r"^场景\s*(\d{1,4})\s*[、,]\s*")


def anchor_stats(lines):
    """(集头号列表, 场头左号列表) —— 判定锚点口径用（v1.0 · GAP-376）。"""
    hn, sn = [], []
    for s in lines:
        m = HDR.match(s)
        if m:
            v = int(m.group(1)) if m.group(1).isdigit() else cn2int(m.group(1))
            if 0 < v <= 400:
                hn.append(v)
            continue
        m2 = SCNL.match(s)
        if m2:
            try:
                v = int(re.sub(r"[\s\u3000]+", "", m2.group(1)))
            except ValueError:
                v = None
            if v is not None and 0 < v <= 400:
                sn.append(v)
    return hn, sn


def use_scn_anchor(lines):
    """集头缺失/稀疏 且 场头左号存在重复 -> 用「集头 ＋ 场头左号」统一锚点；否则保持集头锚点（旧口径）。"""
    hn, sn = anchor_stats(lines)
    if not sn:
        return False
    if len(sn) <= len(set(sn)):      # 每个左号只出现一次 = 更像全局场次计数器 -> 不接手
        return False
    smax = max(sn)
    return (not hn) or (len(hn) < max(3, int(smax * 0.5)))
ZERO_GATE = 0.20


def scan(path):
    txt = io.open(path, encoding="utf-8", errors="replace").read()
    lines = [l.strip() for l in txt.split("\n")]
    hits = {k: 0 for k, _ in HEAD}
    fb = 0
    by_block, by_src, order = {}, {}, []
    cur_block = 0
    cur_anchor = None
    # v1.0 · GAP-376：仅当集头缺失/稀疏时退回「集头 ＋ 场头左号」统一锚点（其余保持旧口径 · 零回归）
    use_scn = use_scn_anchor(lines)
    # v1.0 · GAP-393：第六型硬条件预扫（零集头 ＋ 无重复 ＋ 首值 1 ＋ 严格递增）
    _fn = [int(m.group(1)) for m in (F_RX.match(s) for s in lines) if m]
    _nhdr = sum(1 for s in lines if HDR.match(s))
    scene_only = bool(_fn) and _nhdr == 0 and len(set(_fn)) == len(_fn) and min(_fn) == 1 \
        and all(_fn[i] < _fn[i + 1] for i in range(len(_fn) - 1))
    if not scene_only:
        _fn = []
    else:
        cur_block, cur_anchor = 1, 0
        order.append(0); by_block.setdefault(1, 0); by_src.setdefault(0, 0)
    for s in lines:
        if not s:
            continue
        n = None
        is_hdr = False
        m = HDR.match(s)
        if m:
            n = int(m.group(1)) if m.group(1).isdigit() else cn2int(m.group(1))
            is_hdr = True
        elif use_scn:
            m2 = SCNL.match(s)
            if m2:
                try:
                    n = int(re.sub(r"[\s\u3000]+", "", m2.group(1)))
                except ValueError:
                    n = None
        if n is not None and 0 < n <= 400:
            if is_hdr and not use_scn:
                cur_block += 1
                cur_anchor = n
                order.append(n)
                by_block.setdefault(cur_block, 0)
                by_src.setdefault(n, 0)
                continue
            if cur_anchor is None or n != cur_anchor:
                cur_block += 1
                cur_anchor = n
                order.append(n)
                by_block.setdefault(cur_block, 0)
                by_src.setdefault(n, 0)
            if is_hdr:
                continue
        if FALLBACK.match(s):
            fb += 1
        for k, rx in HEAD:
            if k == "F" and not scene_only:
                continue
            if rx.match(s):
                hits[k] += 1
                if cur_block >= 1:
                    by_block[cur_block] = by_block.get(cur_block, 0) + 1
                    by_src[cur_anchor] = by_src.get(cur_anchor, 0) + 1
                break
    nhead = sum(hits.values())
    head_in_ep = sum(by_block.values())
    head_pre = nhead - head_in_ep
    if nhead >= MIN_HEAD:
        scheme = "scene-header"
    elif fb >= MIN_HEAD:
        scheme = "inline"
    else:
        scheme = "none"
    n = len(by_block)
    tot = sum(by_block.values())
    zero = sum(1 for c in by_block.values() if c == 0)
    zero_ratio = round(zero / n, 3) if n else 1.0
    gate = "BLOCK" if (scheme == "none" or zero_ratio > ZERO_GATE) else "PASS"
    r = {
        "id": os.path.basename(path).split(".")[0],
        "file": os.path.basename(path),
        "scheme": scheme,
    "anchor_mode": ("hdr" if not use_scn else "hdr+scn"),
        "forms": hits,
        "head_total": nhead,
        "head_in_ep": head_in_ep,
        "head_pre": head_pre,
        "fallback": fb,
        "ep_count": n,
        "scenes_total": head_in_ep,
        # v1.0 · GAP-378 补：均场分母与卡片侧 parse() 对齐 = **最大集号**（非块数）
        # —— 缺号剧（如 D-HG-065 缺 58）与「场头左号回跳」剧（如 D-HG-064）否则必然算错
        "avg_scenes": round(tot / max(1, max(by_src) if by_src else 0), 2) if by_src else None,
        "zero_ep": zero,
        "zero_ratio": zero_ratio,
        "gate": gate,
        "ep_scenes": dict((str(k), v) for k, v in sorted(by_block.items())),
        "ep_scenes_by_src": dict((str(k), v) for k, v in sorted(by_src.items())),
        "map": [{"block": i + 1, "src_no": v} for i, v in enumerate(order)],
        "max_scenes": max(by_block.values()) if by_block else 0,
        "ge3_eps": sorted([b for b, c in by_block.items() if c >= 3]),
    }
    if scene_only:
        r["doc_mode"] = "scene_only"
        r["ep_count"] = 0
        r["scenes_total"] = nhead
        r["avg_scenes"] = None
        r["zero_ep"] = 0
        r["zero_ratio"] = 0.0
        r["gate"] = "BLOCK" if scheme == "none" else "PASS"
        r["ge3_eps"] = []
        r["scene_numbers"] = sorted(set(_fn))
        r["scene_missing"] = [x for x in range(1, max(_fn) + 1) if x not in set(_fn)]
    else:
        r["doc_mode"] = "episodic"
    return r


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    feed = a[0]
    out = None
    only = None
    quiet = "--quiet" in a
    if "--json" in a:
        out = a[a.index("--json") + 1]
    if "--only" in a:
        only = set(x.strip() for x in a[a.index("--only") + 1].split(",") if x.strip())
    if "--selftest" in a:
        return selftest()
    files = sorted(glob.glob(os.path.join(feed, "*.clean.txt")))
    if only:
        files = [f for f in files if os.path.basename(f).split(".")[0] in only]
    res = []
    blocked = 0
    if not quiet:
        print("%-6s %-14s %6s %5s %5s %5s %5s %5s %6s %7s %6s" % (
            "源ID", "scheme", "场头合", "A", "C", "D", "E", "F", "兜底", "均场", "闸门"))
    for f in files:
        r = scan(f)
        res.append(r)
        if r["gate"] == "BLOCK":
            blocked += 1
        if not quiet:
            print("%-6s %-14s %6d %5d %5d %5d %5d %5d %6d %7s %6s" % (
                os.path.basename(f).split(".")[0], r["scheme"], r["head_total"],
                r["forms"]["A"], r["forms"]["C"], r["forms"]["D"], r["forms"]["E"],
                r["forms"].get("F", 0),
                r["fallback"], r["avg_scenes"], r["gate"]))
    if out:
        io.open(out, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
        print("\n-> %s" % out)
    if blocked and not quiet:
        print("\n\u26a0 %d \u90e8\u547d\u4e2d\u300c\u573a\u5934\u683c\u5f0f\u672a\u8bc6\u522b\u300d\u95f8\u95e8\uff08D0.1 \u81ea\u68c0 3\uff09" % blocked)
    return 1 if blocked else 0


def selftest():
    """v1.0 · GAP-393 第六型 F 回归自检（7 条 · 不依赖外部语料）。"""
    import tempfile

    def mk(name, txt):
        d = tempfile.mkdtemp()
        p = os.path.join(d, name + ".clean.txt")
        io.open(p, "w", encoding="utf-8").write(txt)
        return scan(p)

    cases = []
    r = mk("S1", "\n".join("场景 %d、场地 日 内 人物:甲 乙" % i for i in range(1, 13)))
    cases.append(("F 启用（零集头 · 1..12 连续）", r["doc_mode"] == "scene_only" and r["forms"]["F"] == 12
                  and r["scenes_total"] == 12 and r["ep_count"] == 0 and r["avg_scenes"] is None
                  and r["gate"] == "PASS" and r["scheme"] == "scene-header"))
    r = mk("S2", "\n".join("场景 %d、场地 日 内 人物:甲 乙" % i for i in range(1, 13) if i != 5))
    cases.append(("缺号仍启用 ＋ 报缺号", r["doc_mode"] == "scene_only" and r["scene_missing"] == [5]
                  and r["forms"]["F"] == 11))
    r = mk("S3", "\n".join("场景 %d、场地 日 内 人物:甲 乙" % i for i in [1, 2, 2, 3, 4, 5]))
    cases.append(("左号重复 → F 不启用", r["forms"]["F"] == 0 and r["doc_mode"] == "episodic"))
    r = mk("S4", "\n".join("场景 %d、场地 日 内 人物:甲 乙" % i for i in range(2, 9)))
    cases.append(("首值非 1 → F 不启用", r["forms"]["F"] == 0))
    r = mk("S5", "\n".join("场景 %d、场地 日 内 人物:甲 乙" % i for i in [1, 3, 2, 4, 5, 6]))
    cases.append(("非严格递增 → F 不启用", r["forms"]["F"] == 0))
    r = mk("S6", "\n".join(["第1集", "场景 1、场地 日 内 人物:甲", "第2集", "场景 2、场地 夜 外 人物:乙"]))
    cases.append(("有集头 → F 不启用", r["forms"]["F"] == 0 and r["doc_mode"] == "episodic"))
    r = mk("S7", "\n".join(["第1集", "1-1 酒店 日 内", "1-2 街道 夜 外",
                            "第2集", "2-1 家中 日 内", "2-2 公园 日 外"]))
    cases.append(("存量 A 型不受影响", r["forms"]["A"] == 4 and r["forms"]["F"] == 0
                  and r["doc_mode"] == "episodic"))

    bad = [n for n, okk in cases if not okk]
    for n, okk in cases:
        print("  %-34s %s" % (n, "OK" if okk else "FAIL"))
    print("SELFTEST %d/%d 通过" % (len(cases) - len(bad), len(cases)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())