#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""scan_costume.py -- 造型资产与换装高亮体检器（v1.0 · CH93 · 档②③④共用）

定位：只读检查，不改剧本。对应口径「同装异名 = 0 / 造型没写全 = 0」。
      不建服装造型表；资产信息只写在正文里，方便导演出资产表。

用法：
  python -P -B tools/scan_costume.py <剧本.md|.txt|.docx> [--json] [--strict]
  python -P -B tools/scan_costume.py <剧本.docx> --docx <同稿.docx> [--apply-docx <输出.docx>]
  python -P -B tools/scan_costume.py --selftest

检查：
  S1 换装行必须是 △ 开头、行内出现「换装」；不得出现【换装】标记。
  S2 换装行 / 主要人物首现：上装（颜色+款式或材质/新旧）+下装（颜色）+发型；
     鞋与随身道具「有则写」，不强制。
  S3 换装行只写服装+发型+随身道具，不写神情/手势。
  S4 同一角色同一件衣服不得多个叫法（FAIL）；帽子/包/西装三组叫法不统一只报 WARN，人工确认是否同一件。
  S5 同场换装后不得再写旧造型。
  S6 主要角色全剧套数 >20 = 红；<2 = 黄（可能只是单卡段，终稿复核）。
  S7 卷首必须写季节与时间跨度。
  S8 给了 --docx 时：换装段落必须黄色底纹，非换装段落不得有黄色；全稿不得出现其他高亮颜色。

