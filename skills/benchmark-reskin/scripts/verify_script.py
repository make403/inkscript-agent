# -*- coding: utf-8 -*-
"""剧本结构体检（《冷宫第二季》版式）。

用法:
  python verify_script.py --docx X.docx [--txt X.txt] [--expect-episodes 67] \
      [--forbid "旧名A,旧名B"] [--allow-en "W"] [--report report.md] \
      [--compare stage1_body.txt [--compare-map rules.json] [--min-change 30]]

检查项: 集数连续性 / 场头数量与格式 / 人物行 / 【…】标记 / 说话人一致性 /
        docx 字号与行距 / 正文英文残留 / 禁用串 /
        **标红与标注必须为 0**（本版已废除标红）/ **对白改动率**（--compare）/
        **场次排版**（「人物：」行紧跟场头、排在本场所有 △／对白之前，中间不留空行）/
        **加粗**（第X集 / 场头 / 「人物：」行必须加粗）/
        **语域越档**（阶段一没有、本稿新冒出来的乡土／方言词必须为 0，见 --register-forbid）/
        **文件名集数核对**（文件名写「60集」，正文就得是 60 集）/
        **骨架对照**（--compare 时：场次一一对应、△ 动作行未丢、人物行未缺，需配合 --compare-map 反向还原专名）。
任一项不合格 exit 1。
"""
import argparse, collections, io, json, os, re, sys

EP_RE = re.compile(r"^第(\d+)集$")
SCENE_RE = re.compile(r"^(\d+-\d+)[：:]\s*(日|夜)\s*(内|外|内\/外|外\/内|内|外)\s+(\S.*)$")
SCENE_LOOSE = re.compile(r"^(\d+-\d+)")
SPEAK_RE = re.compile(r"^([\u4e00-\u9fa5·]{1,10})(（[^）]*）)?\s*(OS|VO|vo|os)?\s*[：:]")
MARK_RE = re.compile(r"^【.*】$")
HEAD = {"剧本信息", "剧情简介", "剧情简介：", "故事大纲", "人物设定", "人物小传", "剧集篇幅", "正文"}
APPENDIX_RE = re.compile(r"^附录\s*[：:]?.*$")
MARKER_RE = re.compile(r"【(高光|钩子|卡点|一卡前|二卡前|重点|反转|泪点|爽点|名场面|爆点)】")
MARKER_WORDS = ("高光", "钩子", "卡点", "一卡前", "二卡前", "重点", "反转", "泪点", "爽点", "名场面", "爆点")

# 语域越档词表：常用于口语化时把都市／精英腔改成乡土／市井腔。
# 判定口径 = 「阶段一没有、本稿新冒出来」才算越档；原稿本来就有的（乡土剧/年代剧）不误伤。
DEFAULT_REGISTER_FORBID = ("俺,俺们,俺家,咋整,咋弄,干哈,啥玩意儿,麻溜,得劲儿,带劲儿,贼拉,贼溜,忒,"
                           "老鼻子,老些个,真真儿的,晓得咧,中咧,中不中,娘们儿,老娘们儿,爷们儿,"
                           "腰杆子,票子,钢镚儿,旮旯,赶明儿,后晌,前儿个,后儿个,整挺好")


def load_text(args):
    if args.txt:
        return io.open(args.txt, encoding="utf-8-sig").read()
    from docx import Document
    return "\n".join(p.text for p in Document(args.docx).paragraphs)


SCENE2_RE = re.compile(r"^(\d+-\d+)[：:]")


def _is_dialogue(t):
    if not t or t.startswith("\u25b3") or t.startswith("人物") or t.startswith("第"):
        return False
    if SCENE2_RE.match(t) or t in HEAD:
        return False
    m = SPEAK_RE.match(t)
    return bool(m) and m.group(1) not in HEAD


def _group(lines):
    out, cur = collections.OrderedDict(), None
    for x in lines:
        t = x.strip()
        m = SCENE2_RE.match(t)
        if m:
            cur = m.group(1)
            out.setdefault(cur, [])
            continue
        if cur and t:
            out[cur].append(t)
    return out


def _scenekey(s):
    a, b = s.split("-")[:2]
    return (int(a), int(b))


