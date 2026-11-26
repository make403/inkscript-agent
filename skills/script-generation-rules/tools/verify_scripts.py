# -*- coding: utf-8 -*-
r"""verify_scripts.py —— 台词原文语料层入库闸（v1.0 新建 · GAP-652）

用途：对 corpus/scripts/*.json 逐部体检，防止「解析层假数据」静默进入学习层。
      本闸的由来：D-HG-111《七零改嫁》卷首 40 条分集梗概被当成 40 集正文解析 →
      语料层记录「80 集」、并产生 39 条 who=结尾钩子 的假台词，一路无人发现。

判定（三层）：
  FAIL（结构不可能 · 必须修，退出码 1）
    F1  集号重复（同一集号出现两次以上）
    F2  假说话人（who ∈ 元数据黑名单：人物 / 主要人物 / 出场人物 / 时 / 景 / 人 / 说明 /
        结尾钩子 / 备注 / 原稿没有 …）
    F3  解析集数 = 0，而剧卡 episodes_total ≥ 2（等于没解析出来）
    F4  场头行被当台词（who 形如 `1-1`、`场景1`、`第N集`）
  WARN（口径可疑 · 登记不改数）
    W1  解析集数 ≠ 剧卡 episodes_total / source_declared_N
    W2  解析集数 < 剧卡 episodes_analyzed 的 60%（源文归属可能选错 / 源为大纲稿）
    W3  覆盖率 < 0.90（大量行未被分类）
    W4  台词行占比 < 30%（可能把散文大纲当剧本）
    W5  说话人数 > 60（疑似把正文里的冒号句全当台词）
    W6  剧卡 episodes_total 与 source_declared_N 互不一致（卡自身打架）
    W7  profile.data_quality = degraded

用法：
    python verify_scripts.py <corpus_root> [drama_id ...] [--md <报告.md>]
    python verify_scripts.py ...\short-drama-script\corpus
退出码：0 = 无 FAIL；1 = 存在 FAIL
"""
import io, os, re, sys, json, glob

META_WHO = {"人物", "主要人物", "出场人物", "人物表", "角色表", "角色", "时", "景", "人",
            "时间", "地点", "场景", "说明", "备注", "备注说明", "结尾钩子", "钩子", "集名",
            "剧情", "故事", "大纲", "分集大纲", "原稿没有", "剧本信息", "人物设定", "剧情简介"}
SCENE_WHO = re.compile(r"^\d{1,3}\s*[-\u2013\u2014]\s*\d{1,2}$|^场景\s*\d|^[#>*]{0,6}\s*第\s*\d+\s*集$")


def load(path):
    return json.load(io.open(path, encoding="utf-8"))


