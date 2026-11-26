# -*- coding: utf-8 -*-
r"""build_roster.py —— 从源文机器转录名册（v1.0 · GAP-339 / GAP-341）

定位：**候选池生成器**（供 `scan_payoff.py` 的 `E` 通道使用）。
      **不并入主表施害方池** —— 主表只认人工核过的 `cast_roster`（纪律 16 / 18 / 19）。

转录来源（**互斥优先级 · 取第一个非空**）：

  **S1** 「**人物 / 出场人物**」行 —— 作者署名的场次人物行（v1.0 的 `人物：` ＋ **v1.0 扩 `出场人物：`**）
  **S2** 「**人设**」块身份行 —— `女主：方青然` / `女宝：方景星（星星）`（**含括号别名**）
  **S3** **台词说话人** —— 行首 `名字：`，**出现 ≥3 次**；剥尾部 `os / vo` ＋ **前缀吸收**

  **S1 非空 → 只用 S1；S1 空 → S2 ∪ S3**（S2 是作者署名但常不全，S3 补全）。
  依据：全库 50 部实测 —— S1 覆盖 **25 部**（其中 **1 部**因扩源而变）；S2/S3 覆盖 **6 部**（**GAP-341**）。

过滤（**五步 · S1/S2/S3 同用**）：
  1. 切分（`、，,／/｜|·空白`）；
  2. 丢弃：**非纯汉字** / 长度 **<2** / **>6** —— 判前**先剥尾部阿拉伯数字**（`女配1` → `女配`、`宾客1` → `宾客`）；
  3. **剥离身份前缀**（`PREFIX` · 最长优先 · 反复 · 剥后须 ≥2）；
  4. 丢弃**集合与泛称**：以「等」结尾 ／ 含 `DENY_SUB` ／ 命中 `DENY_EXACT` ／
     以 `DENY_SUFFIX` 结尾（且长于该后缀）／ 以 `NUM_HEAD` 数量词起头；
  5. 丢弃**主角**（**宽松识别**：整串 ／ `（` 之前按 `／、` 切分后的任一段 ／ 该段以 tok 为前缀）；去重。

**前缀吸收（仅 S3）**：若候选 `r` 是另一**更常见**候选 `o` 的严格前缀扩展（`r.startswith(o)` 且 `count(o) ≥ count(r)`），
则丢弃 `r` —— 用于清理 `宋襄轻声` / `沈纪鸣os` 这类**说话方式污染**。

用法：
    python build_roster.py <corpus_root> [--feed <dir>]... [--json <out.json>] [drama_id ...]
"""

import io, os, re, sys, glob, json, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from feed_path import find_source

DENY_SUB = ("若干", "群众", "路人", "众人", "所有人", "百官", "使团", "群演", "等人", "所有", "一行", "们")
DENY_EXACT = {
 "太监", "小太监", "护卫", "侍卫", "丫鬟", "仆人", "手下", "随从", "美女", "才子", "书生",
 "服务员", "保安", "经理", "掌柜", "小二", "宾客", "高管", "官员", "商人", "学子",
 "百姓", "平民", "难民", "士兵", "将领", "大臣", "孩童", "小孩", "老人", "妇女",
 "男子", "女子", "大汉", "妇人", "姑娘", "小姐", "少年", "青年", "下人", "仆役",
 "医者", "郎中", "厨子", "伙计", "店主", "老鸨", "舞女", "乐师", "侍女", "家丁", "镖师",
 "衙役", "差役", "捕快", "混混", "保镖", "警察", "医生", "护士", "客人", "总督",
 "商家", "胡商", "商贩", "商队", "顾客", "灾民", "狗腿子", "暗影", "花魁", "美人",
 "两人", "三人", "四人", "五人", "众人甲", "护卫长", "督察", "众人乙",
 "佣人", "女佣", "佣人们", "仆人们", "下人们", "侍女们",
}
DENY_SUFFIX = ("经理", "服务员", "医生", "护士", "警察", "保安", "掌柜", "小二", "护卫", "侍卫",
               "丫鬟", "仆人", "随从", "太监", "统领", "神使", "使臣", "混混", "保镖", "衙役", "差役",
               "捕快", "家丁", "镖师", "侍女", "乐师", "舞女", "老鸨", "厨子", "伙计", "店主",
               "郎中", "医者", "文人", "武将", "文武官", "大臣", "官员", "百姓", "平民", "难民",
               "士兵", "管事", "管家", "小厮", "书童", "门房", "女仆", "宾客", "众官")
