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
        **文件名集数核对**（文件名写「60集」，正文就得是 60 集）/ **剧名长度**（去书名号后不得超过 N 字符，
        后台提审硬限制，--max-title-len 改上限、--no-title-check 关闭）/
        **衣物称谓一致性**（同一件衣服在全稿出现多种叫法即判 FAIL，可用 --no-costume-check 关闭）/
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
# 正文起始标题：`正文` / `四、正文` / `四、剧本正文`
BODY_HEAD_RE = re.compile(r"^(?:[一二三四五六七八九十0-9]+[、.．]\s*)?(?:剧本)?正文$")
MARKER_RE = re.compile(r"【(高光|钩子|卡点|一卡前|二卡前|重点|反转|泪点|爽点|名场面|爆点)】")
MARKER_WORDS = ("高光", "钩子", "卡点", "一卡前", "二卡前", "重点", "反转", "泪点", "爽点", "名场面", "爆点")

# 语域越档词表：常用于口语化时把都市／精英腔改成乡土／市井腔。
# 判定口径 = 「阶段一没有、本稿新冒出来」才算越档；原稿本来就有的（乡土剧/年代剧）不误伤。
DEFAULT_REGISTER_FORBID = ("俺,俺们,俺家,咋整,咋弄,干哈,啥玩意儿,麻溜,得劲儿,带劲儿,贼拉,贼溜,忒,"
                           "老鼻子,老些个,真真儿的,晓得咧,中咧,中不中,娘们儿,老娘们儿,爷们儿,"
                           "腰杆子,票子,钢镚儿,旮旯,赶明儿,后晌,前儿个,后儿个,整挺好")


# ---- 衣物称谓一致性（一套衣服一个名字）----
# 不建登记表：直接从正文抽「颜色／花色／材质 + 服饰词」，再按「角色 + 服饰本体 + 花色 + 色系」归并。
COSTUME_NOUNS = tuple(sorted({
    "连衣裙", "百褶裙", "半身裙", "旗袍", "长裙", "短裙", "裙子", "裙",
    "西装", "西服", "西服套装", "西装外套", "风衣", "大衣", "外套", "夹克", "衬衫", "衬衣",
    "毛衣", "针织衫", "卫衣", "马甲", "背心", "礼服", "婚纱", "制服", "军便服", "工装", "工装外套",
    "校服", "工服", "睡衣", "浴袍", "唐装", "夹袄",
    "披风", "长袍", "斗篷", "棉袄", "袄", "羽绒服", "棉服",
    "牛仔裤", "长裤", "短裤", "裤子", "套装", "围裙", "罩衫", "龙袍", "盔甲", "铠甲",
    "僧袍", "道袍", "围巾", "丝巾", "领带", "领结",
    "便帽", "鸭舌帽", "软帽", "礼帽", "毡帽", "草帽", "帽子", "头盔",
    "靴子", "皮鞋", "高跟鞋", "运动鞋",
    "邮包", "帆布包", "斜挎包", "手提包", "背包", "书包",
    "耳环", "耳钉", "项链", "手镯", "戒指", "玉佩", "发簪",
}, key=len, reverse=True))

# 同一本体的不同叫法先并成一个（`衬衣` ≡ `衬衫`、`鸭舌帽/便帽/软帽` ≡ `帽子`）
GARMENT_CANON = {
    "衬衣": "衬衫", "西服": "西装", "西服套装": "西装", "西装外套": "西装",
    "裙": "裙子", "裤": "裤子", "靴": "靴子",
    "便帽": "帽子", "鸭舌帽": "帽子", "软帽": "帽子", "礼帽": "帽子",
    "毡帽": "帽子", "草帽": "帽子",
    "邮包": "包", "帆布包": "包", "斜挎包": "包", "手提包": "包", "背包": "包", "书包": "包",
    "军便服": "制服", "工装外套": "工装",
}

PATTERN_WORDS = ("千鸟格", "格纹", "格子", "条纹", "碎花", "印花", "波点", "豹纹",
                 "蕾丝", "镂空", "渐变", "拼色", "撞色", "刺绣", "提花", "灯芯绒")
DESCRIPTOR_WORDS = ("樱桃", "草莓", "玫瑰", "蝴蝶", "星星", "爱心", "字母",
                    "几何", "卡通", "纯色", "小碎花")
MATERIAL_WORDS = ("真丝", "亚麻", "棉质", "羊绒", "羊毛", "针织", "雪纺",
                  "缎面", "丝绒", "亮片", "皮革", "毛呢", "呢子")
STYLE_WORDS = ("改良", "短款", "长款", "修身", "宽松", "复古", "新款",
               "做旧", "破旧", "洗旧")