def audit_one(corpus_root, did):
    sp = os.path.join(corpus_root, "scripts", did + ".json")
    pp = os.path.join(corpus_root, "voice-profiles", did + ".json")
    cp = os.path.join(corpus_root, "cards", did + ".json")
    if not os.path.exists(sp):
        return None
    script = load(sp)
    prof = load(pp) if os.path.exists(pp) else {}
    card = load(cp) if os.path.exists(cp) else {}
    eps = [e["ep"] for e in script.get("body", [])]
    dup = sorted({n for n in eps if eps.count(n) > 1})
    who = {}
    dia = 0
    total_lines = 0
    scene_who = 0
    for e in script.get("body", []):
        for sc in e.get("scenes", []):
            for l in sc.get("lines", []):
                total_lines += 1
                if l.get("type") in ("dialogue", "vo"):
                    dia += 1
                    w = (l.get("who") or "").strip()
                    who[w] = who.get(w, 0) + 1
                    if SCENE_WHO.match(w):
                        scene_who += 1
    bad_who = sorted((w, c) for w, c in who.items() if w in META_WHO)
    n = len(eps)
    cardN = card.get("episodes_total")
    declN = card.get("source_declared_N")
    anaN = card.get("episodes_analyzed")
    cov = prof.get("coverage")
    fail, warn = [], []
    if dup:
        fail.append("F1 集号重复 %d 个: %s" % (len(dup), dup[:8]))
    if bad_who:
        fail.append("F2 假说话人 %d 个: %s" % (len(bad_who), bad_who[:6]))
    if n == 0 and (cardN or 0) >= 2:
        fail.append("F3 解析集数 0（卡片声明 %s 集）" % cardN)
    if scene_who:
        fail.append("F4 场头被当台词 %d 条" % scene_who)
    if cardN and n != cardN:
        warn.append("W1 解析集数 %d ≠ 卡片 episodes_total %s" % (n, cardN))
    if declN and n != declN and (not cardN or cardN == n):
        warn.append("W1 解析集数 %d ≠ source_declared_N %s" % (n, declN))
    if anaN and n < 0.6 * anaN:
        warn.append("W2 解析集数 %d < analyzed %s 的 60%%" % (n, anaN))
    if cov is not None and cov < 0.90:
        warn.append("W3 覆盖率 %.3f < 0.90" % cov)
    if total_lines and dia / float(total_lines) < 0.30:
        warn.append("W4 台词行占比 %.1f%% < 30%%" % (100.0 * dia / total_lines))
    if len(who) > 60:
        warn.append("W5 说话人 %d 个 > 60" % len(who))
    if cardN and declN and cardN != declN:
        warn.append("W6 卡内打架: episodes_total %s ≠ source_declared_N %s" % (cardN, declN))
    if prof.get("data_quality") == "degraded":
        warn.append("W7 profile.data_quality = degraded")
    return {"drama_id": did, "title": script.get("title", ""), "episodes": n,
            "ep_dup": len(dup), "dialogue_lines": dia, "speakers": len(who),
            "coverage": cov, "card_N": cardN, "card_declared_N": declN,
            "card_analyzed": anaN, "FAIL": fail, "WARN": warn}


def main():
    args = [a for a in sys.argv[1:]]
    md = None
    if "--md" in args:
        i = args.index("--md"); md = args[i + 1]; del args[i:i + 2]
    root = args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "corpus")
    root = os.path.abspath(root)
    want = args[1:] or None
    ids = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(root, "scripts", "*.json")))
    if want:
        ids = [i for i in ids if i in set(want)]
    rows = [r for r in (audit_one(root, i) for i in ids) if r]
    nf = sum(1 for r in rows if r["FAIL"])
    nw = sum(1 for r in rows if r["WARN"])
    print("== verify_scripts == 语料 %d 部 | FAIL %d | WARN %d | 干净 %d"
          % (len(rows), nf, nw, sum(1 for r in rows if not r["FAIL"] and not r["WARN"])))
    for r in rows:
        for x in r["FAIL"]:
            print("  FAIL  %-11s %s" % (r["drama_id"], x))
        for x in r["WARN"]:
            print("  warn  %-11s %s" % (r["drama_id"], x))
    io.open(os.path.join(root, "_scripts_audit.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps({"n": len(rows), "fail": nf, "warn": nw, "rows": rows}, ensure_ascii=False, indent=1))
    print("报告：", os.path.join(root, "_scripts_audit.json"))
    if md:
        L = ["# 台词原文语料层体检报告（tools/verify_scripts.py · v1.0）", "",
             "- 语料 %d 部 ｜ **FAIL %d** ｜ WARN %d ｜ 干净 %d" % (len(rows), nf, nw,
                                                                     sum(1 for r in rows if not r["FAIL"] and not r["WARN"])),
             "", "| 剧号 | 剧名 | 解析集数 | 卡集数 | analyzed | 说话人 | 覆盖率 | FAIL | WARN |",
             "|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r["drama_id"], r["title"], r["episodes"], r["card_N"], r["card_analyzed"],
                r["speakers"], r["coverage"], "；".join(r["FAIL"]) or "—", "；".join(r["WARN"]) or "—"))
        io.open(md, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
        print("报告：", md)
    sys.exit(1 if nf else 0)


if __name__ == "__main__":
    main()