PREFIX = ["布政司", "布政使", "千牛卫", "禁卫军", "禁卫", "皇太后", "大皇子", "二皇子", "三皇子",
          "四皇子", "五皇子", "六皇子", "七皇子", "皇子", "皇后", "贵妃", "太后", "王妃", "驸马",
          "太监", "丫鬟", "仆人", "随从", "侍卫", "护卫", "家丁", "镖师", "老鸨", "花魁",
          "管家", "掌柜", "小厮", "书童", "军师", "太子妃", "太子", "手下", "众", "小", "老", "大"]
NUM_HEAD = ("两", "俩", "四", "五", "七", "八", "九", "十", "百", "千", "数", "几", "众", "群")


RE_DIGIT = re.compile(r"[0-9]+$")
RE_ROLE_LINE = re.compile(r"(?m)^[ \t]*([\u4e00-\u9fa5]{1,6}[0-9]?)\s*[：:]([^\n]*)")
RE_ROLE_HEAD = re.compile(r"^(?:女|男)(?:主|配|宝|一|二|三)$|^(?:反派|配角|主角)$")
RE_ALIAS = re.compile(r"[（(]([^）)]{1,12})[）)]")
RE_HEAD_SPLIT = re.compile(r"[，,。；;、\s]")
RE_SPK = re.compile(r"(?m)^[ \t]*([\u4e00-\u9fa5A-Za-z0-9]{1,8})\s*(?:[（(][^）)]{0,24}[）)])*\s*[：:]")
SPK_SKIP = {"出场人物", "人物", "主要人物", "人物表", "人设", "旁白", "字幕", "画外音",
            "时间", "地点", "场景", "内容", "主题", "片名", "剧名"}
SPK_TAIL = ("os", "OS", "Os", "oS", "vo", "VO", "Vo", "内心", "心声")
MIN_SPK = 3


def _txt_of(txt, pat):
    """按行取正则捕获（`pat` 须含一个捕获组）。"""
    return [m for m in re.findall(pat, txt, re.M) if m]


def _src_s1(txt):
    """S1：作者署名的「人物 / 出场人物」行。"""
    raw = []
    for L in re.findall(r"^[ \t]*(?:出场)?人物[：:]([^\n]*)$", txt, re.M):
        raw.append(L)
    return raw


def _src_s2(txt):
    """S2：「人设」块的**身份行**（`女主：X` / `女宝：X（别名）`）→ 姓名 ＋ 括号别名。"""
    out = []
    for head, rhs in RE_ROLE_LINE.findall(txt):
        h = RE_DIGIT.sub("", head)
        if not RE_ROLE_HEAD.match(h):
            continue
        main = RE_HEAD_SPLIT.split(re.split(r"[（(]", rhs)[0])[0].strip()
        if main:
            out.append(main)
        for a in RE_ALIAS.findall(rhs):
            out.append(a)
    return out


def _src_s3(txt):
    """S3：台词说话人（**出现 ≥3 次**）—— 剥尾部 `os/vo` ＋ **前缀吸收**（丢掉「常见短名的前缀扩展」）。"""
    cc = collections.Counter()
    for raw in RE_SPK.findall(txt):
        r = raw
        for t in SPK_TAIL:
            if r.endswith(t) and len(r) - len(t) >= 2:
                r = r[:-len(t)]
                break
        if r in SPK_SKIP or len(r) < 2:
            continue
        cc[r] += 1
    items = sorted(cc.items(), key=lambda kv: (-kv[1], kv[0]))
    keep = []
    for r, n in items:
        if n < MIN_SPK:
            continue
        if any(o != r and len(o) < len(r) and r.startswith(o) and cn >= n for o, cn in items):
            continue
        keep.append(r)
    return keep