COLOR_WORDS = tuple(sorted({
    "浅白", "米白", "奶白", "月白", "素白", "雪白", "纯白", "象牙白", "惨白", "苍白", "灰白", "银白",
    "浅蓝", "深蓝", "藏青", "宝蓝", "天蓝", "湖蓝", "浅粉", "藕粉", "玫粉", "桃粉",
    "浅灰", "深灰", "烟灰", "银灰", "浅绿", "墨绿", "草绿", "翠绿", "浅黄", "鹅黄", "姜黄", "明黄",
    "大红", "酒红", "枣红", "暗红", "正红", "玫红", "橘红", "浅紫", "深紫", "香芋紫",
    "驼色", "咖色", "棕色", "褐色", "金色", "银色", "黑色", "白色", "红色", "蓝色", "绿色", "黄色",
    "灰色", "紫色", "粉色", "青色", "橙色", "彩色", "米色", "杏色", "裸色", "香槟色", "墨色", "素色",
    "深色", "浅色", "暗色", "亮色", "花色",
    "白", "黑", "红", "蓝", "绿", "黄", "灰", "金", "银", "紫", "粉", "棕", "褐", "驼", "米",
    "青", "橙", "彩", "咖",
}, key=len, reverse=True))
COLOR_MODIFIER_CHARS = set("浅深淡浓米奶月素雪纯皎暗亮艳")
COLOR_CHARS = "红黑白蓝绿黄灰金银紫粉棕褐驼青橙彩咖"
COLOR_CHAR_FAMILY = {
    "白": "白", "素": "白", "雪": "白", "纯": "白", "皎": "白",
    "黑": "黑", "墨": "黑", "乌": "黑", "玄": "黑",
    "红": "红", "朱": "红", "绛": "红", "赤": "红", "粉": "粉", "桃": "粉", "藕": "粉",
    "蓝": "蓝", "靛": "蓝", "青": "青", "绿": "绿", "翠": "绿", "碧": "绿",
    "黄": "黄", "杏": "黄", "金": "金", "橙": "橙", "橘": "橙", "紫": "紫",
    "棕": "棕", "褐": "棕", "驼": "棕", "咖": "棕", "茶": "棕", "栗": "棕", "米": "米", "裸": "米",
    "灰": "灰", "银": "银",
}
COLOR_SPECIAL = (("香槟", "金"), ("象牙", "白"), ("藏青", "青"))

_TOKEN_WORDS = sorted(
    set(PATTERN_WORDS) | set(DESCRIPTOR_WORDS) | set(MATERIAL_WORDS) | set(STYLE_WORDS)
    | {w for w in COLOR_WORDS if len(w) >= 2},
    key=len, reverse=True)
_TOKEN_ALT = "|".join(re.escape(w) for w in _TOKEN_WORDS)
HEAD_RE = re.compile(r"((?:%s|[%s]?[%s]色?|色|的)+)$"
                     % (_TOKEN_ALT, "".join(sorted(COLOR_MODIFIER_CHARS)), COLOR_CHARS))
WINDOW = 12

# 随身道具：跟造型一起写清，方便导演排道具表
PROP_WORDS = ("银锁", "长命锁", "旧皮箱", "皮箱", "公文包", "眼镜", "竹编提篮", "提篮",
              "包裹", "邮包", "信封", "档案袋", "鉴定报告", "小红花", "头巾",
              "围裙", "锄头", "扫帚", "药箱", "听诊器", "B超单", "化验单")
# 下装／发型：造型首现时要能看出「一身」而不是「一件」
BOTTOM_WORDS = ("裤", "裙", "下装", "套装", "连衣裙", "长袍", "大褂")
HAIR_WORDS = ("发", "辫", "髻", "盘", "扎", "剪短", "头巾", "帽", "纱", "鬓")


def costume_head(window):
    m = HEAD_RE.search(window)
    if not m:
        return None
    return m.group(1).replace("的", "")


def costume_phrases(text):
    """抽「颜色／花色 + 服饰词」短语：`△苏晚一袭白色旗袍` → `白色旗袍`。"""
    out = set()
    for noun in COSTUME_NOUNS:
        for m in re.finditer(re.escape(noun), text):
            head = costume_head(text[max(0, m.start() - WINDOW):m.start()])
            if not head:
                continue
            out.add(head + noun)
    keep = []
    for x in sorted(out, key=len, reverse=True):
        if not any(x != y and x in y for y in keep):
            keep.append(x)
    return keep


def color_families(head):
    h = head.replace("的", "")
    fams = []
    for kw, fam in COLOR_SPECIAL:
        if kw in h and fam not in fams:
            fams.append(fam)
    for ch in h:
        fam = COLOR_CHAR_FAMILY.get(ch)
        if fam and fam not in fams:
            fams.append(fam)
    return frozenset(fams)


def color_family(head):
    fams = color_families(head)
    return sorted(fams)[0] if fams else None


def pattern_set(head):
    return frozenset(w for w in list(PATTERN_WORDS) + list(DESCRIPTOR_WORDS) if w in head)


def material_set(head):
    return frozenset(w for w in MATERIAL_WORDS if w in head)


def canon_noun(noun):
    return GARMENT_CANON.get(noun, noun)


def _same_item(a, b):
    """两套写法是否同一件：花色相同、色系可解释、材质不冲突。

    色系规则：一边只有一个颜色（`红格子` vs `红黑格子`）才算同一件的简写；
    `黄绿` 与 `绿红黑` 这种两个以上色块的，不合并。
    """
    fa, pa, ma = a
    fb, pb, mb = b
    if pa != pb:
        return False
    if ma and mb and not (ma & mb):
        return False
    if not fa or not fb:
        return bool(pa)
    small, big = (fa, fb) if len(fa) <= len(fb) else (fb, fa)
    if not small <= big:
        return False
    return len(small) == 1 or len(small) == len(big)


def scene_persons(scan):
    """给每一行标出「本场人物」，用于把服装归属到角色（避免不同角色同款被并成一件）。"""
    out, cur = [], []
    for x in scan:
        if SCENE2_RE.match(x):
            cur = []
        elif x.startswith("人物"):
            body = re.sub(r"^人物\s*[：:]", "", x)
            cur = [re.sub(r"[（(].*?[)）]", "", t).strip()
                   for t in re.split(r"[、，,/]", body) if t.strip()]
            cur = [t for t in cur if t]
        out.append(cur)
    return out


