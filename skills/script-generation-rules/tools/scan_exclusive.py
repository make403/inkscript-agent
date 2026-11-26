# -*- coding: utf-8 -*-
r"""scan_exclusive.py -- 排他性 / 程度 断言唯一性校验器（§45.48 ＋ §45.53 ＋ §45.54 · v1.0 新增 · v1.0 扩展 · v1.0 粒度扩充）

用途：扫全库剧卡，抽取「轴代码 × 排他词」共现，按 **分桶** 归组；
      同桶 ≥2 卡且**限定词集合相同（含都为空）**者判 FAIL，否则 WARN。

两种模式：
  默认（排他模式 · §45.50）：排他词 = 首个 | 首部 | 第 1 部 | 第一部 | 首例 | 仅此一例
  --degrees（程度模式 · §45.53）：程度词 = 唯一 | 最大 | 最高 | 最长 | 最多 | 最全 | 最久 | 最早
                                           | 最佳 | 最强 | 最狠 | 最惨 | 最少 | 第一

分桶（§45.54 · v1.0 新增 · 修 v1.0 误判）：
  1. **序数声明另桶** —— 断言窗口内出现「第 N 部 / 第 N 例 / 第 N 次」（**N ≥ 2**）者，
     归入「码/序数」桶（如 NM01/2），**不与「首个 / 首部」同桶比较**。
     依据：v1.0 裁定 NM01 首部 = D-HG-013 后，D-HG-007（第 2 部）与 D-HG-017（第 3 部）
     属**合法序数引用**，旧版却与 D-HG-013 的「首个」同桶 -> 误判 FAIL。
  2. **首部卡无需豁免** —— 首部卡（组内卡号最小、且写「首个 / 首部」而无序数）保留原写法：
     若另有卡也写「首个」且粒度相同 -> 仍判 FAIL（这才是真重复）。
  3. 序数桶内**同一 N** 出现 ≥2 卡且粒度相同 -> FAIL（两人都称「第 2 部」= 真重复）。

口径：
  1. 断言 = 轴代码与排他 / 程度词在 <=18 字内共现，
     且中间不含 换行 / 。 / ； / ; / 双引号 / 」 / ） 。
  2. 粒度限定词（命中即进入该卡的「限定词集合」）：
     子型码（-A / -B / -C / -D · 后不接字母数字；**v1.0 扩充**：`NM01-TC9` / `PH02-D` /
            `NM16-C2` 形态的**完整子型码**，须由轴码前缀开启 → 不误吞 `D-HG-xxx`）
     引用语（「…」，1–12 字）
     粒度词（**v1.0 扩充**：支型 / 子型 —— 用于「同轴但不同粒度计数」的显式声明）
     关系式词组（主引擎 / 副引擎 / 主母题 / 副母题 / 女性主角 / 男频 / 双马甲 / 双向 / 准姻亲 /
                 同一关系位 / 大叔 / 替身 / 单向 / 换脸 / 姻亲 / 身份型 /
                 本事型 / 守护型 / 博弈型 / 重生先知 / 单集时长）
     命中「0 部 / 未验证 / 未启用」的限定词一律剔除（那是零起点标记，不是粒度限定）。
  3. 判定：同桶 ≥2 卡 -> 计算各卡限定词集合；**任意两卡集合相同（含都为空）-> FAIL**；
     集合两两不同 -> WARN（粒度可辨，仅登记）。
     同桶 ≥2 卡且集合全空时，若 ≥2 卡带零起点标记 -> reason 记「零起点冲突」。

轴代码范围：NM / PH / CR / RL / ST / EF / TZ / TX / **M1-M5**（v1.0 依据 GAP-404 纳入；
先匹配 NM/PH 等双字母码，故 NM01 不会被误读成 M1 —— 见 --selftest 单元断言）。
程度模式豁免（不纳入治理 · §45.53）：最后 / 最低 / 最初 / 最终 / 最快 / 最先
  —— 属叙事序位（「最后才揭晓」）、数值定位（「台词占比最低」「优先级最低」）、
     速度描述，非「全库唯一性」声明。
比较域（仅作报告属性，不参与判定）：全库 / 本司 / 库内 / 语料 / 本批 / 组内 / 同位 / 本剧 / 全剧 / 当前。

用法：
  python scan_exclusive.py <corpus_root> [--degrees] [--json <out.json>] [--quiet]
  python scan_exclusive.py --selftest
指针豁免（§45.55 · v1.0 修）：断言窗口内出现**赋值式指针**（首个/首部/首例/第 N 部 紧跟 = 为 是）
  者视为「指向他卡的指针」而非自证声称，跳过 —— 如 `首部 = D-HG-013`、`第 2 部 = D-HG-007`。
  旧版规则「后 12 字内出现 D-HG-NNN 即跳过」**作废**：其正则写作 D-HG@@S@@d{3}，
  与实际用例 `D-HG-024`（带连字符）**从未命中**；且语义过宽，会吞掉「第 3 部依据（D-HG-024 / 027）」这类真自称。
v1.0 粒度扩充（GAP-462）：**`NM01-TC9` 式子型码**与 **支型 / 子型** 入粒度词表 —— I 批 `D-HG-079`
  的「`NM01-TC9` 支型第 3 部」与 `D-HG-017` 的「`NM01` 主引擎第 3 部」**粒度不同**，旧版判 `NM01/3`
  同粒度重复属**误报**；同一子型码内部的同序数仍照常判 FAIL（不放松）。
退出码：0 = 无 FAIL；1 = 存在 FAIL（或读取失败为 2）。
"""
import io, os, re, sys, json, glob

