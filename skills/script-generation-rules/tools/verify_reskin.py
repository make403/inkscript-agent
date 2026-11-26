#!/usr/bin/env python
# -*- coding: utf-8 -*-
r"""verify_reskin.py -- 换皮一致性体检器（v1.0 新增 · 档② 复刻换皮）

用途：给「原稿 <-> 换皮稿」出一张体检报告。只报不改任何文件。

用法：
  python -P -B tools/verify_reskin.py --base 原稿.md --reskin 换皮稿.md \
      [--rules reskin-rules.json] [--title 新剧名] [--max-title-len 20] \
      [--min-change 30] [--max-change 70] [--report 换皮体检.md] [--json] [--quiet]
  python -P -B tools/verify_reskin.py --selftest

检查项（红项 = 不合格）：
  1. 剧名长度：去书名号后 <= --max-title-len（默认 20，标点计入）
  2. 集数：与原稿一致、编号连续
  3. 场次：1:1（无增、无减、无挪、顺序一致）
  4. 人物行：每场「人物：」行还原后与原稿一致
  5. △ 动作行：还原专名后逐行一致（异常 0 处；需 --rules）
  6. 旧名残留：forbid_after 命中 0（未给则自动取规则旧键）
  7. 对白改动率：报数；默认 30%–70% 为提示区间
  8. 语域越档：原稿没有、本稿新冒出来的越档词 = 0
  9. 同装异名：同一色系同一服饰多种叫法 = 0
 10. 文件名集数：文件名写「N集」，正文必须真是 N 集

退出码：0 = 通过（可含提示）；1 = 有红项；2 = 参数 / 读文件错误。
"""
import argparse
import collections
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

EP_RE = re.compile(r"^[\s#>*\-]*第\s*([0-9０-９一二三四五六七八九十百零两]{1,8})\s*集")
SCENE_RE = re.compile(r"^\s*([0-9]{1,4})\s*[-\u2013\u2014]\s*([0-9]{1,3})\s*[：:]\s*(.*)$")
PERSON_RE = re.compile(r"^\s*人物\s*[：:]")
OS_RE = re.compile(r"^\s*([^：:]{1,20}?)\s*(?:OS|os|Os)\s*[：:]\s*(.*)$")
VO_RE = re.compile(r"^\s*([^：:]{1,20}?)\s*(?:（画外音）|\(画外音\)|vo|VO|Vo)\s*[：:]\s*(.*)$")
DLG_RE = re.compile(r"^\s*([^：:【】]{1,20}?)\s*(?:（[^）]*）|\([^)]*\))?\s*[：:]\s*(.+)$")

ZH = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
      "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def zh2int(t):
    t = (t or "").strip()
    if not t:
        return None
    for a, b in (("０", "0"), ("１", "1"), ("２", "2"), ("３", "3"), ("４", "4"),
                 ("５", "5"), ("６", "6"), ("７", "7"), ("８", "8"), ("９", "9")):
        t = t.replace(a, b)
    if t.isdigit():
        return int(t)
    if t == "十":
        return 10
    if t.startswith("十"):
        return 10 + ZH.get(t[1], 0)
    if "十" in t:
        a, _, b = t.partition("十")
        return ZH.get(a, 0) * 10 + (ZH.get(b, 0) if b else 0)
    n = 0
    for ch in t:
        if ch not in ZH:
            return None
        n = n * 10 + ZH[ch]
    return n


def read_text(path):
    with io.open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def parse_script(text):
    scenes = []
    cur = None
    for raw in text.split("\n"):
        s = raw.strip()
        if not s:
            continue
        if EP_RE.match(s):
            continue
        m = SCENE_RE.match(s)
        if m:
            key = (int(m.group(1)), int(m.group(2)))
            cur = {"key": key, "header": s, "persons": [], "actions": [],
                   "dialogues": [], "os": [], "other": []}
            scenes.append(cur)
            continue
        if cur is None:
            continue
        if PERSON_RE.match(s):
            cur["persons"].append(re.sub(r"\s+", "", s))
        elif s.startswith("△"):
            cur["actions"].append(s)
        elif s.startswith("【"):
            cur["other"].append(s)
        elif OS_RE.match(s):
            cur["os"].append(s)
        elif DLG_RE.match(s):
            cur["dialogues"].append(s)
        else:
            cur["other"].append(s)
    return scenes