退出码：0 = 无 FAIL；1 = 有 FAIL（--strict 时 WARN 也返 1）；2 = 参数/读文件错误。
本文件不依赖第三方库；只有 --docx / --apply-docx 才需要 python-docx。
"""
import argparse
import io
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

EP_RE = re.compile(r"^[\s#>*`\-]*第\s*([0-9０-９一二三四五六七八九十百零两]{1,8})\s*集")
SCENE_RE = re.compile(r"^\s*([0-9]{1,4})\s*[-\u2013\u2014]\s*([0-9]{1,3})\s*(?:[：:]\s*)?(.*)$")
PERSON_RE = re.compile(r"^\s*人物\s*[：:]")
PREFIX_RE = re.compile(r"^[\s>#*\-•·]+")
CHANGE_RE = re.compile(r"^[\s>#*\-•·]*△\s*([^\s：:，,。；;]{2,8})\s*换装\s*[：:]")

TOP_NOUNS = [
    "羽绒服", "冲锋衣", "西装外套", "工装外套", "长风衣", "短风衣", "针织开衫",
    "风衣", "大衣", "外套", "夹克", "衬衫", "衬衣", "T恤", "短袖", "长袖",
    "毛衣", "卫衣", "针织衫", "棉袄", "棉服", "马甲", "背心", "连衣裙",
    "旗袍", "上衣", "西装", "西服", "工装", "制服", "开衫", "披肩", "斗篷",
    "长衫", "大褂", "褂子", "罩衫", "围裙", "校服", "护士服", "白大褂",
    "厨师服", "polo衫", "POLO衫", "袄",
]
BOTTOM_NOUNS = [
    "牛仔裤", "休闲裤", "西装裤", "直筒裤", "阔腿裤", "运动裤", "工装裤",
    "长裤", "短裤", "裤子", "半身裙", "连衣裙", "长裙", "短裙", "裙子",
    "西裤", "铅笔裤", "喇叭裤", "百褶裙", "A字裙", "包臀裙", "背带裤",
]
HAIR_WORDS = [
    "头发", "发型", "短发", "长发", "马尾", "低马尾", "高马尾", "辫子",
    "麻花辫", "刘海", "寸头", "盘发", "披肩发", "及肩", "齐肩", "剪短",
    "扎起", "挽起", "束起", "染成", "烫成", "低髻", "高髻", "发髻", "髻",
    "丸子头", "齐耳", "披散", "束发", "编发", "盘起", "扎成", "挽成", "剪到",
]
SHOE_WORDS = ["运动鞋", "皮鞋", "布鞋", "短靴", "长靴", "靴子", "高跟鞋", "平底鞋", "鞋"]
PROP_WORDS = [
    "旧皮箱", "皮箱", "邮包", "帆布包", "斜挎包", "手提包", "背包", "书包",
    "银锁", "玉佩", "鉴定报告", "报告", "账本", "存折", "钥匙", "雨伞",
    "手机", "文件袋", "行李箱", "木盒", "铁盒",
]
COLORS = [
    "米白", "米色", "象牙白", "香槟金", "藏青", "藏蓝", "大红", "酒红", "枣红",
    "浅灰", "深灰", "银灰", "炭灰", "灰", "黑", "白", "红", "橙", "黄", "绿",
    "青", "蓝", "紫", "粉", "棕", "褐", "咖", "驼", "金", "银", "裸", "杏",
    "墨绿", "天蓝", "宝蓝", "湖蓝", "豆沙", "藕粉", "玫红", "土黄", "卡其",
    "军绿", "奶白", "月白",
]
STYLE_WORDS = [
    "长", "短", "厚", "薄", "单", "夹", "直筒", "修身", "宽松", "高腰",
    "低腰", "工装", "西装", "针织", "棉", "麻", "丝", "毛", "牛仔", "皮革",
    "呢", "绒", "羽绒", "雪纺", "格子", "条纹", "碎花", "纯色", "旧", "新",
    "洗白", "磨破", "起球", "剪裁", "收腰", "oversize", "洗得发白", "发白",
    "褪色", "做旧", "磨白", "挺括", "垂坠", "棉布", "帆布", "灯芯绒",
    "涤纶", "真丝", "羊毛", "羊绒", "皮质", "牛仔布",
]
GESTURE_WORDS = [
    "神情", "微笑", "点头", "抓住", "皱眉", "咬牙", "冷笑", "哭", "笑",
    "盯", "看", "转身", "走", "站", "坐", "抬手", "低头", "抬眼",
    "叹气", "沉默", "愣", "怔", "颤抖", "发抖", "推", "拉",
]
ACCESSORY_GROUPS = [
    ["便帽", "鸭舌帽", "软帽", "帽子"],
    ["邮包", "帆布包", "斜挎包", "手提包", "背包", "包"],
    ["西装", "西服", "西装外套"],
]
NOUN_CANON = {
    "衬衣": "衬衫",
    "衬衫": "衬衫",
    "西服": "西装",
    "西装外套": "西装",
    "西装": "西装",
    "裤子": "裤装",
    "长裤": "长裤",
    "短裤": "短裤",
    "牛仔裤": "牛仔裤",
    "半身裙": "半身裙",
    "长裙": "长裙",
    "短裙": "短裙",
    "裙子": "裙装",
    "便帽": "帽子",
    "鸭舌帽": "帽子",
    "软帽": "帽子",
    "帽子": "帽子",
    "邮包": "包",
    "帆布包": "包",
    "斜挎包": "包",
    "手提包": "包",
    "背包": "包",
    "包": "包",
}
ALL_OUTFIT_NOUNS = sorted(set(TOP_NOUNS + BOTTOM_NOUNS + [x for g in ACCESSORY_GROUPS for x in g]), key=len, reverse=True)
NAME_BLACKLIST = {
    "剧本信息", "故事大纲", "人物设定", "人物小传", "题材类型", "剧集篇幅",
    "总集数", "免费集数", "每集预估时长", "剧情简介", "季节", "时间跨度",
    "正文", "片名", "剧名", "主要人物", "人物表", "角色表", "说明",
    "身份", "年龄", "身高", "外表", "性格", "人物经历", "关系", "职业",
    "背景", "目标", "弱点", "变化", "备注", "口头禅", "语感", "结局",
}


def read_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        try:
            import docx
        except Exception as e:
            raise RuntimeError("读 .docx 需要 python-docx：%s" % e)
        return "\n".join(p.text for p in docx.Document(path).paragraphs).replace("\r\n", "\n").replace("\r", "\n")
    with io.open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def split_front_body(text):
    lines = text.split("\n")
    for i, raw in enumerate(lines):
        s = raw.strip()
        if s == "正文" or EP_RE.match(s):
            return lines[:i], lines[i + 1:] if s == "正文" else lines[i:]
    return [], lines


def clean_name(s):
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"(若干|等|们)$", "", s.strip())
    s = s.strip(" \t：:、，,。")
    return s


def split_names(line):
    s = PERSON_RE.sub("", line, count=1)
    out = []
    for part in re.split(r"[、，,/]", s):
        n = clean_name(part)
        if 1 <= len(n) <= 8 and n not in ("众人", "路人", "群演", "群众", "看客"):
            out.append(n)
    return out


def names_from_front(front):
    out = []
    inside = False
    for raw in front:
        s = raw.strip()
        if "人物设定" in s:
            inside = True
            continue
        if not inside:
            continue
        if not s:
            continue
        # 人物设定里的二级字段（身份 / 年龄 / 经历…）前面通常有缩进，不算人物名
        if raw[:1] in (" ", "\t") and s.split("：")[0].split(":")[0] in NAME_BLACKLIST:
            continue
        m = re.match(r"^([\u4e00-\u9fa5·]{2,8})\s*[：:]", s)
        if not m:
            continue
        n = m.group(1)
        if n in NAME_BLACKLIST:
            continue
        if n not in out:
            out.append(n)
    return out


def parse_scenes(body):
    scenes = []
    cur = None
    for raw in body:
        s = raw.strip()
        if not s or EP_RE.match(s):
            continue
        m = SCENE_RE.match(s)
        if m:
            cur = {"key": (int(m.group(1)), int(m.group(2))), "header": s, "lines": [], "persons": []}
            scenes.append(cur)
            continue
        if cur is None:
            cur = {"key": None, "header": "", "lines": [], "persons": []}
            scenes.append(cur)
        if PERSON_RE.match(s):
            cur["persons"] = split_names(s)
        cur["lines"].append(s)
    return scenes


def any_word(text, words):
    return any(w and w in text for w in words)


def has_color(text):
    return any_word(text, COLORS)


def has_top(text):
    return any_word(text, TOP_NOUNS)


def has_bottom(text):
    return any_word(text, BOTTOM_NOUNS)


def has_hair(text):
    return any_word(text, HAIR_WORDS)


def has_style(text):
    return any_word(text, STYLE_WORDS)


def change_character(line):
    m = CHANGE_RE.match(line)
    return m.group(1) if m else ""


def costume_missing(line, change=False):
    s = line
    if change:
        m = CHANGE_RE.match(line)
        if m:
            s = line[m.end():]
    top = has_top(s)
    bottom = has_bottom(s)
    hair = has_hair(s)
    top_color = has_color(s)
    bottom_color = has_color(s)
    top_style = has_style(s)
    one_piece = any(w in s for w in ("连衣裙", "旗袍", "长裙", "半身裙", "短裙"))
    if one_piece:
        top = True
        bottom = True
    miss = []
    if not top:
        miss.append("上装")
    elif not top_color:
        miss.append("上装颜色")
    elif not top_style:
        miss.append("上装款式/材质/新旧")
    if not bottom:
        miss.append("下装")
    elif not bottom_color:
        miss.append("下装颜色")
    if not hair:
        miss.append("发型")
    return miss


def strip_prefix(s):
    return PREFIX_RE.sub("", s)


def is_change_text(s):
    t = strip_prefix(s)
    return t.startswith("△") and "换装" in t


def is_change_candidate(s):
    t = strip_prefix(s)
    if "换装" not in t:
        return False
    if t.startswith("△"):
        return True
    # 非 △ 却写成「某某换装：…」的，按违规换装行处理
    return bool(re.match(r"^[^\s：:]{2,8}\s*换装\s*[：:]", t))


def is_costume_line(s):
    return strip_prefix(s).startswith("△") and any_word(s, ALL_OUTFIT_NOUNS)


def extract_phrases(text):
    out = []
    for m in re.finditer("|".join(re.escape(x) for x in ALL_OUTFIT_NOUNS), text):
        noun = m.group(0)
        pre = text[max(0, m.start() - 14):m.start()]
        pre = re.split(r"[，,。；;：:\s、]|穿着|身穿|换装|换了|换穿|套着|披着|裹着|手里|身上", pre)[-1]
        pre = re.sub(r"^(她|他|它|我|你|身上|一条|一件|一双|一顶|一只|一个|那只|这件|那条|旧|新)", "", pre.strip())
        pre = pre.strip("的了着")
        if pre:
            out.append((pre + noun, noun))
    return out


def canon_noun(noun):
    return NOUN_CANON.get(noun, noun)


def phrase_core(phrase, noun):
    core = phrase[:-len(noun)] if phrase.endswith(noun) else phrase
    for c in sorted(COLORS, key=len, reverse=True):
        core = core.replace(c, "")
    core = core.replace("色", "").replace("的", "").strip()
    return core


def char_for_line(line, names, fallback="__GLOBAL__"):
    ch = change_character(line)
    if ch:
        return ch
    hits = [n for n in names if n and n in line]
    if hits:
        return sorted(hits, key=len, reverse=True)[0]
    return fallback


def scan_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    front, body = split_front_body(text)
    scenes = parse_scenes(body)
    main_names = names_from_front(front)
    if not main_names:
        freq = {}
        for sc in scenes:
            for n in sc["persons"]:
                freq[n] = freq.get(n, 0) + 1
        main_names = [n for n, c in sorted(freq.items(), key=lambda x: (-x[1], x[0])) if c >= 3][:12]
    all_names = []
    for sc in scenes:
        for n in sc["persons"]:
            if n not in all_names:
                all_names.append(n)
    for n in main_names:
        if n not in all_names:
            all_names.append(n)

    fail, warn, info = [], [], []
    change_lines = []
    forbidden = {}
    for sc in scenes:
        for line in sc["lines"]:
            for mark in ("【换装】", "【高光】", "【钩子】", "【卡点】"):
                if mark in line:
                    forbidden[mark] = forbidden.get(mark, 0) + 1
    if forbidden:
        fail.append("正文出现禁止标记：%s（共 %d 处）" % (
            " / ".join("%s×%d" % (k, v) for k, v in sorted(forbidden.items())),
            sum(forbidden.values())))
    for sc in scenes:
        for line in sc["lines"]:
            if is_change_candidate(line):
                change_lines.append((sc, line))
                if not is_change_text(line):
                    fail.append("换装行不是 △ 开头：%s" % line[:60])
                if "【换装】" in line or "【高光】" in line or "【钩子】" in line or "【卡点】" in line:
                    fail.append("换装行出现标记：%s" % line[:60])
                if is_change_text(line):
                    if not CHANGE_RE.match(line):
                        fail.append("换装行写法不规范（应为「△角色名换装：…」）：%s" % line[:60])
                    miss = costume_missing(line, change=True)
                    if miss:
                        fail.append("换装行造型没写全（缺 %s）：%s" % ("/".join(miss), line[:60]))
                    bad = [w for w in GESTURE_WORDS if w in line]
                    if bad:
                        fail.append("换装行写了表情/手势（%s）：%s" % ("/".join(bad[:4]), line[:60]))
            elif strip_prefix(line).startswith("△") and is_costume_line(line):
                miss = costume_missing(line, change=False)
                if miss:
                    warn.append("造型描述可能没写全（缺 %s）：%s" % ("/".join(miss), line[:60]))

    # S2 主要人物首现：首个出现该角色的场景里，必须有一条 △ 造型行
    first_scene = {}
    for nm in main_names:
        for sc in scenes:
            if nm in sc["persons"] or any(nm in x for x in sc["lines"]):
                first_scene[nm] = sc
                break
        sc = first_scene.get(nm)
        if not sc:
            warn.append("主要人物未在正文出现：%s" % nm)
            continue
        hits = [x for x in sc["lines"] if strip_prefix(x).startswith("△") and nm in x and is_costume_line(x)]
        if not hits:
            # 首现场景可能用「她穿着…」而不重复姓名：同场主要人物 ≤1 时按该角色认
            scene_mains = [x for x in sc["persons"] if x in main_names]
            anonymous = [x for x in sc["lines"] if strip_prefix(x).startswith("△") and is_costume_line(x)]
            if len(scene_mains) <= 1 and len(anonymous) == 1:
                hits = anonymous
                warn.append("主要人物首现造型行未带角色名（建议补姓名）：%s（%s）" % (nm, sc["header"] or "首场"))
            else:
                fail.append("主要人物首现未写造型：%s（%s）" % (nm, sc["header"] or "首场"))
        if hits:
            miss = costume_missing(hits[0], change=("换装" in hits[0]))
            if miss:
                fail.append("主要人物首现造型没写全（%s，缺 %s）：%s" % (nm, "/".join(miss), hits[0][:60]))

    # S4 同装异名 / 配件归并
    by_key = {}
    group_hits = {}
    for sc in scenes:
        for line in sc["lines"]:
            if not line.startswith("△"):
                continue
            if not (is_costume_line(line) or "换装" in line):
                continue
            ch = char_for_line(line, all_names)
            if ch == "__GLOBAL__":
                continue
            for phrase, noun in extract_phrases(line):
                cn = canon_noun(noun)
                core = phrase_core(phrase, noun)
                key = (ch, cn, core)
                by_key.setdefault(key, []).append((phrase, line[:60]))
                for gi, group in enumerate(ACCESSORY_GROUPS):
                    if noun in group:
                        group_hits.setdefault((ch, gi), set()).add(noun)
    for (ch, cn, core), items in by_key.items():
        phrases = [x[0] for x in items]
        uniq = sorted(set(phrases))
        if len(uniq) < 2:
            continue
        # 同一角色、同一核心描述、共享至少一个颜色词 → 判同装异名
        shared_color = False
        for a in uniq:
            for b in uniq:
                if a >= b:
                    continue
                if any(c in a and c in b for c in COLORS):
                    shared_color = True
        if shared_color or any(len(core) == 0 and p for p in uniq):
            fail.append("同装异名（%s / %s）：%s" % (ch, cn, " / ".join(uniq[:5])))
    for (ch, gi), nouns in group_hits.items():
        if len(nouns) >= 2:
            warn.append("配件叫法不统一（%s）：%s —— 请确认是否同一件；同一件只留一个规范名" % (ch, " / ".join(sorted(nouns))))

    # S5 同场换装后仍写旧造型
    for sc in scenes:
        lines = sc["lines"]
        for i, line in enumerate(lines):
            if not is_change_text(line):
                continue
            ch = change_character(line) or char_for_line(line, all_names)
            if ch == "__GLOBAL__":
                continue
            pre = []
            pre_nouns = set()
            for prev in lines[:i]:
                if ch not in prev:
                    continue
                for phrase, noun in extract_phrases(prev):
                    pre.append(phrase)
                    pre_nouns.add(canon_noun(noun))
            after = lines[i + 1:]
            for nxt in after:
                if ch not in nxt:
                    continue
                if any(p and p in nxt for p in pre):
                    fail.append("同场换装后仍写旧造型：%s" % nxt[:60])
                if "旧" in nxt and any(n in nxt for n in pre_nouns if n):
                    fail.append("同场换装后仍写旧造型：%s" % nxt[:60])

    # S6 套数
    per_char = {}
    for sc in scenes:
        for line in sc["lines"]:
            if line.startswith("△") and ("换装" in line or is_costume_line(line)):
                ch = change_character(line) or char_for_line(line, all_names)
                miss = costume_missing(line, change=("换装" in line))
                if not miss:
                    per_char.setdefault(ch, set()).add(line[:80])
    for ch, outfits in per_char.items():
        if ch == "__GLOBAL__":
            continue
        if len(outfits) > 20:
            fail.append("角色套数 >20（%s）：%d 套" % (ch, len(outfits)))
        elif ch in main_names and len(outfits) < 2:
            warn.append("主要角色当前仅 %d 套（终稿复核是否达 2 套）：%s" % (len(outfits), ch))
        elif ch not in main_names and len(outfits) > 3:
            warn.append("配角套数 >3（%s）：%d 套 —— 确认是否应升为主要角色" % (ch, len(outfits)))

    # S7 卷首季节 / 时间跨度
    front_text = "\n".join(front)
    season = bool(re.search(r"(季节|时令)[^\n：:]{0,12}[：:][^\n]{0,40}(春|夏|秋|冬|雨季|雪|寒|暑)", front_text))
    span = bool(re.search(r"(时间跨度|全剧跨度|跨度|全剧时间)[^\n：:]{0,8}[：:][^\n]{1,30}", front_text))
    if not front_text.strip():
        fail.append("找不到卷首（剧本信息 / 故事大纲 / 人物设定）")
    else:
        if not season:
            fail.append("卷首未写季节（春/夏/秋/冬）")
        if not span:
            fail.append("卷首未写时间跨度")

    return {
        "change_lines": len(change_lines),
        "main_names": main_names,
        "outfit_counts": {k: len(v) for k, v in per_char.items()},
        "FAIL": fail,
        "WARN": warn,
        "INFO": info,
    }


def check_docx(docx_path):
    try:
        import docx
        from docx.enum.text import WD_COLOR_INDEX
    except Exception as e:
        return {"status": "SKIP", "note": "python-docx 不可用：%s" % e, "unhighlighted": 0, "mis_highlighted": 0}
    doc = docx.Document(docx_path)
    un = []
    mis = []
    other = []
    for i, p in enumerate(doc.paragraphs, 1):
        s = p.text.strip()
        is_change = is_change_text(s)
        colors = set(r.font.highlight_color for r in p.runs if r.font.highlight_color is not None)
        yellow = WD_COLOR_INDEX.YELLOW in colors
        extra = colors - {WD_COLOR_INDEX.YELLOW}
        if is_change and not yellow:
            un.append((i, s[:60]))
        if yellow and not is_change:
            mis.append((i, s[:60]))
        if extra:
            other.append((i, s[:60], " / ".join(sorted(str(x) for x in extra))))
    return {"status": "OK", "note": "", "unhighlighted": len(un), "mis_highlighted": len(mis),
            "other_highlighted": len(other),
            "unhighlighted_items": un[:20], "mis_highlighted_items": mis[:20],
            "other_highlighted_items": other[:20]}


def apply_docx(src, out):
    try:
        import docx
        from docx.enum.text import WD_COLOR_INDEX
    except Exception as e:
        raise RuntimeError("写 .docx 需要 python-docx：%s" % e)
    doc = docx.Document(src)
    for p in doc.paragraphs:
        s = p.text.strip()
        target = is_change_text(s)
        for r in p.runs:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW if target else None
    doc.save(out)
    return out


def selftest():
    good = """《测试剧》
