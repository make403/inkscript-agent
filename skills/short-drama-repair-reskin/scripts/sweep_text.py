# -*- coding: utf-8 -*-
"""换皮执行器：按规则表替换专名/场景/道具，并输出残留检查 + 反向 diff 校验报告。

用法:
  python sweep_text.py --input stage1_body.txt [--front stage1_front.txt] \
      --rules rules.json --outdir . --out-prefix RESKIN --report reskin_report.md

rules.json:
{
  "title_fix": [["旧剧名","新剧名"]],
  "honor_fix": [["唐·塞维罗·卡尔迪","塞维罗·卡尔迪"], ["唐","教父"]],
  "scene_fix": [["旧场景名","新场景名"], ...],
  "prop_fix":  [["旧道具名","新道具名"], ...],
  "name_fix":  [["旧人名","新人名"], ...],
  "en_fix":    [["（Valentina）","（Viola）"], ...],
  "forbid_after": ["旧名A","旧名B"]
}

规则顺序铁律（规则一律用「原稿写法」登记，不要写新名）:
  0) title_fix  剧名替换（必做）
  1) honor_fix  按数组顺序先跑（具体在前、泛化在后，如先「唐·亚历山德罗·格雷科」再「唐」）
  2) scene_fix  场景名（自动按键长倒序）；同一处场景全文只用一个名字
  3) prop_fix   道具名（自动按键长倒序）；功能等价、不破剧情
  4) name_fix   人名（自动按键长倒序）
  5) en_fix     最后跑（卷首西文名）
  forbid_after  应用后若仍出现即报错退出（防止换皮漏网）
  级联冲突      新值与任何规则旧键重叠时告警（防止「新名恰好是别人的旧名」被二次替换）
"""
import argparse, collections, io, json, re, sys

