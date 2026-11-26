#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
scan_namespace.py  ·  v1.0

用途：命名空间纪律扫描（防「同字母多命名空间」复发）。

  python scan_namespace.py --root <skill根目录>
  python scan_namespace.py --root . --registry references/formula-library.md
  python scan_namespace.py --root . --all      # 连 docs/ 一起扫（人工复核用 · 不作门禁）
  python scan_namespace.py --selftest

判定（三查）：
  ① 未登记前缀（WARN）—— 出现「字母+数字 / 字母-字母」编码，但前缀不在 §37.2 总表。
     默认只扫活跃面（SKILL.md / references / templates / tools）；`--all` 追加 docs/。
     存量欠登记 = GAP-660（v1.0 已结案：`I` / `K` / `O` / `W` 补登记 §37.2）。
  ② 同前缀多定义 —— §37.2 内同一前缀 >=2 行：
     编码域「同形」（如 `L1-L3` 与 `L1-L5`）＝ FAIL 硬冲突（须换前缀）；
     「不同形」＝ 依 §37.3 须写限定词 —— v1.0 起**校验「引用写法」列的限定词**：
     同一前缀各行须带**两两不同**的中文限定词（如「结局 P2」/「兑现 P」/「语料 C1」）
     → 合规；否则 WARN。
  ③ 旧码残留（FAIL）—— 活跃面仍在用「强度/打脸 L1-L5」「卡点 Q1-Q6」「节奏型 R-A」等旧写法。
     默认只扫活跃面；`--all` 追加 docs/。

豁免（防误报 · v1.0 新增）：
  十六进制 / magic bytes（`D0 CF 11 E0 A1 B1 1A E1`）
  SHA256 片段（`8B8FBE2F…FE78`，含省略号）
  兑现统计串（`F59 P35 T78 A43 B51`）
  §37.2 已登记的 `NM16-x` 子类型后缀（`NM16-A2` 里的 `A2`）
  容器 / 格式名（`OLE2` / `OOXML` 等，见 BLOCK_TOKENS）