def _pick_name(line, persons, pos, end=None):
    """判断这身衣服穿在谁身上。

    `穿红格子衬衣的雅芳` 是「穿着者后置」，得看短语后面紧跟的名字；
    否则取短语前面最近的名字。
    """
    cands = [(line.find(n), n) for n in persons if n and n in line]
    if not cands:
        return ""
    if end is not None:
        # 只看短语到第一个标点之间：「穿红色外套的雅芳」算她的，「…外套，朝着守田走来」不算
        seg = re.split(r"[，,。；;！？]", line[end:])[0]
        tail = [(end + seg.find(n), n) for n in persons if n and n in seg]
        if tail:
            return min(tail)[1]
    before = [(p, n) for p, n in cands if p <= pos]
    if before:
        return max(before)[1]
    return min(cands)[1]


def costume_records(scan):
    """逐条抽出「谁、在哪一场、穿了什么」，供校验造型是否写全。"""
    persons_by_line = scene_persons(scan)
    rows, scene, per = [], "", []
    for i, x in enumerate(scan):
        if SCENE2_RE.match(x):
            scene = x.strip()
        if SCENE2_RE.match(x):
            per = []
        if persons_by_line[i]:
            per = persons_by_line[i]
        if not x or x in ("人物：",):
            continue
        if x.startswith("人物") or SCENE2_RE.match(x) or x.startswith("第"):
            continue
        speaker = None
        m = SPEAK_RE.match(x)
        if m and not x.startswith("\u25b3"):
            speaker = m.group(1)
        for ph in costume_phrases(x):
            pos = x.find(ph)
            who = speaker or _pick_name(x, per, pos, pos + len(ph))
            if not who and len(per) == 1:
                who = per[0]
            noun = next((n for n in COSTUME_NOUNS if ph.endswith(n)), "")
            head = ph[:len(ph) - len(noun)] if noun else ph
            rows.append(dict(idx=i, scene=scene, char=who or "（未署名）", phrase=ph,
                             noun=canon_noun(noun), head=head,
                             fams=color_families(head), pats=pattern_set(head),
                             mats=material_set(head),
                             props=[w for w in PROP_WORDS if w in x],
                             line=x))
    return rows


def costume_check(scan):
    """同一角色、同一类服饰下，同一色系／花色出现多种写法 = 同装异名。"""
    rows = costume_records(scan)
    groups = collections.defaultdict(list)
    for r in rows:
        groups[(r["char"], r["noun"])].append(r)

    dupes = []
    for (char, noun), rs in sorted(groups.items()):
        phrases = sorted({r["phrase"] for r in rs})
        parent = {ph: ph for ph in phrases}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        sig = {}
        for r in rs:
            sig.setdefault(r["phrase"], (r["fams"], r["pats"], r["mats"]))
        for i, a in enumerate(phrases):
            for b in phrases[i + 1:]:
                if _same_item(sig[a], sig[b]):
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        parent[rb] = ra
        comp = collections.defaultdict(list)
        for ph in phrases:
            comp[find(ph)].append(ph)
        for _, ps in sorted(comp.items()):
            if len(ps) < 2:
                continue
            fams = set()
            for ph in ps:
                fams |= sig[ph][0]
            dupes.append((char, noun, "·".join(sorted(fams)) if fams else "同款", ps))

    conflicts, no_name = outfit_scene_conflict(scan)
    return dict(dupes=dupes, rows=rows, total=len({r["phrase"] for r in rows}),
                by_char=len({r["char"] for r in rows}),
                conflicts=conflicts, no_name=no_name,
                costume_line_bad=costume_line_check(scan),
                intro_missing=outfit_intro_check(rows) + costume_change_check(scan),
                dup_lines=dup_costume_lines(scan))


COSTUME_EMO_WORDS = ("神情", "神色", "表情", "微笑", "冷笑", "皱眉", "落泪", "哭",
                     "点头", "摇头", "抬手", "摊手", "耸肩", "看着", "望向", "转身")


def costume_line_check(scan):
    bad = []
    for x in scan:
        if x.startswith("\u25b3") and "换装" in x:
            hits = [w for w in COSTUME_EMO_WORDS if w in x]
            if hits:
                bad.append((x[:60], hits))
    return bad


def dup_costume_lines(scan):
    """同一场里同一条换装行出现两次 = 复制粘贴事故。"""
    seen, bad, scene = {}, [], ""
    for x in scan:
        if SCENE2_RE.match(x):
            scene = x.strip()
            seen = {}
            continue
        if x.startswith("\u25b3") and "换装" in x:
            if x in seen:
                bad.append((scene, x[:60]))
            seen[x] = 1
    return bad


ACCESSORY_NOUNS = {"帽子", "包", "靴子", "皮鞋", "高跟鞋", "运动鞋", "耳环", "耳钉",
                    "项链", "手镯", "戒指", "玉佩", "发簪", "围巾", "丝巾", "领带", "领结",
                    "头盔", "围裙"}