def scene_map(scenes):
    d = collections.OrderedDict()
    for sc in scenes:
        d[sc["key"]] = sc
    return d


def extract_title(text, override=None):
    if override:
        return override.strip().strip("《》").strip()
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    for x in lines[:12]:
        if x.startswith("剧本信息"):
            break
        if x.startswith("《"):
            return x.strip().strip("《》").strip()
        if re.match(r"^[\u4e00-\u9fa5A-Za-z0-9]", x) and len(x) <= 40:
            if not re.match(r"^(第\s*\d+\s*集|人物|△|【)", x):
                return x.strip("《》").strip()
    return lines[0].strip("《》").strip() if lines else ""


def ep_numbers(text):
    out = []
    for raw in text.split("\n"):
        m = EP_RE.match(raw.strip())
        if m:
            v = zh2int(m.group(1))
            if v is not None:
                out.append(v)
    return out


def reverse_rules(rules):
    pairs = []
    for k in ("title_fix", "honor_fix", "scene_fix", "prop_fix", "name_fix", "en_fix"):
        for item in rules.get(k, []):
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            old, new = item[0], item[1]
            if old and new and old != new:
                pairs.append((str(new), str(old)))
    pairs.sort(key=lambda kv: -len(kv[0]))
    return pairs


def apply_reverse(text, pairs):
    for new, old in pairs:
        text = text.replace(new, old)
    return text


def multiset_same(a, b):
    ca, cb = collections.Counter(a), collections.Counter(b)
    return sum((ca & cb).values())


def forbid_list(rules):
    fb = [x for x in rules.get("forbid_after", []) if x]
    if fb:
        return fb, False
    auto = []
    for k in ("name_fix", "honor_fix", "scene_fix", "prop_fix"):
        for item in rules.get(k, []):
            if isinstance(item, (list, tuple)) and len(item) >= 2 and item[0] and len(item[0]) >= 2:
                auto.append(str(item[0]))
    return sorted(set(auto), key=len, reverse=True), True


COSTUME_NOUNS = tuple(sorted({
    "连衣裙", "百褶裙", "半身裙", "旗袍", "长裙", "短裙", "裙子", "裙",
    "西装", "风衣", "大衣", "外套", "夹克", "衬衫", "衬衣", "毛衣", "针织衫", "卫衣",
    "马甲", "背心", "礼服", "婚纱", "制服", "校服", "工服", "睡衣", "浴袍",
    "披风", "长袍", "斗篷", "棉袄", "袄", "羽绒服", "棉服",
    "牛仔裤", "长裤", "短裤", "裤子", "套装", "围裙", "罩衫", "龙袍", "盔甲", "铠甲",
    "僧袍", "道袍", "围巾", "丝巾", "领带", "领结", "帽子", "头盔", "靴子", "皮鞋",
    "高跟鞋", "运动鞋", "耳环", "耳钉", "项链", "手镯", "戒指", "玉佩", "发簪",
}, key=len, reverse=True))
COLOR_WORDS = tuple(sorted({
    "浅白", "米白", "奶白", "月白", "素白", "雪白", "纯白", "象牙白", "惨白", "苍白", "灰白", "银白",
    "浅蓝", "深蓝", "藏青", "宝蓝", "天蓝", "湖蓝", "浅粉", "藕粉", "玫粉", "桃粉",
    "浅灰", "深灰", "烟灰", "银灰", "浅绿", "墨绿", "草绿", "翠绿", "浅黄", "鹅黄", "姜黄", "明黄",
    "大红", "酒红", "枣红", "暗红", "正红", "玫红", "橘红", "浅紫", "深紫", "香芋紫",
    "驼色", "咖色", "棕色", "褐色", "金色", "银色", "黑色", "白色", "红色", "蓝色", "绿色", "黄色",
    "灰色", "紫色", "粉色", "青色", "橙色", "彩色", "米色", "杏色", "裸色", "香槟色", "墨色", "素色",
    "花色", "白", "黑", "红", "蓝", "绿", "黄", "灰", "金", "银", "紫", "粉", "棕", "褐", "驼", "米",
    "青", "橙", "彩", "咖",
}, key=len, reverse=True))
COLOR_MODIFIER_CHARS = set("浅深淡浓米奶月素雪纯皎暗亮艳")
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