FIRST = "(?:首个|首部|首例|仅此一例|第\\s*(?:[0-9]{1,2}|[一二三四五六七八九十]{1,3})\\s*部)"
DEG   = "(?:唯一|最大|最高|最长|最多(?!叠加)|最全|最久|最早|最佳|最强|最狠|最惨|最少|第一)"
DEG_EXEMPT = ["最后", "最低", "最初", "最终", "最快", "最先"]
DEG_LABEL  = ["叠加"]   # v1.0 新增（GAP-496）：「**最多叠加**」是 `§6.1` **ST 设定层的统一字段名**（代价 / 限制 / 失效条件 / 冲突 NM / **最多叠加**），**不是「全库唯一性」声明** → 不入程度模式治理；同时实现文档已声明的 `DEG_EXEMPT` 跳过口径
CODE  = "(?<![0-9A-Za-z])(?:NM\\d{1,2}|PH\\d{1,2}|CR\\d{2}|RL\\d{2}|ST\\d{2}|EF\\d{2}|TZ\\d|TX\\d+(?:\\.\\d+)?|M[1-5](?![0-9]))"
NL = chr(10); Q = chr(34)
GAP = "[^" + NL + "。；;" + Q + "」）)]{0,18}?"

ZERO = ["0 部", "0部", "未验证", "未启用"]
QUAL_WORDS = ["主引擎", "副引擎", "主母题", "副母题", "女性主角", "男频", "双马甲", "双向", "准姻亲",
              "同一关系位", "大叔", "替身", "单向", "换脸", "姻亲", "身份型",
              "本事型", "守护型", "博弈型", "重生先知", "单集时长", "built 库", "支型", "子型"]
QUAL_RX = re.compile("-[A-D](?![A-Za-z0-9])|(?:NM|PH|ST|CR|RL|EF|TZ|TX)[0-9]{1,2}-[A-Z]{1,3}[0-9]{0,2}(?![A-Za-z0-9])|「[^」]{1,12}」")
SCOPES = ["全库", "本司", "库内", "语料", "本批", "组内", "同位", "本剧", "全剧", "当前"]
NUM = "(?:[0-9]{1,2}|[一二三四五六七八九十]{1,3})"
PTR_RX = re.compile("\\s*[=为是]")
PROSPECT = ["待第", "待验证", "待补", "尚未", "拟新增", "预计", "预期", "留待"]