口径：本脚本是「代理指标 · 非语义判定」。
"""
import io
import os
import re
import sys

FAIL = []
WARN = []
OKS = []

CANON = ["M", "EF", "NM", "TX", "TZ", "TS", "CR", "RL", "ST", "END", "P", "V", "VS",
         "R", "BT", "H", "PH", "B", "T", "C", "F", "MS", "PF", "CH", "S", "Q", "G",
         "GE", "L", "D", "DG", "DS", "DL", "GAP", "EP", "EV", "NEG", "COMMON",
         "TC", "NL", "FC", "JT", "HM", "XY", "GX", "XH", "NT", "XD", "SZ", "SF", "ND",
         "CZ", "SQ", "IT", "PK", "QT", "RT"]

BLOCK_TOKENS = {"MP3", "MP4", "H264", "H265", "UTF8", "UTF16", "SHA256", "AES256",
                "PDF", "DOCX", "XLSX", "PPTX", "BOM", "CRLF", "OLE", "OLE2", "OOXML"}


def read(p):
    return io.open(p, encoding="utf-8-sig", newline="").read().replace("\r\n", "\n")


CODE_RX = re.compile(r"\b([A-Z]{1,6})(\d{1,3})\b")
DASH_RX = re.compile(r"\b([A-Z]{2,4})-([A-Z])\b")
TICK_RX = re.compile(r"`([^`\n]+)`")
HEX_RX = re.compile(r"^(?:[0-9A-Fa-f]{2}[\s\-]+){3,}[0-9A-Fa-f]{2}$")
TALLY_RX = re.compile(r"^(?:[A-Z]{1,3}\d{1,3})(?:[\s/|,，]+[A-Z]{1,3}\d{1,3}){2,}$")
QUAL_RX = re.compile(r"[\s*]*([\u4e00-\u9fff]+)")
SUFFIX_RX = re.compile(r"(?<![A-Za-z0-9])([A-Z])(\d{0,2})(?![A-Za-z0-9])")
SUBCELL_RX = re.compile(r"^[A-Z]+[0-9]*-[a-z]$")


def parse_registry(text):
    """返回 (rows, shapes, quals, suffixes)。

    rows     = {prefix: [编码域, ...]}   同一前缀出现几行就几项
    shapes   = {prefix: {形状}}          形状 D<n> = 补零位数 / A = 单字母 / ? = 未识别
    quals    = {prefix: {限定词}}        取自「引用写法」列的中文前缀
    suffixes = {子类型后缀}              取自 `NM16-x` 一类「X-x」行的编码域
    """
    i = text.find("### 37.2")
    if i < 0:
        return {}, {}, {}, set()
    j = text.find("\n### ", i + 5)
    seg = text[i:j if j > 0 else len(text)]
    rows = {}
    shapes = {}
    quals = {}
    suffixes = set()
    for ln in seg.split("\n"):
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3 or set(cells[0]) <= set("-: "):
            continue
        pref_cell = cells[0].replace("`", "")
        dom = cells[2].replace("`", "")
        if "前缀" in pref_cell:
            continue
        qual = ""
        if len(cells) >= 5:
            m = QUAL_RX.match(cells[4])
            if m:
                qual = m.group(1)
        for tk in re.split(r"[\s/·＋+]|`", pref_cell):
            tk = tk.strip()
            if not tk:
                continue
            if SUBCELL_RX.match(tk):
                for sm in SUFFIX_RX.finditer(dom):
                    suffixes.add(sm.group(1) + sm.group(2))
                continue
            if not re.fullmatch(r"[A-Z][A-Z0-9-]*", tk):
                continue
            base = re.match(r"[A-Z]+", tk).group(0)
            rows.setdefault(base, []).append(dom)
            if qual:
                quals.setdefault(base, set()).add(qual)
            m = re.search(r"([A-Z]+)(\d+)\s*[–\-]\s*([A-Z]+)(\d+)", dom)
            if m:
                sh = "D%d" % len(m.group(2))
            elif "单字母" in dom or re.fullmatch(r"[A-Z]", dom):
                sh = "A"
            else:
                sh = "?"
            shapes.setdefault(base, set()).add(sh)
    return rows, shapes, quals, suffixes


def collect_codes(text, suffixes=()):
    out = set()
    for seg in TICK_RX.findall(text):
        s = seg.strip()
        if not s or "…" in s or HEX_RX.match(s) or TALLY_RX.match(s):
            continue
        for m in CODE_RX.finditer(seg):
            tok = m.group(0)
            if tok in BLOCK_TOKENS or tok in suffixes:
                continue
            if m.start() > 0 and seg[m.start() - 1] == "-":
                continue
            out.add((m.group(1), tok))
        for m in DASH_RX.finditer(seg):
            if m.group(1) in ("RT",):
                out.add((m.group(1), m.group(0)))
    return out


HIST_RE = re.compile(r"(变更日志|同步清单|GAP登记|执行件|visualization|使用手册)")
ACTIVE_DIRS = ("references", "templates", "tools")


def is_active(root, fp):
    rel = os.path.relpath(fp, root).replace("\\", "/")
    if rel == "SKILL.md":
        return True
    return any(rel.startswith(d + "/") for d in ACTIVE_DIRS)


def scan(root, registry_rel, scan_all=False):
    reg_path = os.path.join(root, registry_rel)
    reg_text = read(reg_path)
    rows, shapes, quals, suffixes = parse_registry(reg_text)
    if not rows:
        FAIL.append("未解析到 §37.2 命名空间总表（registry 路径错误？）")
        return
    # ① 未登记前缀（默认只扫活跃面）
    unknown = {}
    for dp, dn, fn in os.walk(root):
        parts = dp.split(os.sep)
        if any(x in parts for x in (".git", "corpus", "__pycache__", "outputs")):
            continue
        for f in fn:
            if not f.endswith((".md", ".py", ".html", ".json", ".txt", ".ps1")):
                continue
            fp = os.path.join(dp, f)
            if os.path.abspath(fp) == os.path.abspath(reg_path):
                continue
            if not scan_all and not is_active(root, fp):
                continue
            try:
                txt = read(fp)
            except Exception:
                continue
            for pref, tok in collect_codes(txt, suffixes):
                if pref not in rows and pref not in CANON:
                    unknown.setdefault(pref, set()).add((tok, os.path.relpath(fp, root)))
    if unknown:
        for pref in sorted(unknown):
            toks = sorted(set(x[0] for x in unknown[pref]))
            where = sorted(set(x[1] for x in unknown[pref]))
            WARN.append("① 未登记前缀 `%s`（%s · 见 %s）—— 新编码须先登记 §37.2" %
                        (pref, " ".join(toks[:6]), where[0]))
    else:
        OKS.append("① 未登记前缀：无")
    # ② 同前缀多定义（v1.0 起校验限定词）
    for pref, doms in rows.items():
        if len(doms) < 2:
            continue
        real = {s for s in shapes.get(pref, set()) if s != "?"}
        msg = "② 同前缀多定义 `%s`：%s" % (pref, " ｜ ".join(doms))
        if len(real) == 1:
            FAIL.append(msg + "  → 编码域同形，硬冲突（须换前缀）")
            continue
        qs = {q for q in quals.get(pref, set()) if q}
        if len(real) == 0:
            WARN.append(msg + "  → 编码域形状未识别，须人工确认并写限定词")
        elif len(qs) >= 2:
            OKS.append(msg + "  → 已写限定词（%s）· 合规" % " / ".join(sorted(qs)))
        else:
            WARN.append(msg + "  → 编码域不同形，依 §37.3 须写限定词")
    # ③ 旧码残留
    LEGACY = [
        (re.compile(r"\bL[1-5]\b"), ["强度", "打脸"], "旧码 `L1-L5`（强度 → `IT` / 打脸 → `PK`）"),
        (re.compile(r"\bQ[1-6]\b"), ["卡点"], "旧码 `Q1-Q6`（卡点类型 → `QT`）"),
        (re.compile(r"\bR-[A-E]\b"), [], "旧码 `R-A`–`R-E`（节奏型 → `RT-A`–`RT-E`）"),
    ]
    SKIP = ("旧稿", "读作", "→", "换名", "v1.0", "新前缀", "补登记", "更正",
            "IT1", "PK1", "QT1", "RT-A", "Layer", "粒度", "钩强度", "旧码残留")
    hits = []
    for dp, dn, fn in os.walk(root):
        parts = dp.split(os.sep)
        if any(x in parts for x in (".git", "corpus", "__pycache__", "outputs")):
            continue
        for f in fn:
            if not f.endswith((".md", ".py")):
                continue
            fp = os.path.join(dp, f)
            if not scan_all and not is_active(root, fp):
                continue
            try:
                lines = read(fp).split("\n")
            except Exception:
                continue
            for n, ln in enumerate(lines, 1):
                if any(k in ln for k in SKIP):
                    continue
                for rx, ctx, label in LEGACY:
                    if rx.search(ln) and (not ctx or any(c in ln for c in ctx)):
                        hits.append("%s:%d %s" % (os.path.relpath(fp, root), n, label))
                        break
    if hits:
        for h in hits[:20]:
            FAIL.append("③ 旧码残留 %s" % h)
        if len(hits) > 20:
            FAIL.append("③ 旧码残留 另 %d 处（见上）" % (len(hits) - 20))
    else:
        OKS.append("③ 旧码残留：无")


def selftest():
    sample = """### 37.2 全库命名空间总表（唯一权威）