def color_start(window):
    start = None
    for i in range(len(window) - 1, -1, -1):
        for w in COLOR_WORDS:
            if window.startswith(w, i):
                start = i
                break
        if start is not None:
            break
    if start is None:
        return None
    while start > 0 and window[start - 1] in COLOR_MODIFIER_CHARS:
        start -= 1
    return start


def costume_phrases(text):
    out = set()
    for noun in COSTUME_NOUNS:
        for m in re.finditer(re.escape(noun), text):
            window = text[max(0, m.start() - 4):m.start()].replace("的", "")
            i = color_start(window)
            if i is None:
                continue
            out.add(window[i:] + noun)
    keep = []
    for x in sorted(out, key=len, reverse=True):
        if not any(x != y and x in y for y in keep):
            keep.append(x)
    return keep


def color_family(head):
    h = head.replace("色", "").replace("的", "")
    for kw, fam in COLOR_SPECIAL:
        if kw in h:
            return fam
    for ch in reversed(h):
        if ch in COLOR_CHAR_FAMILY:
            return COLOR_CHAR_FAMILY[ch]
    return None


def costume_check(text):
    by_noun = collections.defaultdict(dict)
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        if not (s.startswith("△") or DLG_RE.match(s)):
            continue
        for ph in costume_phrases(s):
            for noun in COSTUME_NOUNS:
                if ph.endswith(noun):
                    by_noun[noun].setdefault(ph, s[:48])
                    break
    dupes = []
    for noun in sorted(by_noun):
        groups = collections.defaultdict(list)
        for ph in sorted(by_noun[noun]):
            fam = color_family(ph[:len(ph) - len(noun)])
            if fam:
                groups[fam].append(ph)
        for fam, ps in sorted(groups.items()):
            if len(ps) >= 2:
                dupes.append((noun, fam, ps))
    return dupes


DEFAULT_REGISTER_FORBID = (
    "俺,俺们,俺家,咋整,咋弄,干哈,啥玩意儿,麻溜,得劲儿,带劲儿,贼拉,贼溜,忒,"
    "老鼻子,老些个,真真儿的,晓得咧,中咧,中不中,娘们儿,老娘们儿,爷们儿,"
    "腰杆子,票子,钢镚儿,旮旯,赶明儿,后晌,前儿个,后儿个,整挺好"
)


def register_check(base_text, reskin_text, words):
    out = []
    for w in words:
        w = w.strip()
        if not w:
            continue
        nb = base_text.count(w)
        nr = reskin_text.count(w)
        if nr > nb:
            out.append((w, nr - nb))
    return out