ORD_RX = re.compile("第\\s*([2-9]|1[0-9]|[二三四五六七八九十]{1,3})\\s*(?:部|例|次)")
ORD_CN = {"二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
          "十": 10, "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15}

def _ordn(tw):
    m = ORD_RX.search(tw)
    if not m:
        return None
    t = m.group(1)
    return int(t) if t.isdigit() else ORD_CN.get(t)

def _rx(mode):
    w = DEG if mode == "deg" else FIRST
    return (re.compile("(" + CODE + ")" + GAP + "(" + w + ")"),
            re.compile("(" + w + ")" + GAP + "(" + CODE + ")"))

def assertions(text, mode="first"):
    rxa, rxb = _rx(mode)
    out = []
    for rx, rev in ((rxa, False), (rxb, True)):
        pos = 0
        while True:
            m = rx.search(text, pos)
            if not m:
                break
            pos = m.start() + 1
            code = m.group(1) if not rev else m.group(2)
            wend = m.end(2) if not rev else m.end(1)
            dw = m.group(2) if not rev else m.group(1)
            if mode == "deg" and any((dw + x) in text[max(0, wend - 2):wend + 2] for x in DEG_LABEL):
                continue
            if PTR_RX.match(text[wend:wend + 4]):
                continue
            a = max(0, m.start() - 40); b = min(len(text), m.end() + 40)
            win = text[a:b]
            tw = text[max(0, m.start() - 14):m.end() + 26]
            toks = set(QUAL_RX.findall(tw)) | set(w for w in QUAL_WORDS if w in tw)
            toks = set(t.strip("「」") for t in toks)
            if ("非" in tw) or ("不是" in tw):
                toks.add("否定式")
            if any(p in tw for p in PROSPECT):
                toks.add("前瞻式")
            toks = set(t for t in toks if not any(z in t for z in ZERO))
            ordn = _ordn(tw)
            out.append({
                "code": code, "kind": ("ordinal" if ordn else "first"), "ord": ordn,
                "bucket": code + ("/" + str(ordn) if ordn else ""),
                "hit": m.group(0),
                "zero": any(z in win for z in ZERO),
                "scope": any(s in tw for s in SCOPES),
                "tokens": sorted(toks),
                "ctx": win.replace(NL, " "),
            })
    return out

def classify(groups):
    fails, warns = [], []
    for bucket in sorted(groups):
        items = groups[bucket]
        cards = sorted(set(i["card"] for i in items))
        if len(cards) < 2:
            continue
        per = {}
        for i in items:
            per.setdefault(i["card"], set()).update(i["tokens"])
        keys = [tuple(sorted(v)) for v in per.values()]
        dup = any(keys[i] == keys[j] for i in range(len(keys)) for j in range(i + 1, len(keys)))
        zero = sorted(set(i["card"] for i in items if i["zero"]))
        if dup:
            reason = "零起点冲突" if (len(zero) >= 2 and all(not k for k in keys)) else "同粒度重复"
            fails.append({"code": bucket, "reason": reason, "cards": cards, "tokens": {k: list(v) for k, v in per.items()}, "items": items})
        else:
            warns.append({"code": bucket, "reason": "粒度可辨", "cards": cards, "tokens": {k: list(v) for k, v in per.items()}, "items": items})
    return fails, warns

def _collect(files_or_root, mode):
    groups = {}
    if isinstance(files_or_root, dict):
        pairs = [(did, t) for did, t in files_or_root.items()]
    else:
        pairs = [(os.path.basename(p)[:-5], io.open(p, encoding="utf-8", errors="replace").read())
                 for p in sorted(glob.glob(os.path.join(files_or_root, "cards", "*.json")))]
    for did, t in pairs:
        for a in assertions(t, mode):
            a["card"] = did
            groups.setdefault(a["bucket"], []).append(a)
    return len(pairs), groups

def scan(root, quiet=False, mode="first"):
    n, groups = _collect(root, mode)
    if n == 0:
        print("[!] 未找到剧卡：%s" % os.path.join(root, "cards"))
        return 2
    fails, warns = classify(groups)
    if not quiet:
        label = "程度断言（--degrees）" if mode == "deg" else "排他性断言"
        allit = [i for v in groups.values() for i in v]
        nscope = len([i for i in allit if i["scope"]])
        nord = len([i for i in allit if i["kind"] == "ordinal"])
        print("=== scan_exclusive · %s · %s ===" % (root, label))
        print("剧卡 %d · 断言命中 %d 条 · 分桶 %d 个 · 序数桶 %d 条 · 带比较域 %d 条" % (
            n, len(allit), len(groups), nord, nscope))
        if mode == "deg":
            print("豁免词（不纳入）：" + " / ".join(DEG_EXEMPT))
        print("")
        print("---- FAIL（%d 组）----" % len(fails))
        for f in fails:
            print("  [%s] %s -> %s" % (f["reason"], f["code"], ",".join(f["cards"])))
            for c in f["cards"]:
                print("      限定 %-11s %s" % (c, f["tokens"].get(c)))
            for i in f["items"]:
                print("      %-11s %s" % (i["card"], i["ctx"]))
        print("")
        print("---- WARN（%d 组 · 粒度可辨，仅登记）----" % len(warns))
        for w in warns:
            print("  %s -> %s" % (w["code"], ",".join(w["cards"])))
            for c in w["cards"]:
                print("      限定 %-11s %s" % (c, w["tokens"].get(c)))
        print("")
        print("结论：FAIL %d · WARN %d ｜ %s" % (len(fails), len(warns), "通过" if not fails else "未通过"))
    return {"mode": mode, "cards": n, "fails": fails, "warns": warns}

def _run(files, mode="first"):
    _, groups = _collect(files, mode)
    f, w = classify(groups)
    return "FAIL" if f else ("WARN" if w else "NONE")

def _codes(text, mode="first"):
    return sorted(set(a["code"] for a in assertions(text, mode)))

def _buckets(text, mode="first"):
    return sorted(set(a["bucket"] for a in assertions(text, mode)))

def selftest():
    cases = [
        ("同码同粒度两卡", {"A.json": "本司 NM01 首个样本 ............", "B.json": "本司 NM01 首个样本 ............"}, "FAIL", "first"),
        ("子型限定可辨", {"A.json": "本司 NM01 首个样本 .........", "B.json": "本司 NM01 首部「大叔文学」样本 ........."}, "WARN", "first"),
        ("零起点冲突", {"A.json": "NM15 首个样本（原「未验证（0 部）」）", "B.json": "NM15 首部样本（此前 0 部）"}, "FAIL", "first"),
        ("单卡不成组", {"A.json": "本司 NM07 荒诞解压首个样本 ......"}, "NONE", "first"),
        ("异码不同组", {"A.json": "本司 NM01 首个样本 ...", "B.json": "本司 PH02 首个样本 ..."}, "NONE", "first"),
        ("子型码可辨", {"A.json": "首例 PH03-E 替身马甲 ....", "B.json": "首部「双马甲（PH03-B）」样本 ...."}, "WARN", "first"),
        ("主副引擎可辨", {"A.json": "本司 NM15 **副引擎**首个样本（原「未验证（0 部）」）", "B.json": "本司 NM15 主引擎首部样本（此前 0 部）"}, "WARN", "first"),
        ("M 轴同粒度两卡", {"A.json": "本司首部以 M1 为主母题的样本", "B.json": "本司首部以 M1 为主母题的样本"}, "FAIL", "first"),
        ("M 轴主副可辨", {"A.json": "M1 主母题样本（本司首部）", "B.json": "M1 副母题样本（本司首部）"}, "WARN", "first"),
        ("程度·同粒度两卡", {"A.json": "本剧是库内唯一 TZ3 样本", "B.json": "本剧是库内唯一 TZ3 样本"}, "FAIL", "deg"),
        ("程度·子型可辨", {"A.json": "本剧是库内唯一 TZ3 样本", "B.json": "库内唯一 TZ3「八零后妈」样本"}, "WARN", "deg"),
        ("程度·异码不同组", {"A.json": "本剧是库内唯一 TZ3 样本", "B.json": "本剧是库内唯一 CR07 样本"}, "NONE", "deg"),
        ("首部 + 序数 不算重复", {"A.json": "本司 NM01 的首个样本（此前 0 部）", "B.json": "本司 NM01 第 2 部样本（首部 = D-HG-013）"}, "NONE", "first"),
        ("同序数才是重复", {"A.json": "本司 NM07 第 2 部样本 ......", "B.json": "本司 NM07 第 2 部样本 ......"}, "FAIL", "first"),
        ("首部 + 子型首部 可辨", {"A.json": "本司 NM01 的首个样本（此前 0 部）", "B.json": "本司 NM01 首部「大叔文学」样本"}, "WARN", "first"),
        ("赋值式指针不算声称", {"A.json": "本司 NM01 的首个样本（此前 0 部）", "B.json": "本司 NM01 第 2 部实测（首部 = D-HG-013）"}, "NONE", "first"),
        ("前瞻式可辨", {"A.json": "本剧是 PH37 的第 2 部样本 ......", "B.json": "待第 2 部 PH37 样本验证 ......"}, "WARN", "first"),
        ("指针后的自称不被吞", {"A.json": "本剧是 RL15 的第 2 部样本（第 1 部为 D-HG-002）", "B.json": "RL15 为第 2 部依据（D-HG-002）"}, "FAIL", "first"),
    ]
    units = [
        ("NM01 不误读为 M1", _codes("本司 NM01 首个样本 ......", "first"), ["NM01"]),
        ("M1 正确识别", _codes("本司首部以 M1 为主母题的样本", "first"), ["M1"]),
        ("NM16 不误读为 M1", _codes("NM16 不可逆失去首个样本", "first"), ["NM16"]),
        ("程度词 唯一", _codes("本剧是库内唯一 TZ3 样本", "deg"), ["TZ3"]),
        ("豁免 最后 不入码", _codes("NM16 最后才揭晓", "deg"), []),
        ("序数分桶 第 2 部", _buckets("本司 NM01 第 2 部样本", "first"), ["NM01/2"]),
        ("首部不分桶", _buckets("本司 NM01 的首个样本", "first"), ["NM01"]),
        ("第 1 部 归首桶", _buckets("本司 NM07 第 1 部样本", "first"), ["NM07"]),
    ]
    ok = 0; tot = 0
    for idx, (name, files, want, mode) in enumerate(cases, 1):
        got = _run(files, mode); tot += 1
        flag = "OK" if got == want else "NG"
        ok += (got == want)
        print("  %2d. %-18s [%-5s] want=%-4s got=%-4s %s" % (idx, name, mode, want, got, flag))
    print("  ---- 单元断言（轴码 / 分桶识别）")
    for idx, (name, got, want) in enumerate(units, 1):
        tot += 1
        flag = "OK" if got == want else "NG"
        ok += (got == want)
        print("  %2d. %-18s want=%-12s got=%-12s %s" % (idx, name, want, got, flag))
    print("  --selftest：%d / %d 通过" % (ok, tot))
    return 0 if ok == tot else 1

def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    mode = "deg" if "--degrees" in sys.argv else "first"
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        sys.exit(2)
    root = args[0]
    res = scan(root, quiet=("--quiet" in sys.argv), mode=mode)
    if isinstance(res, int):
        sys.exit(res)
    if "--json" in sys.argv:
        k = sys.argv.index("--json")
        if k + 1 < len(sys.argv):
            io.open(sys.argv[k + 1], "w", encoding="utf-8", newline="\n").write(
                json.dumps(res, ensure_ascii=False, indent=2) + NL)
    sys.exit(1 if res["fails"] else 0)

main()