def outfit_intro_check(rows):
    """每个角色第一次**穿在身上**的那套造型，必须写出「下装」和「发型」——否则资产只能猜。

    帽子／包／鞋／首饰这类配件不作要求。
    """
    first, out = {}, []
    for r in rows:
        if r["noun"] in ACCESSORY_NOUNS:
            continue
        first.setdefault(r["char"], r)
    for char, r in first.items():
        missing = []
        if not any(w in r["line"] for w in BOTTOM_WORDS):
            missing.append("下装")
        if not any(w in r["line"] for w in HAIR_WORDS):
            missing.append("发型")
        if missing:
            out.append((char, r["scene"], r["phrase"], "／".join(missing)))
    return out


def costume_change_check(scan):
    """每一条换装行都必须写全「一身」：上装＋下装＋发型＋（有则）随身道具。

    导演要拿这一行直接排造型，缺下装就只能猜。
    """
    out = []
    for x in scan:
        if not (x.startswith("\u25b3") and "换装" in x):
            continue
        missing = []
        if not any(w in x for w in BOTTOM_WORDS):
            missing.append("下装")
        if not any(w in x for w in HAIR_WORDS):
            missing.append("发型")
        if missing:
            out.append(("换装行", "", x[:60], "／".join(missing)))
    return out


def outfit_scene_conflict(scan):
    """同一场里，换装行之后还在用旧造型描述同一角色 = 同场多套造型冲突。"""
    rows = []
    scene = ""
    for idx, x in enumerate(scan):
        if SCENE2_RE.match(x):
            scene = x.strip()
            continue
        rows.append((idx, scene, x))
    by_scene = collections.defaultdict(list)
    for idx, scene, x in rows:
        by_scene[scene].append((idx, x))

    conflicts, no_name = [], []
    for scene, items in by_scene.items():
        for pos, (idx, x) in enumerate(items):
            if not (x.startswith("\u25b3") and "换装" in x):
                continue
            name = re.sub(r"^\u25b3", "", x).split("换装")[0].strip(" \u3000:：，,。")
            new_outfits = set(costume_phrases(x))
            if not name:
                no_name.append(x[:50])
                continue
            for jdx, y in items[pos + 1:]:
                if name not in y:
                    continue
                for ph in costume_phrases(y):
                    if ph not in new_outfits:
                        conflicts.append((scene, name, ph, y[:50]))
                        break
    return conflicts, no_name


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


ABSTRACT_ONLY = set(
    "愤怒 悲伤 高兴 开心 激动 紧张 震惊 惊讶 害怕 恐惧 无奈 冷漠 平静 焦急 疑惑 担忧 "
    "喜悦 痛苦 愧疚 委屈 慌乱 慌张 兴奋 失落 坚决 严肃 温柔 冷酷 绝望 得意 嘲讽 讥讽 "
    "冷淡 忐忑 不安 释然 愕然 恼怒 急切 急迫 犹豫 沉默 尴尬 欣慰 心疼 不满 不屑 恳求".split())

# 抽象情绪常挂在这些前缀后面（`神情紧张`／`心情急切`），先剥掉再判
ABSTRACT_PREFIXES = ("神情", "神色", "心情", "心里", "心中", "满脸", "一脸", "面露",
                     "面色", "面上", "眉宇", "眼底", "语气", "声音", "表情")

# 这些词说明括号写的是「看得见的状态／神情」，不是光秃秃的抽象情绪。
# 甲方口径：（神情不满）（眼眶泛红）合格；（抓住胳膊，后退半步）不合格。
VISIBLE_CARRIERS = ABSTRACT_PREFIXES + ("眼眶", "眼神", "目光", "眼里", "眼中", "眉头",
                                        "眉梢", "嘴角", "脸色", "额头", "鼻尖", "嘴唇",
                                        "嗓音", "声线", "颤抖", "发抖", "泛红", "发白",
                                        "通红", "涨红", "煞白", "含泪")

# 中性词：标了等于没标，一律禁标（`神色如常` 这种）
NEUTRAL_LABELS = {"神色如常", "神情平静", "神情平和", "面色平静", "神色平静",
                  "面无表情", "神态自若", "若无其事", "如常", "平静", "正常"}

# 肢体调度：属于 △ 的活，不许写进对白括号
BODY_MOTION_WORDS = ("抓住", "抓紧", "拽住", "拉扯", "拉着", "推开", "按住", "抱住", "搂住",
                     "扑上", "踢", "踹", "摔", "掀", "递", "塞", "起身", "站起", "坐下",
                     "后退", "上前", "走到", "走近", "转身", "回头", "抬手", "举手",
                     "点头", "摇头", "低头", "跪下", "握手", "握拳", "拍桌", "指着")


def _core_label(part):
    x = re.sub(r"[^\u4e00-\u9fa5]", "", part)
    for pre in ABSTRACT_PREFIXES:
        if x.startswith(pre) and len(x) > len(pre):
            return x[len(pre):]
    return x