def check(base_text, reskin_text, rules, title_override=None, max_title_len=20,
          min_change=30.0, max_change=70.0, check_register=True,
          check_costume=True, register_words=None, reskin_path=""):
    fail, warn, info = [], [], []
    bscenes, rscenes = parse_script(base_text), parse_script(reskin_text)
    bmap, rmap = scene_map(bscenes), scene_map(rscenes)

    title = extract_title(reskin_text, title_override)
    tlen = len(title)
    if not title:
        warn.append("未识别到剧名（可用 --title 指定）")
    elif tlen > max_title_len:
        fail.append("剧名 %d 字符，超过上限 %d：%s" % (tlen, max_title_len, title))
    else:
        info.append("剧名 %d 字符（上限 %d）：%s" % (tlen, max_title_len, title))

    bep, rep = ep_numbers(base_text), ep_numbers(reskin_text)
    bset, rset = set(bep), set(rep)
    if len(bep) != len(bset):
        warn.append("原稿集号有重复：%s" % sorted(x for x in bset if bep.count(x) > 1))
    if len(rep) != len(rset):
        fail.append("换皮稿集号有重复：%s" % sorted(x for x in rset if rep.count(x) > 1))
    if bset != rset:
        fail.append("集号不一致：原稿缺 %s / 换皮缺 %s" % (sorted(bset - rset), sorted(rset - bset)))
    else:
        info.append("集数一致：%d 集" % len(rset))

    bkeys, rkeys = [s["key"] for s in bscenes], [s["key"] for s in rscenes]
    miss = [k for k in bkeys if k not in rmap]
    extra = [k for k in rkeys if k not in bmap]
    if miss or extra:
        fail.append("场次不 1:1：缺 %s / 多 %s" % (miss[:12], extra[:12]))
    elif bkeys != rkeys:
        fail.append("场次顺序不一致（场次数相同，但顺序变了）")
    else:
        info.append("场次 1:1：%d 场" % len(bkeys))

    pairs = reverse_rules(rules) if rules else []

    person_bad, action_bad, d_tot, d_same = [], [], 0, 0
    for key in bkeys:
        b, r = bmap.get(key), rmap.get(key)
        if not r:
            continue
        bp = [apply_reverse(x, pairs) for x in b["persons"]]
        rp = [apply_reverse(x, pairs) for x in r["persons"]]
        if bp != rp:
            person_bad.append((key, bp, rp))
        ba = [apply_reverse(x, pairs) for x in b["actions"]]
        ra = [apply_reverse(x, pairs) for x in r["actions"]]
        if ba != ra:
            lost = [x for x in ba if x not in ra]
            added = [x for x in ra if x not in ba]
            action_bad.append((key, lost, added))
        d_tot += len(b["dialogues"])
        d_same += multiset_same(b["dialogues"], r["dialogues"])

    if person_bad:
        fail.append("人物行还原后不一致：%d 场（例 %s）" % (len(person_bad), person_bad[0][0]))
    if action_bad:
        if pairs:
            fail.append("△ 动作行还原后仍有 %d 场不一致（应只换专名）" % len(action_bad))
        else:
            warn.append("△ 动作行有 %d 场不一致；未给 --rules，无法判定是否只换了专名" % len(action_bad))
    d_rate = (1.0 - d_same / float(d_tot)) * 100.0 if d_tot else 0.0
    if d_tot:
        msg = "对白改动率 %.1f%%（%d / %d 行）" % (d_rate, d_tot - d_same, d_tot)
        if d_rate < min_change or d_rate > max_change:
            warn.append(msg + "，超出提示区间 %.0f%%–%.0f%%" % (min_change, max_change))
        else:
            info.append(msg)

    if rules:
        fb, auto = forbid_list(rules)
        hits = [(x, reskin_text.count(x)) for x in fb if reskin_text.count(x) > 0]
        if hits:
            fail.append("旧名残留 %d 个：%s" % (len(hits), hits[:8]))
        elif fb:
            info.append("旧名残留 0（检查 %d 个旧串%s）" % (len(fb), " · 自动取自规则旧键" if auto else ""))

    if check_register:
        words = register_words if register_words else DEFAULT_REGISTER_FORBID.split(",")
        reg = register_check(base_text, reskin_text, words)
        if reg:
            fail.append("语域越档（原稿没有、本稿新冒出）：%s" % reg[:8])
        else:
            info.append("语域越档 0")

    if check_costume:
        dupes = costume_check(reskin_text)
        if dupes:
            fail.append("同装异名 %d 组：%s" % (len(dupes), ["%s/%s:%s" % (n, f, "/".join(ps)) for n, f, ps in dupes[:4]]))
        else:
            info.append("同装异名 0")

    if reskin_path:
        m = re.search(r"([0-9]{1,4})\s*集", os.path.basename(reskin_path))
        if m:
            claimed = int(m.group(1))
            actual = len(rset)
            if claimed != actual:
                fail.append("文件名写 %d 集，正文实际 %d 集" % (claimed, actual))
            else:
                info.append("文件名集数一致：%d 集" % actual)

    return dict(fail=fail, warn=warn, info=info, title=title, title_len=tlen,
                episodes=len(rset), scenes=len(rkeys), dialogue_rate=d_rate,
                d_tot=d_tot, d_same=d_same, action_bad=action_bad,
                person_bad=person_bad)