剧本信息
  季节 / 时间跨度：深秋，三个月
故事大纲
  测试
人物设定
  苏锦宁：
    身份：设计师，年龄：30，身高：165，外表：清瘦，性格：克制
    人物经历：测试
正文
第1集
1-1：日 内 客厅
人物：苏锦宁
△苏锦宁【字幕：设计师：苏锦宁】把钥匙放在桌上，穿米白色长风衣，浅灰针织衫，深灰直筒长裤，头发剪短至及肩，手里拎着旧皮箱。
△苏锦宁换装：藏青色短夹克，白色棉质衬衫，黑色直筒长裤，头发扎成低马尾，脚穿棕色短靴。
"""
    bad = good.replace("△苏锦宁换装：藏青色短夹克，白色棉质衬衫，黑色直筒长裤，头发扎成低马尾，脚穿棕色短靴。",
                       "△苏锦宁换装：红格子衬衫，头发扎马尾，微笑着点头。")
    r1 = scan_text(good)
    r2 = scan_text(bad)
    checks = [
        ("好稿无 FAIL", not r1["FAIL"]),
        ("坏稿抓到换装行", any("换装行造型没写全" in x for x in r2["FAIL"])),
        ("坏稿抓到表情手势", any("表情/手势" in x for x in r2["FAIL"])),
        ("换装行计数", r1["change_lines"] == 1),
        ("主要人物识别", "苏锦宁" in r1["main_names"]),
    ]
    for name, ok in checks:
        print(("[OK] " if ok else "[FAIL] ") + name)
    return 0 if all(x[1] for x in checks) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="scan_costume.py -- 造型资产与换装高亮体检器（CH93）")
    ap.add_argument("script", nargs="?")
    ap.add_argument("--docx", help="同稿 docx，用于检查黄色底纹")
    ap.add_argument("--apply-docx", help="把换装行写成黄色底纹，输出到指定 docx")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.script:
        sys.stderr.write("need script\n")
        return 2
    if not os.path.exists(a.script):
        sys.stderr.write("not found: %s\n" % a.script)
        return 2
    try:
        text = read_text(a.docx or a.script)
        r = scan_text(text)
        if a.apply_docx:
            if not a.docx:
                sys.stderr.write("--apply-docx 需要同时给 --docx\n")
                return 2
            apply_docx(a.docx, a.apply_docx)
            r["applied"] = a.apply_docx
        hr_src = a.apply_docx or a.docx
        if hr_src:
            hr = check_docx(hr_src)
            r["docx"] = hr
            r["docx_checked"] = hr_src
            if hr.get("unhighlighted"):
                r["FAIL"].append("未高亮 %d 处（换装行没有黄色底纹）" % hr["unhighlighted"])
            if hr.get("mis_highlighted"):
                r["FAIL"].append("误高亮 %d 处（非换装行有黄色底纹）" % hr["mis_highlighted"])
            if hr.get("other_highlighted"):
                r["FAIL"].append("非黄色高亮 %d 处（全稿只允许换装行黄色底纹）" % hr["other_highlighted"])
    except Exception as e:
        sys.stderr.write("ERROR: %s\n" % e)
        return 2
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("== scan_costume == 造型资产与换装高亮（CH93）")
        print("换装行 %d ｜ 主要人物 %s" % (r["change_lines"], "、".join(r["main_names"]) or "—"))
        if r.get("applied"):
            print("已导出：%s（只动黄色底纹，不改正文）" % r["applied"])
        if r.get("docx"):
            print("docx 高亮：未高亮 %d ｜ 误高亮 %d ｜ 非黄色 %d" % (
                r["docx"].get("unhighlighted", 0), r["docx"].get("mis_highlighted", 0),
                r["docx"].get("other_highlighted", 0)))
        for x in r["FAIL"]:
            print("FAIL  " + x)
        for x in r["WARN"]:
            print("WARN  " + x)
        print("结论：FAIL %d ｜ WARN %d" % (len(r["FAIL"]), len(r["WARN"])))
    if a.strict and r["WARN"]:
        return 1
    return 1 if r["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())