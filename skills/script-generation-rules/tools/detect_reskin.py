# -*- coding: utf-8 -*-
r"""detect_reskin.py —— 同源换皮对识别器（v1.0 新增 · GAP-369 · 详规 formula-library §45.27）

用途：判定两份剧本源文是否为「同一脚本、只换剧名与人名」的**换皮对**。
      换皮对若不识别，会被计成 2 部独立样本，**污染成熟度部数与组合矩阵评级**。

判据（三取二即判 reskin）：
  1. 逐集 CJK 字数序列的**皮尔逊 r >= 0.99**，且集数相同；
  2. **CJK 总字数比值 ∈ [0.99, 1.01]**；
  3. 卷首「题材类型 / 总集数 / 免费集数」三行**逐字相同**（仅剧名行不同）。

用法：
    python detect_reskin.py <源文A> <源文B> [--json out.json]
退出码：0 = reskin（命中）；1 = distinct（不命中）；2 = 用法错误
"""
import io, os, re, sys, json, math

CNUM = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百]{1,7})\s*集")
CJK = re.compile(r"[\u4e00-\u9fff]")


def cjk_count(s):
    return len(CJK.findall(s))


def ep_series(txt):
    eps, cur, seen = {}, 0, False
    for ln in txt.split("\n"):
        s = ln.strip()
        if not s:
            continue
        m = CNUM.match(s)
        if m:
            cur = m.group(1); seen = True; eps.setdefault(cur, []); continue
        if seen:
            eps.setdefault(cur, []).append(s)
    return {k: cjk_count("\n".join(v)) for k, v in eps.items()}


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return cov / (sx * sy) if sx and sy else None


KEYS = ("题材类型", "总集数", "免费集数")


def front_lines(txt, n=80):
    out = {}
    for ln in txt.split("\n")[:n]:
        s = ln.strip()
        for k in KEYS:
            if s.startswith(k) or s.startswith(k.replace("：", ":")):
                out[k] = re.sub(r"\s+", "", s.split("：", 1)[-1].split(":", 1)[-1])
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        return 2
    js = a[a.index("--json") + 1] if "--json" in a else None
    fa, fb = a[0], a[1]
    ta = io.open(fa, encoding="utf-8", errors="replace").read().replace("\ufeff", "")
    tb = io.open(fb, encoding="utf-8", errors="replace").read().replace("\ufeff", "")
    ca, cb = cjk_count(ta), cjk_count(tb)
    ratio = (cb / ca) if ca else None
    ea, eb = ep_series(ta), ep_series(tb)
    ks = sorted(set(ea) & set(eb))
    r = pearson([ea[k] for k in ks], [eb[k] for k in ks]) if len(ks) >= 3 else None
    fa_, fb_ = front_lines(ta), front_lines(tb)
    same = {k: (k in fa_ and k in fb_ and fa_[k] == fb_[k]) for k in KEYS}
    votes = 0
    if r is not None and len(ea) == len(eb) and r >= 0.99:
        votes += 1
    if ratio is not None and 0.99 <= ratio <= 1.01:
        votes += 1
    if all(same.values()) and same:
        votes += 1
    verdict = "reskin" if votes >= 2 else "distinct"
    rep = {"a": os.path.basename(fa), "b": os.path.basename(fb),
           "cjk_a": ca, "cjk_b": cb, "cjk_ratio": round(ratio, 4) if ratio else None,
           "ep_a": len(ea), "ep_b": len(eb), "ep_common": len(ks),
           "pearson_ep_chars": round(r, 4) if r is not None else None,
           "front_same": same, "votes": votes, "verdict": verdict,
           "rule": "三取二（§45.27）：r>=0.99 且集数相同 / 字数比 0.99-1.01 / 卷首三行逐字相同",
           "count_rule": "verdict=reskin 时：两件只计 1 部进成熟度部数；第二件仍可入库但须写 reskin_twin，不作独立证据"}
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if js:
        io.open(js, "w", encoding="utf-8", newline="\n").write(json.dumps(rep, ensure_ascii=False, indent=1) + "\n")
    return 0 if verdict == "reskin" else 1


if __name__ == "__main__":
    sys.exit(main())