try:  # 控制台/管道编码兼容：结论以 report.md 为准，这里只保证不崩
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def apply_list(text, rules, sort_longest):
    hits = {}
    items = sorted(rules, key=lambda kv: -len(kv[0])) if sort_longest else list(rules)
    for old, new in items:
        n = text.count(old)
        if n:
            hits[old] = n
            text = text.replace(old, new)
    return text, hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--front")
    ap.add_argument("--rules", required=True)
    ap.add_argument("--out-prefix", required=True)
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--report")
    a = ap.parse_args()

    rules = json.load(io.open(a.rules, encoding="utf-8-sig"))
    title = [tuple(x) for x in rules.get("title_fix", [])]
    scene = [tuple(x) for x in rules.get("scene_fix", [])]
    prop = [tuple(x) for x in rules.get("prop_fix", [])]
    names = [tuple(x) for x in rules.get("name_fix", [])]
    honor = [tuple(x) for x in rules.get("honor_fix", [])]
    en = [tuple(x) for x in rules.get("en_fix", [])]
    forbid = rules.get("forbid_after", [])

    src_body = io.open(a.input, encoding="utf-8-sig").read()
    src_front = io.open(a.front, encoding="utf-8-sig").read() if a.front else None

    def pipeline(t):
        t, h0 = apply_list(t, title, False)
        t, h3 = apply_list(t, honor, False)
        t, h1 = apply_list(t, scene, True)
        t, h5 = apply_list(t, prop, True)
        t, h2 = apply_list(t, names, True)
        t, h4 = apply_list(t, en, False)
        return t, (h1, h2, h3, h4, h0, h5)

    old_keys = ([k for k, _ in title] + [k for k, _ in scene]
                + [k for k, _ in prop] + [k for k, _ in names])
    cascade = []
    for src, dst in list(title) + list(honor) + list(en) + list(scene) + list(prop) + list(names):
        for k in old_keys:
            if k != src and k in dst:
                cascade.append("%s -> %s \u4e0e\u65e7\u952e %s \u91cd\u53e0" % (src, dst, k))
    dup = [k for k, c in collections.Counter(
        [k for k, _ in scene] + [k for k, _ in prop] + [k for k, _ in names]).items() if c > 1]

    new_body, (sc_h, nm_h, ho_h, en_h, ti_h_b, pr_h) = pipeline(src_body)
    # 剧名命中数：正文与卷首都算（旧版只在传了 --front 时才绑定 ti_h，不传就 UnboundLocalError）
    ti_h = collections.Counter(ti_h_b)
    new_front = None
    if src_front is not None:
        new_front, (_sc_f, _nm_f, _ho_f, _en_f, ti_h_f, _pr_f) = pipeline(src_front)
        for k, v in ti_h_f.items():
            ti_h[k] = ti_h.get(k, 0) + v

    out = a.outdir.rstrip("\\/")
    io.open(out + "\\" + a.out_prefix + "_body.txt", "w", encoding="utf-8").write(new_body)
    if new_front is not None:
        io.open(out + "\\" + a.out_prefix + "_front.txt", "w", encoding="utf-8").write(new_front)

    whole = new_body + "\n" + (new_front or "")
    residue = {f: whole.count(f) for f in forbid}
    bad = {k: v for k, v in residue.items() if v}

    # 反向 diff：把新稿的专名／场景／道具／敬称／西文名逐一还原成原稿写法，再与原文逐行比对。
    # 注意：本项只依赖 --input 与 --rules，**不依赖 --front**（旧版要求 --front 才跑，是个 bug）。
    rev = new_body
    inv = ([(b, a_) for a_, b in scene] + [(b, a_) for a_, b in prop]
           + [(b, a_) for a_, b in names] + [(b, a_) for a_, b in honor]
           + [(b, a_) for a_, b in en] + [(b, a_) for a_, b in title])
    for b, a_ in sorted(inv, key=lambda kv: -len(kv[0])):
        rev = rev.replace(b, a_)
    la, lb = src_body.split("\n"), rev.split("\n")
    rev_bad = [(i + 1, la[i], lb[i]) for i in range(min(len(la), len(lb))) if la[i] != lb[i]]
    rev_lendiff = len(la) - len(lb)

    def _dups(pairs):
        c = collections.Counter(b for _, b in pairs)
        return {k: v for k, v in c.items() if v > 1}
    dup_new = [("\u573a\u666f\uff08\u53ef\u80fd\u662f\u5408\u5e76\uff0c\u8bf7\u786e\u8ba4\uff09", _dups(scene)),
               ("\u4eba\u540d\uff0f\u79f0\u8c13\uff08\u649e\u540d\uff0c\u5fc5\u987b\u6539\uff09", _dups(names + honor)),
               ("\u9053\u5177\uff08\u649e\u540d\uff0c\u5fc5\u987b\u6539\uff09", _dups(prop))]

    L = ["# 换皮执行报告", "",
         "> 反向 diff 已包含：场景／道具／人名／敬称／西文名（不再要求 --front）。", "",
         "- 输入正文：`%s`" % a.input, "- 规则表：`%s`" % a.rules, "",
         "## 一、替换命中数", "", "| 规则 | 新值 | 命中 |", "|---|---|---|"]
    for label, hits in (("剧名", ti_h), ("场景", sc_h), ("道具", pr_h),
                        ("人名", nm_h), ("敬称", ho_h), ("西文", en_h)):
        for k, v in hits.items():
            newv = dict(list(title) + list(scene) + list(prop) + list(names) + list(honor) + list(en))[k]
            L.append("| %s：%s | %s | %d |" % (label, k, newv, v))
    L += ["", "## 二、规则自检", ""]
    L.append("- \u7ea7\u8054\u51b2\u7a81\uff1a%s" % ("\u3001".join(cascade) if cascade else "\u65e0"))
    L.append("- \u91cd\u590d\u65e7\u952e\uff1a%s" % ("\u3001".join(dup) if dup else "\u65e0"))
    for label, d in dup_new:
        L.append("- \u65b0\u503c\u91cd\u590d\u00b7%s\uff1a%s"
                 % (label, "\u3001".join("`%s`\u00d7%d" % (k, v) for k, v in d.items()) if d else "\u65e0"))
    L += ["", "## \u4e09\u3001\u6b8b\u7559\u68c0\u67e5", ""]
    if bad:
        L.append("**失败**：以下被禁串仍存在 → %s" % bad)
    else:
        L.append("通过：`%s` 全部 0 处。" % "、".join(forbid) if forbid else "未设置 forbid_after。")
    L += ["", "## 四、反向 diff 校验（证明只动了专名／场景／道具）", ""]
    if rev_lendiff:
        L.append("**行数不一致**：原文 %d 行 / 还原后 %d 行（差 %d）；逐行比对只覆盖前 %d 行，"
                 "多出的行请人工确认。"
                 % (len(la), len(lb), rev_lendiff, min(len(la), len(lb))))
        L.append("")
    L.append("把新稿的专名／场景／道具／敬称／西文名逐一还原后与原文逐行比对：**%d 行不一致**。"
             % len(rev_bad))
    for i, x, y in rev_bad[:20]:
        L.append("- L%d · **异常，需人工确认**\n  - 原：%s\n  - 还：%s" % (i, x, y))
    if not rev_bad:
        L.append("除规则表所列专名／场景／道具外，正文零改动。")
    text = "\n".join(L) + "\n"
    if a.report:
        io.open(a.report, "w", encoding="utf-8").write(text)
    print("body->%s ; front->%s" % (a.out_prefix + "_body.txt", (a.out_prefix + "_front.txt") if new_front is not None else "-"))
    print("residue:", residue)
    print("reverse-diff mismatched lines:", len(rev_bad), "| line-diff:", rev_lendiff)
    for label, d in dup_new:
        if d:
            print("duplicate new values:", label, d)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