def language_compare(stage1_path, stage2_text, rules_path=None):
    """阶段一 vs 本稿：对白改动率、△ 动作行丢失/补写、场次与人物行一一对应。

    传了 rules_path 才会把本稿专名反向还原成阶段一写法；因此
    「△ 动作行丢失」「人物行缺失」这两项只在传了 --compare-map 时才判 FAIL。
    """
    s1 = io.open(stage1_path, encoding="utf-8-sig").read().split("\n")
    s2 = stage2_text.split("\n")
    rev_ok = False
    if rules_path:
        rules = json.load(io.open(rules_path, encoding="utf-8-sig"))
        rev = []
        for k in ("honor_fix", "scene_fix", "prop_fix", "name_fix", "en_fix"):
            for old, new in rules.get(k, []):
                if old and new and old != new:
                    rev.append((new, old))
        rev.sort(key=lambda kv: -len(kv[0]))
        j = "\n".join(s2)
        for new, old in rev:
            j = j.replace(new, old)
        s2 = j.split("\n")
        rev_ok = bool(rev)

    g1, g2 = _group(s1), _group(s2)
    d_tot = d2_tot = d_same = 0
    a_tot = a2_tot = a_same = 0
    a_lost, a_added, miss_person = [], 0, []
    changed_eps = set()
    for sc, l1 in g1.items():
        l2 = g2.get(sc, [])

        d1 = [x for x in l1 if _is_dialogue(x)]
        d2 = [x for x in l2 if _is_dialogue(x)]
        c1, c2 = collections.Counter(d1), collections.Counter(d2)
        same_sc = sum((c1 & c2).values())
        d_tot += len(d1)
        d2_tot += len(d2)
        d_same += same_sc
        if same_sc != len(d1):
            changed_eps.add(sc)

        a1 = [x for x in l1 if x.startswith("\u25b3")]
        a2 = [x for x in l2 if x.startswith("\u25b3")]
        a_tot += len(a1)
        a2_tot += len(a2)
        a_same += sum((collections.Counter(a1) & collections.Counter(a2)).values())
        rest = list(a2)
        for x in a1:
            if x in rest:
                rest.remove(x)
            else:
                a_lost.append((sc, x))
        a_added += len(rest)

        p1 = [x for x in l1 if x.startswith("人物")]
        p2 = [x for x in l2 if x.startswith("人物")]
        for x in p1:
            if x not in p2:
                miss_person.append((sc, x))

    miss_sc = sorted(set(g1) - set(g2), key=_scenekey)
    extra_sc = sorted(set(g2) - set(g1), key=_scenekey)
    d_rate = (1 - d_same / d_tot) * 100 if d_tot else 0.0
    a_rate = (1 - a_same / a_tot) * 100 if a_tot else 0.0
    return dict(d_tot=d_tot, d2_tot=d2_tot, d_same=d_same, d_rate=d_rate,
                a_tot=a_tot, a2_tot=a2_tot, a_same=a_same, a_rate=a_rate,
                a_lost=a_lost, a_added=a_added, rev_ok=rev_ok,
                miss_sc=miss_sc, extra_sc=extra_sc, miss_person=miss_person,
                sc_changed=len(changed_eps), sc_tot=len(g1))


def docx_stats(path):
    from docx import Document
    d = Document(path)
    sizes, spacing = collections.Counter(), collections.Counter()
    red = []
    for p in d.paragraphs:
        if not p.text.strip():
            continue
        for r in p.runs:
            if r.font.size:
                sizes[r.font.size.pt] += 1
                break
        rs = [r for r in p.runs if r.text.strip()]
        if rs and all(r.font.color is not None and str(r.font.color.rgb) == "FF0000" for r in rs):
            red.append(p.text.strip())
        ls = p.paragraph_format.line_spacing
        spacing[str(ls.pt) + "pt" if hasattr(ls, "pt") else str(ls)] += 1
    return sizes, spacing, len(d.paragraphs), red


def scene_layout_check(lines):
    """场次排版：「人物：」行必须紧跟场头，是本场第一条内容行（两行之间不留空行）。

    返回 (场头与人物行之间多了空行, 人物行位置错, 整场缺人物行) 三个列表。
    """
    blank_gap, wrong_order, no_person = [], [], []
    n = len(lines)
    for i, x in enumerate(lines):
        s = x.strip()
        if not SCENE_RE.match(s):
            continue
        if i + 1 < n and not lines[i + 1].strip():
            blank_gap.append(s)
        j, first = i + 1, None
        while j < n:
            tt = lines[j].strip()
            if not tt:
                j += 1
                continue
            if SCENE_RE.match(tt) or EP_RE.match(tt):
                break
            first = tt
            break
        if first is None:
            no_person.append(s)
            continue
        if not re.match(r"^人物\s*[：:]", first):
            wrong_order.append("%s —— 场头下第一行是「%s」" % (s, first[:24]))
    return blank_gap, wrong_order, no_person