def choices_of(txt):
    """（来源标签, 原始条目列表）—— **互斥优先级**：S1 非空只用 S1；否则 S2 ∪ S3。"""
    s1 = _src_s1(txt)
    if s1:
        return "S1", s1
    s2, s3 = _src_s2(txt), _src_s3(txt)
    if s2 or s3:
        return "S2+S3", s2 + s3
    return "—", []


def _tokens(txt):
    for L in choices_of(txt)[1]:
        for tok in re.split(r"[\u3001\uff0c,\uff0f/\uff5c|\u00b7\s]+", L):
            tok = tok.strip()
            if not (2 <= len(tok) <= 6) or not re.fullmatch(r"[\u4e00-\u9fa5]+", tok):
                continue
            yield tok


def _strip(tok):
    changed = True
    while changed:
        changed = False
        for p in sorted(PREFIX, key=len, reverse=True):
            if tok.startswith(p) and len(tok) - len(p) >= 2:
                tok = tok[len(p):]
                changed = True
                break
    return tok


def _bad(tok):
    if tok.endswith("等") or tok in DENY_EXACT:
        return True
    if any(s in tok for s in DENY_SUB):
        return True
    if any(len(tok) > len(s) and tok.endswith(s) for s in DENY_SUFFIX):
        return True
    if tok[0] in NUM_HEAD:
        return True
    return False


_HERO_SPLIT = re.compile(r"[\uFF08(\uFF09)\uFF0F/\u3001\uFF0C,\u00b7\s]+")


def hero_names(hero):
    """主角名候选（**宽松**）—— `characters_main[0]` 常写成 `宋知意/易稚（主角·归国女总裁…）`。

    取：① 整串；② `（`/`(` 之前的部分按 `／/、，,·空白` 切分后的各段（长 2–6）。
    这样 `秦云（秦剑心）` → {秦云（秦剑心）, 秦云}；`赵承` → {赵承}。
    """
    if not hero:
        return []
    h = str(hero).strip()
    out = [h]
    head = re.split(r"[\uFF08(]", h)[0]
    for seg in _HERO_SPLIT.split(head):
        seg = seg.strip()
        if 2 <= len(seg) <= 6:
            out.append(seg)
    return out


def _is_hero(tok, hero):
    for h in hero_names(hero):
        if tok == h or (len(tok) >= 2 and h.startswith(tok)):
            return True
    return False


def roster_of(txt, hero=None):
    keep, drop = collections.Counter(), collections.Counter()
    for raw in _tokens(txt):
        tok = _strip(RE_DIGIT.sub("", raw))
        if _bad(tok) or _is_hero(tok, hero):
            drop[raw] += 1
            continue
        keep[tok] += 1
    return sorted(keep), sorted(drop), sum(1 for _ in _tokens(txt))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    root = sys.argv[1]
    feeds, out, rest, a, i = [], None, [], sys.argv[2:], 0
    while i < len(a):
        if a[i] == "--feed" and i + 1 < len(a):
            feeds.append(a[i + 1]); i += 2
        elif a[i] == "--json":
            out = a[i + 1]; i += 2
        else:
            rest.append(a[i]); i += 1
    feeds = feeds or None
    dids = rest or sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, "cards", "*.json")))
    res = []
    for did in dids:
        cp = os.path.join(root, "cards", did + ".json")
        if not os.path.exists(cp):
            continue
        card = json.load(io.open(cp, encoding="utf-8"))
        fp, _ = find_source(root, card.get("source_file"), feeds)
        if not fp:
            continue
        hero = (card.get("characters_main") or [None])[0]
        txt = io.open(fp, encoding="utf-8", errors="replace").read()
        names, drop, hits = roster_of(txt, hero)
        if not names:
            print("%-12s 无场次人物行（跳过）" % did)
            continue
        res.append({"drama_id": did, "source_file": card.get("source_file"),
                    "src": choices_of(txt)[0], "hits": hits, "roster_machine": names, "dropped": drop})
        print("%-12s 源 %-8s 条目 %-4d 转录个体 %-4d 剔除 %-4d" % (did, choices_of(txt)[0], hits, len(names), len(drop)))
    if out:
        io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        print("\n写出 %s（%d 部）" % (out, len(res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())