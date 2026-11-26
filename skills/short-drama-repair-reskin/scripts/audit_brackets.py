# -*- coding: utf-8 -*-
"""括号人工复核：按标签分组 + 带前后 △ 上下文，导出 md 供编剧逐条过。

用法:
  python audit_brackets.py --txt body.txt [--out 括号复核.md] [--max-chars 12]
"""
import argparse, collections, io, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_script as vs  # noqa: E402

EMO_VISIBLE = ("笑", "哭", "泪", "红", "白", "颤", "抖", "冷", "沉", "皱", "咬", "盯", "瞪",
               "垂", "低", "扬", "抿", "眯", "僵", "怒", "喜", "急", "慌", "愣", "怔",
               "叹", "哼", "撇嘴", "翻白眼", "沉下", "扬起", "绷", "缓和")
TONE_WORDS = ("吧", "呢", "啊", "吗", "呀", "嘛", "么", "哦", "唉", "哎", "哼", "喂", "哈")
# 括号自身就是可见状态（`平静微笑`／`眼眶泛红`），不再要求额外证据
STATE_MARKERS = ("笑", "哭", "泪", "红", "白", "颤", "抖", "皱", "咬", "瞪", "眯", "抿",
                 "扬", "沉", "冷", "僵", "愣", "怔", "叹", "哼", "慈", "怒", "急", "慌")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--txt", required=True)
    ap.add_argument("--out", default="括号复核.md")
    ap.add_argument("--max-chars", dest="max_chars", type=int, default=12)
    a = ap.parse_args()

    lines = [x.strip() for x in io.open(a.txt, encoding="utf-8-sig").read().split("\n")]
    scene, rows, labels = "", [], collections.Counter()
    last_acts = collections.deque(maxlen=3)

    for i, x in enumerate(lines):
        if vs.SCENE2_RE.match(x):
            scene, last_acts = x, collections.deque(maxlen=3)
            continue
        if not x:
            continue
        if x.startswith("\u25b3"):
            last_acts.append(x)
            continue
        m = vs.SPEAK_RE.match(x)
        if not m or re.match(r"^人物\s*[：:]", x) or x in vs.HEAD:
            continue
        char, inner = m.group(1), m.group(2)
        is_vo = bool(m.group(3)) or bool(inner and re.search(r"(?i)OS|VO|心声|画外音", inner))
        if not inner:
            continue
        body = inner[1:-1]
        labels[body] += 1
        parts = [p.strip() for p in re.split(r"[，,、；;]", body) if p.strip()]
        cores = [c for c in (vs._core_label(p) for p in parts) if c]
        flags = []
        if cores and all(c in vs.ABSTRACT_ONLY for c in cores):
            flags.append("纯抽象")
        if any(c in vs.NEUTRAL_LABELS for c in cores):
            flags.append("中性词")
        hit = [w for w in vs.BODY_MOTION_WORDS if w in body]
        if hit:
            flags.append("肢体调度(" + "/".join(hit) + ")")
        if len(body) > a.max_chars:
            flags.append("超长%d字" % len(body))
        if is_vo and hit:
            flags.append("VO写动作")
        tone = "！" in x.split("：", 1)[-1] or "？" in x.split("：", 1)[-1] \
            or any(w in x.split("：", 1)[-1] for w in TONE_WORDS)
        acted = any(w in "".join(last_acts) for w in EMO_VISIBLE)
        self_state = any(w in body for w in STATE_MARKERS)
        if not tone and not acted and not self_state:
            flags.append("证据不足(人工确认)")
        rows.append(dict(idx=i + 1, scene=scene, char=char, body=body, line=x,
                         prev=" ／ ".join(last_acts) or "—", flags=flags, vo=is_vo))

    L = ["# 对白括号复核", "", "- 文件：`%s`" % a.txt,
         "- 带括号对白：**%d** 条", "- 口径：稀疏标注、只写状态；留白合法", ""]
    L[3] = L[3] % len(rows)

    L += ["## 一、标签频次（Top 30）", "", "| 标签 | 次数 |", "|---|---|"]
    L += ["| `%s` | %d |" % (k, v) for k, v in labels.most_common(30)]
    L.append("")

    bad = [r for r in rows if r["flags"]]
    L += ["## 二、待复核（%d 条）" % len(bad), ""]
    if not bad:
        L.append("（无。全部符合稀疏口径。）")
    for r in bad:
        L += ["- 第%d行 · %s · `%s`" % (r["idx"], r["scene"] or "—", r["char"]),
              "  - 括号：`（%s）`　标记：**%s**" % (r["body"], "／".join(r["flags"])),
              "  - 上下文：%s" % (r["prev"][:80]), ""]
    L.append("")

    L += ["## 三、全量明细（按场）", ""]
    cur = None
    for r in rows:
        if r["scene"] != cur:
            cur = r["scene"]
            L += ["### %s" % (cur or "（无场头）"), ""]
        tag = ("　⚠ " + "／".join(r["flags"])) if r["flags"] else ""
        L += ["- `%s`%s" % (r["line"][:90], tag),
              "  - 前情：%s" % (r["prev"][:96] or "—")]
    L.append("")

    io.open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("brackets %d ; flagged %d ; labels %d" % (len(rows), len(bad), len(labels)))
    print("out:", a.out)


if __name__ == "__main__":
    main()