def docx_bold_check(path):
    """第X集 / 场头 / 「人物：」行在 docx 里必须加粗；返回未加粗的行。"""
    from docx import Document
    missing = []
    for p in Document(path).paragraphs:
        t = p.text.strip()
        if not t:
            continue
        if not (EP_RE.match(t) or SCENE_RE.match(t) or re.match(r"^人物\s*[：:]", t)):
            continue
        if not any(r.font.bold for r in p.runs if r.text.strip()):
            missing.append(t)
    return missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docx", required=True)
    ap.add_argument("--txt")
    ap.add_argument("--expect-episodes", type=int)
    ap.add_argument("--forbid", default="")
    ap.add_argument("--allow-en", default="")
    ap.add_argument("--report")
    ap.add_argument("--require-markers", action="store_true",
                    help="（已废弃，保留兼容）要求每集都有【钩子】和【卡点】")
    ap.add_argument("--compare", help="阶段一正文 txt，用于比对对白改动率")
    ap.add_argument("--compare-map", dest="compare_map",
                    help="规则表 JSON：比对前先用它把新专名反向还原成旧名")
    ap.add_argument("--min-change", dest="min_change", type=float, default=None,
                    help="对白改动率下限（%%），低于则 FAIL；不传则只报数")
    ap.add_argument("--register-forbid", dest="register_forbid", default=DEFAULT_REGISTER_FORBID,
                    help="语域越档词表（逗号分隔）。只统计「阶段一没有、本稿新冒出」的词，命中即越档。"
                         "需配合 --compare 才判越档。")
    ap.add_argument("--no-register-check", dest="no_register_check", action="store_true",
                    help="关闭语域越档检查（乡土剧／年代剧／市井剧用）。")
    ap.add_argument("--max-action-loss", dest="max_action_loss", type=int, default=0,
                    help="允许丢失的 △ 动作行数上限（默认 0）。仅在传了 --compare-map 时生效。")
    ap.add_argument("--no-filename-check", dest="no_filename_check", action="store_true",
                    help="关闭「文件名里的 XX集 与实际集数必须一致」检查。")
    a = ap.parse_args()

    t = load_text(a)
    lines = [x.strip() for x in t.split("\n")]
    L = ["# 剧本结构体检报告", "", "- 文件：`%s`" % (a.txt or a.docx), ""]

    eps = [int(m.group(1)) for x in lines if (m := EP_RE.match(x))]
    gaps = [i for i in range(1, len(eps) + 1) if i not in eps]
    L += ["## 一、集数", "",
          "- 集数：**%d** 集" % len(eps),
          "- 编号连续性：%s" % ("1—%d 连续，无缺号无重复" % len(eps)
                            if not gaps and len(set(eps)) == len(eps) else "异常：缺号 %s" % gaps)]
    if a.expect_episodes is not None:
        L.append("- 与预期比对：%s" % ("一致" if a.expect_episodes == len(eps)
                                else "**不一致**（期望 %d，实际 %d）" % (a.expect_episodes, len(eps))))
    fname = os.path.basename(a.txt or a.docx)
    fm = re.search(r"(\d+)\s*集", fname)
    fname_claim = int(fm.group(1)) if fm else None
    fname_bad = (not a.no_filename_check) and fname_claim is not None and fname_claim != len(eps)
    if fname_claim is not None:
        L.append("- 文件名集数核对：文件名写「%d集」，正文实际 **%d 集** → %s"
                 % (fname_claim, len(eps),
                    "**不一致（必须改文件名或补正文）**" if fname_bad else "一致"))
        L.append("")

    body_start = next((i for i, x in enumerate(lines) if x == "正文"), 0)
    appendix_start = next((i for i, x in enumerate(lines)
                           if i > body_start and APPENDIX_RE.match(x)), len(lines))
    scan = lines[body_start:appendix_start]

    scene_ok, scene_bad = [], []
    for x in scan:
        if SCENE_RE.match(x):
            scene_ok.append(SCENE_RE.match(x).group(4).strip())
        elif SCENE_LOOSE.match(x):
            scene_bad.append(x)
    persons = [re.sub(r"^人物\s*[：:]\s*", "", x) for x in lines if re.match(r"^人物\s*[：:]", x)]
    marks = [x for x in lines if MARK_RE.match(x)]
    declared = set()
    for p in persons:
        for n in re.split(r"[、,，／/]", p):
            n = n.strip()
            if n:
                declared.add(re.sub(r"（[^）]*）", "", n).strip())
    speakers = collections.Counter()
    for x in scan:
        m = SPEAK_RE.match(x)
        if m and not re.match(r"^人物\s*[：:]", x) and not x.startswith("△") and x not in HEAD:
            speakers[m.group(1)] += 1
    rogue = sorted(s for s in speakers if s not in declared)

    L += ["", "## 二、结构", "",
          "| 项 | 数量 |", "|---|---|",
          "| 场头（规范写法） | %d |" % len(scene_ok),
          "| 场头（写法不合规） | %d |" % len(scene_bad),
          "| 「人物：」行 | %d |" % len(persons),
          "| 【…】标记 | %d |" % len(marks),
          "| 去重场景名 | %d |" % len(set(scene_ok)),
          "| 说话人种数 | %d |" % len(speakers), ""]
    if scene_bad:
        L += ["**场头写法不合规（应为 `集号-场序：日/夜 内/外 场景名`）**：", ""]
        L += ["- `%s`" % x for x in scene_bad[:20]]
        L.append("")
    L += ["## 三、说话人一致性", "",
          "未在「人物：」行登记过的说话人（应只有群像／旁白）: %s" % ("、".join(rogue) if rogue else "无"), ""]
    L += ["## 四、场景名清单", "", "　" + "、".join(sorted(set(scene_ok))), ""]
    has_appendix = appendix_start < len(lines)
    L += ["## 四之二、文末附录", "",
          "附录：%s" % ("已检测到 `附录：问题清单`（%d 行，不计入正文/说话人体检）"
                    % (len(lines) - appendix_start) if has_appendix else "无（不强制）"), ""]

    # ---- 亮点标注统计（【高光】【钩子】【卡点】…；只统计正文，附录不计）----
    ep_now, marker_by_ep, bad_marker_lines = None, collections.OrderedDict(), []
    for x in scan:
        me = EP_RE.match(x)
        if me:
            ep_now = int(me.group(1))
            marker_by_ep.setdefault(ep_now, collections.Counter())
            continue
        found = MARKER_RE.findall(x)
        for w in found:
            if ep_now is not None:
                marker_by_ep[ep_now][w] += 1
        if "【" in x and "】" in x:
            for tok in re.findall(r"【[^】]*】", x):
                inner = tok[1:-1]
                if inner in MARKER_WORDS:
                    if x.strip() != tok:  # 必须独占一行
                        bad_marker_lines.append(x.strip())
                elif re.fullmatch(r"[^：:]{0,4}(高光|钩子|卡点|一卡前|重点)[^：:]{0,4}", inner):
                    bad_marker_lines.append(x.strip())
    total_marker = sum(sum(c.values()) for c in marker_by_ep.values())
    ep_missing = [e for e, c in marker_by_ep.items() if not c.get("钩子") or not c.get("卡点")]
    L += ["## 四之三、独行【…】标记（已废除）", "",
          "- 检出：%d 处（**必须为 0**；本版正文一律不加标注）" % total_marker]
    if total_marker:
        L.append("- 分布：%s" % "；".join("第%d集 %d 处" % (e, sum(c.values())) for e, c in marker_by_ep.items()))
    if a.require_markers:
        L.append("- 缺【钩子】或【卡点】的集：%s" % ("、".join("第%d集" % e for e in ep_missing) if ep_missing else "无"))
    L.append("")
    if bad_marker_lines:
        L += ["**标注写法不合规（必须独占一行、且用词在固定表内）**：", ""]
        L += ["- `%s`" % x for x in bad_marker_lines[:20]]
        L.append("")


    sizes, spacing, paras, red_paras = docx_stats(a.docx)
    L += ["## 四之四、标红检查（已废除）", "",
          "- docx 里整行标红的正文行：**%d** 处（**必须为 0**）" % len(red_paras), ""]
    if red_paras:
        L += ["- 前 5 处示例："] + ["  - `%s`" % x[:60] for x in red_paras[:5]] + [""]
    L += ["## 五、docx 版式", "",
          "- 段落数：%d" % paras,
          "- 字号分布：%s（应为 剧名 18pt ×1，其余 10.5pt）" % dict(sorted(sizes.items())),
          "- 行距分布：%s（卷首应为固定值 18pt，正文 1.5）" % dict(spacing), ""]

    # ---- 场次排版与加粗 ----
    blank_gap, wrong_order, no_person = scene_layout_check(scan)
    bold_missing = docx_bold_check(a.docx)
    L += ["## 五之二、场次排版与加粗（必须合格）", "",
          "- 场头与「人物：」行之间多了空行：**%d** 处" % len(blank_gap),
          "- 「人物：」行没紧跟场头：**%d** 处" % len(wrong_order),
          "- 整场没有「人物：」行：**%d** 处" % len(no_person),
          "- 应加粗而未加粗的「第X集／场头／人物：」行：**%d** 处" % len(bold_missing), ""]
    for tag, arr in (("场头后多了空行", blank_gap), ("人物行位置错", wrong_order),
                     ("整场缺人物行", no_person), ("应加粗而未加粗", bold_missing)):
        if arr:
            L += ["**%s**：" % tag] + ["  - `%s`" % x[:60] for x in arr[:10]] + [""]

    body_txt = "\n".join(scan)
    body_clean = re.sub(r"(?i)(os|vo)(?=\s*([（(][^）)]*[)）])?\s*[：:])", "", body_txt)
    body_clean = re.sub(r"(?i)[（(]\s*(os|vo|心声|画外音)\s*[)）]", "", body_clean)
    en_body = sorted(set(re.findall(r"[A-Za-z]{2,}", body_clean)))
    allowed = {x.strip() for x in a.allow_en.split(",") if x.strip()}
    allowed |= {"cm", "m", "km", "kg", "g", "ml"}
    leftover = [x for x in en_body if x not in allowed]
    L += ["## 六、英文残留", "",
          "- 正文：%s" % (leftover if leftover else "无（OS/VO/vo 标记与计量单位不计）"), ""]

    forb = [x.strip() for x in a.forbid.split(",") if x.strip()]
    hits = {f: t.count(f) for f in forb}
    L += ["## 七、禁用串检查", "", "- %s" % (hits if forb else "未设置"), ""]

    # ---- 语域越档检查（口语化 ≠ 乡土化 ≠ 方言化）----
    reg_words = [] if a.no_register_check else [w.strip() for w in a.register_forbid.split(",") if w.strip()]
    reg_intro, reg_rows = [], []
    if a.compare:
        s1_text = io.open(a.compare, encoding="utf-8-sig").read()
        s2_text = "\n".join(scan)
        for w in reg_words:
            c1, c2 = s1_text.count(w), s2_text.count(w)
            reg_rows.append((w, c1, c2))
            if c2 > c1:
                reg_intro.append((w, c1, c2))
    L += ["## 七之二、语域越档检查（口语化 ≠ 乡土化）", "",
          "- 词表：%d 个%s" % (len(reg_words), "" if reg_words else "（已关闭）"),
          "- **阶段一没有、本稿新冒出来的越档词：%d 个**（必须为 0）" % len(reg_intro), ""]
    if not a.compare:
        L += ["- 未提供 `--compare`（阶段一正文），本次只列词表不判越档。建议传上以启用判定。", ""]
    if reg_intro:
        L += ["**越档词明细**（阶段一 → 本稿）：", ""]
        L += ["  - `%s`：%d → %d" % (w, c1, c2) for w, c1, c2 in reg_intro]
        L.append("")
    L += ["- 口径：台词改写只降「书面腔」，不动「雅俗／城乡／精英市井／年龄」档次。",
          "  例：`剧本是给你底气。` → `你腰杆子能硬一点。` 属越档。",
          "  乡土剧／年代剧／市井剧加 `--no-register-check` 关闭本项。", ""]

    lc = None
    if a.compare:
        lc = language_compare(a.compare, t, a.compare_map)
        L += ["", "## 八、语言层改动与骨架对照（阶段一 vs 本稿）", "",
              "- 比对基准：`%s`" % a.compare,
              "- 专名反向还原：%s" % ("已启用（--compare-map）" if lc["rev_ok"]
                                  else "**未启用**（未传 --compare-map；△／人物行对照仅供参考，不作判罚）"),
              "- 对白行：阶段一 %d 行 / 本稿 %d 行；逐字未改 %d 行 → **对白改动率 %.1f%%**"
              % (lc["d_tot"], lc["d2_tot"], lc["d_same"], lc["d_rate"]),
              "- 涉及改动的场：%d / %d 场" % (lc["sc_changed"], lc["sc_tot"]),
              "- △ 动作行：阶段一 %d 行 / 本稿 %d 行；逐字未改 %d 行；"
              "**阶段一有、本稿对不上 %d 行**；本稿新增 %d 行（补写，合法）"
              % (lc["a_tot"], lc["a2_tot"], lc["a_same"], len(lc["a_lost"]), lc["a_added"]),
              "- **场次一一对应**：阶段一 %d 场；缺失 %d 场 / 本稿多出 %d 场"
              % (lc["sc_tot"], len(lc["miss_sc"]), len(lc["extra_sc"])),
              "- **人物行对照**：阶段一有、本稿缺 %d 处" % len(lc["miss_person"]),
              "- 口径：**对白改动率 ≥30% 才算做了语言层**；△ 动作行**除专名替换与阶段一补写外零改动**"
              "（专名差异靠 --compare-map 还原后再比）。", ""]
        for tag, arr, fmt in (
                ("阶段一有、本稿对不上的 △ 动作行", lc["a_lost"], True),
                ("本稿缺失的场次", lc["miss_sc"], False),
                ("本稿多出的场次", lc["extra_sc"], False),
                ("阶段一有、本稿缺的人物行", lc["miss_person"], True)):
            if arr:
                L += ["**%s**：" % tag]
                for item in arr[:10]:
                    if fmt:
                        L.append("  - %s · `%s`" % (item[0], item[1][:56]))
                    else:
                        L.append("  - `%s`" % item)
                L.append("")
        if a.min_change is not None:
            L.append("- 下限校验：%s（要求 ≥%.0f%%）"
                     % ("**不合格**" if lc["d_rate"] < a.min_change else "合格", a.min_change))
            L.append("")
    text = "\n".join(L) + "\n"
    if a.report:
        io.open(a.report, "w", encoding="utf-8").write(text)
    print("episodes %d ; scenes %d (bad %d) ; persons %d ; marks %d ; speakers %d"
          % (len(eps), len(scene_ok), len(scene_bad), len(persons), len(marks), len(speakers)))
    print("sizes", dict(sorted(sizes.items())), "spacing", dict(spacing))
    print("english leftover", leftover)
    print("forbidden", hits)
    print("legacy inline markers %d ; red body lines %d" % (total_marker, len(red_paras)))
    print("layout bad: blank-gap %d ; person-position %d ; no-person %d ; not-bold %d"
          % (len(blank_gap), len(wrong_order), len(no_person), len(bold_missing)))
    print("register drift (introduced cross-register words): %d%s"
          % (len(reg_intro), " [check off]" if a.no_register_check else ""))
    if lc is not None:
        print("dialogue changed %.1f%% (%d/%d)" % (lc["d_rate"], lc["d_tot"] - lc["d_same"], lc["d_tot"]))
        print("skeleton: missing-scenes %d ; extra-scenes %d ; action-lost %d ; person-missing %d ; rev-map %s"
              % (len(lc["miss_sc"]), len(lc["extra_sc"]), len(lc["a_lost"]),
                 len(lc["miss_person"]), "on" if lc["rev_ok"] else "off"))
    print("filename episode mismatch:", "YES" if fname_bad else "no")
    fail = bool(gaps) or len(set(eps)) != len(eps) or bool(scene_bad) or any(hits.values()) or bool(leftover) \
        or (a.expect_episodes is not None and a.expect_episodes != len(eps)) \
        or bool(total_marker) or bool(red_paras) or bool(bad_marker_lines) \
        or bool(blank_gap) or bool(wrong_order) or bool(no_person) or bool(bold_missing) \
        or bool(reg_intro) or bool(fname_bad) \
        or (a.require_markers and bool(ep_missing)) \
        or (lc is not None and (bool(lc["miss_sc"]) or bool(lc["extra_sc"]))) \
        or (lc is not None and lc["rev_ok"] and len(lc["a_lost"]) > a.max_action_loss) \
        or (lc is not None and lc["rev_ok"] and bool(lc["miss_person"])) \
        or (lc is not None and a.min_change is not None and lc["d_rate"] < a.min_change)
    print("RESULT:", "FAIL" if fail else "PASS")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