def emotion_check(scan, mode="sparse", max_chars=12, max_ratio=65):
    """对白括号体检。

    mode=sparse（默认）：留白合法，不做「每条都要括号」的强制；
    mode=dense：要求每条对白都有括号（旧口径）；
    mode=off：全关。
    判罚项：只写抽象情绪、写肢体调度、超长、中性词、VO 带动作、同场同角色重复、
    与紧邻 △ 重复、标注过密（sparse 且对白 ≥15 条时）。
    """
    res = dict(missing=[], abstract=[], motion=[], long=[], neutral=[], vo_action=[],
               dup_scene=[], dup_adj=[], examples=[], total=0, marked=0,
               ratio=0.0, over_dense=False, mode=mode)
    if mode == "off":
        return res

    scene = ""
    seen = {}
    last_act = ""
    for x in scan:
        if SCENE2_RE.match(x):
            scene = x.strip()
            seen = {}
            last_act = ""
            continue
        if x.startswith("\u25b3"):
            last_act = x
            continue
        if not x.strip() or x.startswith("【"):
            continue
        m = SPEAK_RE.match(x)
        if not m:
            continue
        if re.match(r"^人物\s*[：:]", x) or x in HEAD or APPENDIX_RE.match(x):
            continue
        if re.match(r"^\d+\s*[\.、]", x):
            continue
        char, inner = m.group(1), m.group(2)
        is_vo = bool(m.group(3)) or bool(inner and re.search(r"(?i)OS|VO|心声|画外音", inner))
        res["total"] += 1
        if not inner:
            res["missing"].append(x)
            continue
        res["marked"] += 1
        body = inner[1:-1]
        parts = [p.strip() for p in re.split(r"[，,、；;]", body) if p.strip()]
        cores = [_core_label(p) for p in parts]
        cores = [c for c in cores if c]

        has_carrier = any(any(w in p for w in VISIBLE_CARRIERS) for p in parts)
        if cores and all(c in ABSTRACT_ONLY for c in cores) and not has_carrier:
            res["abstract"].append(x)
        elif any(c in NEUTRAL_LABELS for c in cores):
            res["neutral"].append(x)

        hit = [w for w in BODY_MOTION_WORDS if w in body]
        if hit:
            (res["vo_action"] if is_vo else res["motion"]).append((x, hit))

        # 单段 ≤ max_chars；多段最多 3 段且总长 ≤ 2×max_chars
        if (len(parts) == 1 and len(body) > max_chars) \
                or len(parts) > 3 or len(body) > 2 * max_chars:
            res["long"].append((x, "%d字/%d段" % (len(body), len(parts))))

        key = (scene, char, "".join(cores))
        if seen.get(key):
            res["dup_scene"].append(x)
        else:
            seen[key] = 1

        joined = "".join(cores)
        if last_act and len(joined) >= 2 and any(
                joined[i:i + 2] in last_act for i in range(len(joined) - 1)):
            res["dup_adj"].append(x)

    if res["total"]:
        res["ratio"] = 100.0 * res["marked"] / res["total"]
        res["over_dense"] = (mode == "sparse" and res["total"] >= 15
                             and res["ratio"] > max_ratio)
    return res


def _is_yellow(c):
    return c is not None and "YELLOW" in str(c).upper()


def costume_highlight_check(path):
    """换装行必须黄色高亮；非换装行不得有黄色高亮。"""
    from docx import Document
    d = Document(path)
    extra, missing = [], []
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        rs = [r for r in p.runs if r.text.strip()]
        hl = bool(rs) and all(_is_yellow(r.font.highlight_color) for r in rs)
        is_costume = t.startswith("△") and "换装" in t
        if hl and not is_costume:
            extra.append(t)
        if is_costume and not hl:
            missing.append(t)
    return extra, missing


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



# ---------------- 剧名／简介过审红线 ----------------
PITCH_ORAL_CHARS = "啊呀吧呢哟哎哦嘿嘛啦喽"
PITCH_QUESTION_WORDS = ("难道", "怎能", "怎么", "为何", "为啥", "谁敢", "谁料", "谁知",
                        "岂不", "不是吗", "凭什么", "算什么")
PITCH_MEME = ("社死", "破防", "yyds", "绝绝子", "emo", "打工人", "摆烂", "躺平",
              "内卷", "割韭菜")
PITCH_TEMPLATES = [
    (r"被.{0,8}(出门|赶出|退婚|离婚|休了).{0,6}[，,].{0,12}(求我|后悔|悔青|跪|追回|复婚|回头|认错)",
     "「被X后＋求我／后悔」"),
    (r"(一年|两年|三年|五年|十年|九十九天|百天).{0,6}后.{0,12}(求我|后悔|悔青|跪|追回|复婚|回头)",
     "「时间跳跃＋求我／后悔」"),
    (r"(全家|所有人|全村|全公司|全家族).{0,4}(求我|跪|后悔|悔青)", "「全家求我／后悔」"),
    (r"(重生|穿越|归来|觉醒).{0,4}(后|之后)", "「重生／穿越＋后」"),
    (r"(离婚|退婚|悔婚|被赶|赶出|扫地出门).{0,6}(后|之后)", "「离婚／被赶＋后」"),
    (r"(嫁|娶)给.{0,10}(总裁|首富|帝王|大佬|皇帝|王爷)", "「嫁给总裁／首富」"),
    (r"(我成了|变成).{0,6}(女主人|女王|首富|大佬|太太|夫人)", "「我成了X夫人」"),
]
PITCH_HYPE = ("跪求", "跪着", "悔青", "哭晕", "震惊", "全网", "全民", "逆天", "天花板",
              "第一人", "无人能敌", "富可敌国", "亿万", "千亿", "万亿", "帝国", "大帝",
              "封神", "炸裂", "暴富", "狂赚", "血赚", "爽翻", "神级", "最强", "无敌",
              "绝了", "惊天", "吊打")