| 前缀 | 命名空间 | 编码域 | 权威定义 | 引用写法 |
|---|---|---|---|---|
| `L` | 拆解粒度 | L1–L3 | a | 粒度 L3 |
| `IT` | 强度五级 | **IT1–IT5** | b | 强度 IT4 |
| `Q` | 自检 · 第三层质量评分 | Q01–Q12 | c | 自检 Q03 |
| `P` | 结局 · 主角终局 | P1–P7 | d | 结局 P2 |
| `T / P / F` | 兑现类型 | 单字母 | e | 兑现 P |
"""
    rows, shapes, quals, suffixes = parse_registry(sample)
    ok = ("IT" in rows and rows["L"] == ["L1–L3"] and shapes.get("IT") == {"D1"}
          and quals.get("P") == {"结局", "兑现"})
    print("selftest parse_registry:", "PASS" if ok else "FAIL")
    codes = collect_codes("强度 `IT4` 与 `PK3`（`B19`）· 粒度 `L3`")
    ok2 = ("IT", "IT4") in codes and ("PK", "PK3") in codes and ("L", "L3") in codes
    print("selftest collect_codes:", "PASS" if ok2 else "FAIL")
    codes3 = collect_codes("magic `D0 CF 11 E0 A1 B1 1A E1` · sha `8B8FBE2F…FE78` · "
                           "统计 `F59 P35 T78 A43 B51` · 子类型 `NM16-A2`", ("A2",))
    ok3 = all(p not in ("A", "E", "FE", "X") for p, _ in codes3)
    print("selftest exemptions:", "PASS" if ok3 else "FAIL")
    return ok and ok2 and ok3


def main():
    ap = sys.argv[1:]
    root = "."
    registry = os.path.join("references", "formula-library.md")
    scan_all = False
    k = 0
    while k < len(ap):
        if ap[k] == "--root":
            root = ap[k + 1]; k += 2
        elif ap[k] == "--registry":
            registry = ap[k + 1]; k += 2
        elif ap[k] == "--all":
            scan_all = True; k += 1
        elif ap[k] == "--selftest":
            sys.exit(0 if selftest() else 1)
        else:
            sys.stderr.write("unknown arg " + ap[k] + "\n"); sys.exit(2)
    scan(root, registry, scan_all)
    print("=" * 66)
    print("scan_namespace.py  ·  命名空间纪律扫描（代理指标 · 非语义判定）")
    print("扫描面：%s" % ("全库（含 docs/ · 人工复核用）" if scan_all
                      else "活跃面（SKILL.md / references / templates / tools）"))
    print("=" * 66)
    for s in OKS:
        print("  [OK]   " + s)
    for s in WARN:
        print("  [WARN] " + s)
    for s in FAIL:
        print("  [FAIL] " + s)
    print("-" * 66)
    print("结果：%s   （FAIL %d / WARN %d）" % ("PASS" if not FAIL else "FAIL", len(FAIL), len(WARN)))
    sys.exit(0 if not FAIL else 1)


if __name__ == "__main__":
    main()