def render(res, base_path, reskin_path, rules_path):
    L = ["# 换皮体检报告", "",
         "- 原稿：%s" % base_path,
         "- 换皮稿：%s" % reskin_path,
         "- 规则表：%s" % (rules_path or "（未提供）"), "",
         "## 一、结论", ""]
    if res["fail"]:
        L.append("**FAIL**：%d 个红项，必须改完再交稿。" % len(res["fail"]))
    else:
        L.append("**PASS**：红项 0。")
    L += ["", "| 指标 | 数值 |", "|---|---|",
          "| 剧名长度 | %d 字符 |" % res["title_len"],
          "| 集数 | %d |" % res["episodes"],
          "| 场次 | %d |" % res["scenes"],
          "| 对白改动率 | %.1f%%（%d / %d 行） |" % (res["dialogue_rate"], res["d_tot"] - res["d_same"], res["d_tot"]),
          ""]
    if res["fail"]:
        L += ["## 二、红项（必须改）", ""]
        L += ["- %s" % x for x in res["fail"]]
        L.append("")
    if res["warn"]:
        L += ["## 三、提示（可留 / 需人工确认）", ""]
        L += ["- %s" % x for x in res["warn"]]
        L.append("")
    if res["info"]:
        L += ["## 四、通过项", ""]
        L += ["- %s" % x for x in res["info"]]
        L.append("")
    if res["action_bad"]:
        L += ["## 五、△ 动作行异常（前 10 场）", ""]
        for key, lost, added in res["action_bad"][:10]:
            L.append("- 第%d集 %d-%d 场：丢 %d 行 / 多 %d 行" % (key[0], key[0], key[1], len(lost), len(added)))
            for x in lost[:2]:
                L.append("  - 丢：%s" % x[:80])
            for x in added[:2]:
                L.append("  - 多：%s" % x[:80])
        L.append("")
    L += ["## 六、口径", "",
          "- 本器只报不改；红项判定见各节。",
          "- 未给 --rules 时，无法做「专名还原后逐行比对」，只报提示。",
          "- 对白改动率只统计台词行（不含 OS）；△ 动作行不计入。",
          ""]
    return "\n".join(L) + "\n"