SYNOPSIS_RISK = [
    ("自杀／自残", ("自杀", "自残", "轻生", "跳楼", "割腕", "服毒", "上吊", "寻死",
                  "不想活", "一死了之")),
    ("复仇／以暴制暴", ("复仇", "报仇", "血债", "以牙还牙", "以暴制暴", "弄死", "杀了",
                      "打死", "下毒")),
    ("侮辱／脏话", ("贱人", "贱货", "婊", "畜生", "去死", "滚出", "废物", "赔钱货",
                  "扫把星", "野种", "杂种")),
    ("性别刻板／群体对立", ("女人就该", "男人都", "女人都是", "男人没一个", "不下蛋",
                          "乡下人", "城里人", "穷人", "富人", "底层", "上流社会",
                          "豪门", "寒门", "阶级", "贫富", "高攀", "攀附")),
    ("消极颓废", ("生不如死", "活不下去", "绝望", "认命", "这辈子完了", "破罐子破摔")),
    ("公序良俗／性暴力", ("侵犯", "强暴", "凌辱", "蹂躏", "玷污", "迷奸", "诱奸",
                        "包养", "小三", "出轨", "婚外情", "一夜情")),
    ("消费苦难", ("受尽屈辱", "惨遭", "卖惨", "苦难")),
]


def extract_synopsis(lines):
    """取「剧情简介」那一段；没有就返回空串。"""
    for i, x in enumerate(lines):
        s = x.strip()
        m = re.match(r"^剧情简介\s*[：:]\s*(.+)$", s)
        if m:
            return m.group(1).strip()
        if re.match(r"^剧情简介\s*[：:]?\s*$", s):
            buf = []
            for y in lines[i + 1:]:
                t = y.strip()
                if not t:
                    if buf:
                        break
                    continue
                if t in HEAD or re.match(r"^[一二三四五六七八九十0-9]+[、.．]", t) \
                        or BODY_HEAD_RE.match(t) or APPENDIX_RE.match(t):
                    break
                buf.append(t)
            return "".join(buf)
    return ""


def pitch_check(title, synopsis):
    """剧名／简介过审红线。返回 (剧名命中, 简介命中)，每条为 (类别, 命中词)。"""
    th = []
    if re.search(r"[？?]", title):
        th.append(("疑问／反问", "问号"))
    for w in PITCH_QUESTION_WORDS:
        if w in title:
            th.append(("疑问／反问", w))
    for ch in PITCH_ORAL_CHARS:
        if ch in title:
            th.append(("口头语／语气词", ch))
    for w in PITCH_MEME:
        if w in title:
            th.append(("网络梗", w))
    for pat, name in PITCH_TEMPLATES:
        m = re.search(pat, title)
        if m:
            th.append(("固化高频句式", "%s：%s" % (name, m.group(0))))
    for w in PITCH_HYPE:
        if w in title:
            th.append(("过度夸大", w))
    sh = []
    for cat, words in SYNOPSIS_RISK:
        for w in words:
            if w in synopsis:
                sh.append((cat, w))
    return th, sh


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
    ap.add_argument("--max-title-len", dest="max_title_len", type=int, default=20,
                    help="剧名长度上限（默认 20 个字符，后台提审硬限制）。书名号不计，标点计入。")
    ap.add_argument("--no-title-check", dest="no_title_check", action="store_true",
                    help="关闭「剧名长度」检查。")
    ap.add_argument("--no-pitch-check", dest="no_pitch_check", action="store_true",
                    help="关闭「剧名与简介过审红线」检查。")
    ap.add_argument("--no-costume-check", dest="no_costume_check", action="store_true",
                    help="关闭「衣物称谓一致性」检查（同一件衣服多种叫法不判罚）。")
    ap.add_argument("--emotion-mode", dest="emotion_mode", default="sparse",
                    choices=["sparse", "dense", "off"],
                    help="括号口径：sparse=稀疏标注（默认，留白合法）／dense=每条都要括号／off=关闭")
    ap.add_argument("--no-emotion-check", dest="emotion_mode", action="store_const",
                    const="off", help="（兼容保留）等同 --emotion-mode off")
    ap.add_argument("--bracket-max", dest="bracket_max", type=int, default=12,
                    help="括号内容长度上限（字，默认 12）")
    ap.add_argument("--max-bracket-ratio", dest="max_bracket_ratio", type=float, default=65.0,
                    help="稀疏模式下括号占比上限（%%，默认 65）；对白 ≥15 条才判。")
    ap.add_argument("--no-highlight-check", dest="no_highlight_check", action="store_true",
                    help="关闭「换装行必须黄色高亮」检查。")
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

    title_raw = next((x for x in lines if x.strip()), "")
    title_core = title_raw.strip().strip("《》").strip()
    title_len = len(title_core)
    title_bad = (not a.no_title_check) and title_len > a.max_title_len
    L += ["## 一之二、剧名长度（后台提审硬限制）", "",
          "- 剧名：`%s`" % title_core,
          "- 去掉书名号后 **%d** 个字符（**含标点**） / 上限 **%d** → %s"
          % (title_len, a.max_title_len,
             "**超出，必须改短**" if title_bad else ("本项已关闭" if a.no_title_check else "合格")),
          "- 计数口径：**书名号不计入，标点计入**（保守口径，按平台最严的算法）；空行与空格不计。", ""]

    synopsis = extract_synopsis(lines)
    pitch_title, pitch_syn = ([], []) if a.no_pitch_check else pitch_check(title_core, synopsis)
    pitch_bad = bool(pitch_title) or bool(pitch_syn)
    L += ["## 一之三、剧名与简介过审红线", "",
          "- 剧名：`%s`" % title_core,
          "- 简介：**%d** 字" % len(synopsis),
          "- 剧名命中 **%d** 处；简介命中 **%d** 处 → %s"
          % (len(pitch_title), len(pitch_syn),
             "本项已关闭" if a.no_pitch_check else ("**必须改**" if pitch_bad else "合格"))]
    if pitch_title:
        L.append("")
        L.append("**剧名命中**：")
        for cat, w in pitch_title:
            L.append("  - ［%s］`%s`" % (cat, w))
    if pitch_syn:
        L.append("")
        L.append("**简介命中**：")
        for cat, w in pitch_syn:
            L.append("  - ［%s］`%s`" % (cat, w))
    L += ["",
          "- 剧名口径：不夹口头语／语气词、不用反问疑问、不用固化高频句式、不用过度夸大词、不玩网络梗。",
          "- 简介口径：不写自杀自残、复仇与以暴制暴、侮辱脏话、性别刻板与群体对立、消极颓废、",
          "  公序良俗风险（性暴力／婚外情等）、消费苦难。剧情里可以有，宣发简介里不许写成卖点。", ""]

    body_start = next((i + 1 for i, x in enumerate(lines) if BODY_HEAD_RE.match(x.strip())), 0)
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

    # ---- 对白情绪（稀疏标注）与换装黄色高亮 ----
    emo = emotion_check(scan, a.emotion_mode, a.bracket_max, a.max_bracket_ratio)
    hl_extra, hl_missing = costume_highlight_check(a.docx)
    emo_hard = 0 if a.emotion_mode == "off" else (
        len(emo["abstract"]) + len(emo["motion"]) + len(emo["long"]) + len(emo["neutral"])
        + len(emo["vo_action"]) + len(emo["dup_scene"]) + len(emo["dup_adj"])
        + (1 if emo["over_dense"] else 0))
    emo_bad = emo_hard + (len(emo["missing"]) if a.emotion_mode == "dense" else 0)
    hl_bad = 0 if a.no_highlight_check else len(hl_extra) + len(hl_missing)
    L += ["## 五之四、对白情绪与换装高亮（必须合格）", ""]
    if a.emotion_mode == "off":
        L += ["- 已关闭「对白情绪」检查。"]
    else:
        L += ["- 口径：**%s**（%s）" % (
                  "稀疏标注" if a.emotion_mode == "sparse" else "逐条标注",
                  "只在有唯一解时标，留白合法" if a.emotion_mode == "sparse"
                  else "每条对白都要带括号"),
              "- 对白 **%d** 条，带括号 **%d** 条（%.0f%%）%s"
              % (emo["total"], emo["marked"], emo["ratio"],
                 "，**超过上限 %.0f%%，标注过密**" % a.max_bracket_ratio
                 if emo["over_dense"] else ""),
              "- 留白（无括号）：**%d** 条%s"
              % (len(emo["missing"]),
                 "（稀疏模式下合法）" if a.emotion_mode == "sparse" else "（**必须为 0**）"),
              "- 只写抽象情绪：**%d** 处（必须为 0）" % len(emo["abstract"]),
              "- 写了肢体调度（应移到 △）：**%d** 处（必须为 0）" % len(emo["motion"]),
              "- 中性词（神色如常／神情平静）：**%d** 处（必须为 0）" % len(emo["neutral"]),
              "- 括号超长：**%d** 处（必须为 0）" % len(emo["long"]),
              "- VO／OS 写了身体动作：**%d** 处（必须为 0）" % len(emo["vo_action"]),
              "- 同场同角色同标签重复：**%d** 处（必须为 0）" % len(emo["dup_scene"]),
              "- 与紧邻 △ 重复：**%d** 处（必须为 0）" % len(emo["dup_adj"]), ""]
        for tag, arr in (("抽象情绪", emo["abstract"]), ("中性词", emo["neutral"]),
                         ("同场重复", emo["dup_scene"]), ("与 △ 重复", emo["dup_adj"])):
            if arr:
                L += ["**%s（示例）**：" % tag] + ["  - `%s`" % x[:70] for x in arr[:6]] + [""]
        for tag, arr in (("肢体调度", emo["motion"]), ("超长括号", emo["long"]),
                         ("VO 带动作", emo["vo_action"])):
            if arr:
                L += ["**%s（示例）**：" % tag] + [
                    "  - `%s`（%s）" % (x[:60], "／".join(y) if isinstance(y, (list, tuple)) else y)
                    for x, y in arr[:6]] + [""]
    L += ["- 换装行未黄色高亮：**%d** 处（**必须为 0**）" % len(hl_missing),
          "- 非换装行被黄色高亮：**%d** 处（**必须为 0**）" % len(hl_extra), ""]
    if hl_bad:
        for tag, arr in (("换装行未高亮", hl_missing), ("非换装行被高亮", hl_extra)):
            if arr:
                L += ["**%s**：" % tag] + ["  - `%s`" % x[:70] for x in arr[:8]] + [""]

    # ---- 衣物称谓一致性（一套衣服一个名字）----
    cs = costume_check(scan)
    costume_bad = 0 if a.no_costume_check else (
        len(cs["dupes"]) + len(cs["conflicts"]) + len(cs["costume_line_bad"])
        + len(cs["intro_missing"]) + len(cs["dup_lines"]))
    L += ["## 五之三、衣物称谓一致性（一套衣服一个名字）", ""]
    if a.no_costume_check:
        L += ["- 已用 `--no-costume-check` 关闭本项检查。", ""]
    else:
        L += ["- 正文抽到的衣物称谓：**%d** 个，涉及 **%d** 个有造型的角色"
              % (cs["total"], cs["by_char"]),
              "- **同装异名（同一角色、同一类服饰、同一色系出现多种写法）：%d 组（必须为 0）**"
              % len(cs["dupes"]),
              "- **造型没写全**（首次出场／换装行缺下装或发型，导演没法直接排表）：%d 处（必须为 0）"
              % len(cs["intro_missing"]),
              "- **同场重复的换装行**：%d 处（必须为 0）" % len(cs["dup_lines"]), ""]
        if cs["dupes"]:
            L += ["**同装异名明细（同一件衣服，全稿只准保留一个叫法）**：", ""]
            for char, noun, fam, ps in cs["dupes"]:
                L.append("  - **%s** · `%s` ／ %s 色系：%s"
                         % (char, noun, fam, "／".join("`%s`" % x for x in ps)))
            L.append("")
        if cs["intro_missing"]:
            L += ["**造型没写全（补上缺的那几样，别让导演猜）**："] + [
                ("  - %s · %s · `%s` — 缺：%s" % (c, sc, ph, miss) if sc
                 else "  - %s · `%s` — 缺：%s" % (c, ph, miss))
                for c, sc, ph, miss in cs["intro_missing"][:10]] + [""]
        if cs["dup_lines"]:
            L += ["**同场重复换装行**："] + [
                "  - %s · `%s`" % (sc, t) for sc, t in cs["dup_lines"][:6]] + [""]
        L += ["- **换装行只写服装＋发型＋随身道具**：写了表情／手势的行 **%d** 处（必须为 0）"
              % len(cs["costume_line_bad"]),
              "- **同场多套造型冲突**（换装后还用旧造型描述同一角色）：**%d** 处（必须为 0）"
              % len(cs["conflicts"]), ""]
        if cs["costume_line_bad"]:
            L += ["**换装行写了表情／手势**："] + [
                "  - `%s`（%s）" % (t, "／".join(w)) for t, w in cs["costume_line_bad"][:6]] + [""]
        if cs["conflicts"]:
            L += ["**同场造型冲突**："] + [
                "  - %s · %s 换装后仍出现 `%s` ← `%s`" % (sc, nm, ph, ctx)
                for sc, nm, ph, ctx in cs["conflicts"][:8]] + [""]
        L += ["- 口径：**同一套衣服全稿只有一个叫法**——`白色旗袍` 不许再写成"
              "「浅白色旗袍／米白色旗袍／白色改良旗袍／素白旗袍」。",
              "  颜色明显不同（`白色旗袍` vs `墨绿旗袍`）视为两套衣服，不判。",
              "  花色／材质也参与判定：`红格子衬衫` 与 `红黑格子衬衫` 视为同一件；"
              "`白真丝旗袍` 与 `白雪纺旗袍` 视为两件。", ""]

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
    print("pitch: title hits %d ; synopsis hits %d%s"
          % (len(pitch_title), len(pitch_syn), " [check off]" if a.no_pitch_check else ""))
    print("title %d chars (limit %d): %s%s"
          % (title_len, a.max_title_len, "OVER" if title_bad else "ok",
             " [check off]" if a.no_title_check else ""))
    print("emotion[%s]: dialogue %d ; marked %d (%.0f%%) ; missing %d ; abstract %d ; motion %d ; "
          "neutral %d ; long %d ; vo-action %d ; dup-scene %d ; dup-adj %d ; over-dense %s"
          % (a.emotion_mode, emo["total"], emo["marked"], emo["ratio"],
             len(emo["missing"]), len(emo["abstract"]), len(emo["motion"]),
             len(emo["neutral"]), len(emo["long"]), len(emo["vo_action"]),
             len(emo["dup_scene"]), len(emo["dup_adj"]),
             "YES" if emo["over_dense"] else "no"))
    print("costume highlight: unhighlighted %d ; extra-highlighted %d%s"
          % (len(hl_missing), len(hl_extra), " [check off]" if a.no_highlight_check else ""))
    print("costume: outfits %d ; chars %d ; same-item %d ; intro-missing %d ; dup-lines %d ; "
          "scene-conflict %d ; costume-line-bad %d%s"
          % (cs["total"], cs["by_char"], len(cs["dupes"]), len(cs["intro_missing"]),
             len(cs["dup_lines"]), len(cs["conflicts"]), len(cs["costume_line_bad"]),
             " [check off]" if a.no_costume_check else ""))
    fail = bool(gaps) or len(set(eps)) != len(eps) or bool(scene_bad) or any(hits.values()) or bool(leftover) \
        or (a.expect_episodes is not None and a.expect_episodes != len(eps)) \
        or bool(total_marker) or bool(red_paras) or bool(bad_marker_lines) \
        or bool(blank_gap) or bool(wrong_order) or bool(no_person) or bool(bold_missing) \
        or bool(reg_intro) or bool(fname_bad) or bool(costume_bad) or bool(title_bad) \
        or bool(emo_bad) or bool(hl_bad) or bool(pitch_bad) \
        or (a.require_markers and bool(ep_missing)) \
        or (lc is not None and (bool(lc["miss_sc"]) or bool(lc["extra_sc"]))) \
        or (lc is not None and lc["rev_ok"] and len(lc["a_lost"]) > a.max_action_loss) \
        or (lc is not None and lc["rev_ok"] and bool(lc["miss_person"])) \
        or (lc is not None and a.min_change is not None and lc["d_rate"] < a.min_change)
    print("RESULT:", "FAIL" if fail else "PASS")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