def selftest():
    total = 0
    ok = 0

    def chk(name, cond):
        nonlocal total, ok
        total += 1
        if cond:
            ok += 1
        else:
            print("  FAIL:", name)

    base = "\n".join([
        "第1集", "1-1：日 外 小区门口", "人物：沈知夏、王婶",
        "△沈知夏攥着零钱。", "沈知夏：大哥，我还差四块。", "王婶：你又来晚了。",
        "1-2：夜 内 顾家客厅", "人物：沈知夏、何淑芬",
        "△何淑芬把碗一推。", "何淑芬：这个月的钱呢？", "沈知夏：妈，就剩两百了。",
        "第2集", "2-1：日 内 医院病房", "人物：沈知夏、顾承安",
        "△顾承安推门进来。", "顾承安：你怎么了？",
    ])
    reskin = (base.replace("沈知夏", "林晚").replace("顾承安", "周砚")
                  .replace("何淑芬", "赵桂兰").replace("顾家客厅", "周宅前厅")
                  .replace("赵桂兰把碗一推。", "赵桂兰把碗重重一放。"))
    rules = {"name_fix": [["沈知夏", "林晚"], ["顾承安", "周砚"], ["何淑芬", "赵桂兰"]],
             "scene_fix": [["顾家客厅", "周宅前厅"]],
             "forbid_after": ["沈知夏", "顾承安", "何淑芬"]}

    chk("parse 3 scenes", len(parse_script(base)) == 3)
    chk("title extract", extract_title("《新剧名》\n\n剧本信息") == "新剧名")
    chk("zh2int", zh2int("十二") == 12 and zh2int("3") == 3)
    chk("reverse", apply_reverse("林晚", reverse_rules(rules)) == "沈知夏")
    chk("costume dup", len(costume_check("△她穿着白色旗袍。\n△她换了米白色旗袍。")) == 1)
    chk("register new", len(register_check("没有", "俺来了", ["俺"])) == 1)
    r = check(base, reskin, rules, title_override="新剧名", reskin_path="《新剧名》2集-换皮版.md")
    chk("forbid clean", any("旧名残留 0" in x for x in r["info"]))
    chk("action detected", len(r["action_bad"]) == 1)
    chk("scene ok", r["scenes"] == 3)
    chk("dialogue rate", 0 <= r["dialogue_rate"] <= 100)
    clean = reskin.replace("赵桂兰把碗重重一放。", "赵桂兰把碗一推。")
    r2 = check(base, clean, rules, title_override="新剧名", reskin_path="《新剧名》2集-换皮版.md")
    chk("clean pass", len(r2["fail"]) == 0)

    print("selftest: %d/%d pass" % (ok, total))
    return 0 if ok == total else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--reskin")
    ap.add_argument("--rules")
    ap.add_argument("--title", default="")
    ap.add_argument("--max-title-len", dest="max_title_len", type=int, default=20)
    ap.add_argument("--min-change", dest="min_change", type=float, default=30.0)
    ap.add_argument("--max-change", dest="max_change", type=float, default=70.0)
    ap.add_argument("--register-forbid", dest="register_forbid", default="")
    ap.add_argument("--no-register-check", dest="no_register_check", action="store_true")
    ap.add_argument("--no-costume-check", dest="no_costume_check", action="store_true")
    ap.add_argument("--report")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if not a.base or not a.reskin:
        print("缺少 --base / --reskin；用 --selftest 跑自测", file=sys.stderr)
        return 2
    try:
        bt = read_text(a.base)
        rt = read_text(a.reskin)
    except Exception as e:
        print("读文件失败：%s" % e, file=sys.stderr)
        return 2
    rules = {}
    if a.rules:
        try:
            with io.open(a.rules, "r", encoding="utf-8-sig") as f:
                rules = json.load(f)
        except Exception as e:
            print("读规则表失败：%s" % e, file=sys.stderr)
            return 2
    words = [x for x in a.register_forbid.split(",") if x.strip()] if a.register_forbid else None

    res = check(bt, rt, rules, title_override=a.title, max_title_len=a.max_title_len,
                min_change=a.min_change, max_change=a.max_change,
                check_register=not a.no_register_check,
                check_costume=not a.no_costume_check,
                register_words=words, reskin_path=a.reskin)

    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif not a.quiet:
        print("RESULT:", "FAIL" if res["fail"] else "PASS")
        for x in res["fail"]:
            print("  [FAIL]", x)
        for x in res["warn"]:
            print("  [WARN]", x)
        for x in res["info"]:
            print("  [OK]  ", x)

    if a.report:
        with io.open(a.report, "w", encoding="utf-8") as f:
            f.write(render(res, a.base, a.reskin, a.rules))
        if not a.quiet:
            print("report ->", a.report)

    return 1 if res["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
