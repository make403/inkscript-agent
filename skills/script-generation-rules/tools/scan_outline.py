#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
scan_outline.py  ·  v1.0

用途：CH76 - CH85 初筛。

  python scan_outline.py --card 01-设定卡.md
  python scan_outline.py --outline 02-分集大纲-60集.md [--episodes 60]
  python scan_outline.py --card 01-设定卡.md --outline 02-分集大纲-60集.md
  python scan_outline.py --selftest

判定：
  CH76 人物小传完备闸   —— 主角/主对手/(变数) 9 栏齐、其余命名角色已列
  CH77 世界观与信息释放 —— 前史世界观五栏非空、信息释放表 >=1 行且填满、底层真相非空
  CH78 分集大纲完备闸   —— 故事梗概四段齐、分集表三列齐、集号连续、卡点集已标性质
  CH82 卡点分布闸       —— 卡点类型（QT1-QT6）种类数 >=4、相邻卡点不同型
  CH85 打脸手段多样性闸 —— 打脸手段（PK1-PK5 + B##）种类数 >=3、相邻不同招、摊账本配额

口径：本脚本是"初筛"（代理指标 · 非语义判定）；标 WARN 的项不判违规，须人工确认。
"""
import io, os, re, sys

FAIL, WARN = [], []
OKS = []


def read(p):
    return io.open(p, encoding="utf-8-sig", newline="").read().replace("\r\n", "\n")


def jp(s):
    """去标点/空白后的长度。"""
    return len(re.sub(r"[\s\u3001\u3002\uff01\uff1f\uff1a\uff1b\uff0c\u2026\u2014\u00b7\u201c\u201d\u2018\u2019\uff08\uff09()\u300a\u300b\u3010\u3011\[\]/\|*`#-]+", "", s or ""))


def cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_sep(row):
    return all(re.fullmatch(r":?-{2,}:?", c) or c == "" for c in row) and any("-" in c for c in row)


def tables_after(lines, idx):
    """返回 idx 之后的第一张表：list of rows（已剔除分隔行）。"""
    i = idx + 1
    while i < len(lines) and not lines[i].strip().startswith("|"):
        i += 1
    rows = []
    while i < len(lines) and lines[i].strip().startswith("|"):
        r = cells(lines[i])
        if not is_sep(r):
            rows.append(r)
        i += 1
    return rows, i


def find_line(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    return -1


def strip_clean(s):
    s = re.sub(r"[*`>#]", "", s or "")
    return s.strip()


# ---------------- CH76 / CH77 ----------------
CARD_TITLE_ROWS = [
    ("可见身份", ["可见身份"]),
    ("Want 想要", ["想要"]),
    ("Need 真需要", ["真需要"]),
    ("Ghost 前史事件", ["前史事件"]),
    ("Lie 错误信念", ["错误信念"]),
    ("Flaw 行为缺陷", ["行为缺陷"]),
    ("引爆点", ["引爆点"]),
    ("弧光", ["弧光"]),
    ("说话方式", ["说话方式"]),
]

WORLD_ROWS = [
    ("故事开始之前", ["故事开始之前"]),
    ("时代与社会背景", ["时代与社会背景"]),
    ("关系既往", ["关系既往"]),
    ("表层规则", ["表层规则"]),
    ("底层真相", ["底层真相"]),
]


def scan_card(path):
    text = read(path)
    lines = text.split("\n")

    # --- CH76 ---
    i61 = find_line(lines, "### 6-1")
    if i61 < 0:
        FAIL.append("CH76: 缺「### 6-1. 人物小传」段")
        i61b = -1
    else:
        i61b = find_line(lines, "6-1b", i61)
        if i61b < 0:
            FAIL.append("CH76: 缺「6-1b. 其余命名角色速填表」")

    if i61 >= 0:
        rows, _ = tables_after(lines, i61)
        if len(rows) < 3:
            FAIL.append("CH76: 6-1 人物小传表不存在或为空")
        else:
            header = rows[0]
            if len(header) >= 4:
                for k in range(1, min(4, len(header))):
                    if "<" in header[k] or ">" in header[k] or jp(header[k]) < 2:
                        WARN.append("CH76: 6-1 第 %d 列表头未填（%s）" % (k + 1, header[k]))
            for label, keys in CARD_TITLE_ROWS:
                hit = None
                for r in rows[1:]:
                    if r and any(k in r[0] for k in keys):
                        hit = r
                        break
                if hit is None:
                    FAIL.append("CH76: 6-1 缺行「%s」" % label)
                    continue
                vals = hit[1:4]
                filled = [v for v in vals if jp(v) > 0]
                if len(filled) < 2:
                    FAIL.append("CH76: 「%s」填写不足（只填 %d 列，应 >=2）: %s" % (label, len(filled), " / ".join(vals)))
                elif len(filled) < 3:
                    WARN.append("CH76: 「%s」第 3 列（变数）为空" % label)
                if keys == ["弧光"] and hit:
                    v = " ".join(hit[1:4])
                    if ("从" not in v) or ("到" not in v):
                        FAIL.append("CH76: 「弧光」未按「从___到___」写")

    # 速填表行数
    quick = 0
    if i61b >= 0:
        qrows, _ = tables_after(lines, i61b)
        quick = sum(1 for r in qrows[1:] if r and jp(r[0]) > 0)
    # 主要人物表行数
    i6 = -1
    for _i, _ln in enumerate(lines):
        if re.match(r"^#{1,4}\s", _ln) and "主要人物表" in _ln:
            i6 = _i
            break
    named = 0
    if i6 >= 0:
        mrows, _ = tables_after(lines, i6)
        named = sum(1 for r in mrows[1:] if r and jp(r[0]) > 0)
    if i6 >= 0:
        covered = 3 + quick
        if named > covered:
            FAIL.append("CH76: 主要人物表 %d 人 > 已写小传 %d 人（9 栏 3 人 + 速填 %d 人）—— 命名角色未全覆盖"
                        % (named, covered, quick))
        else:
            OKS.append("CH76: 命名角色覆盖 %d/%d（9 栏 3 + 速填 %d）" % (named, named, quick))
    if i61b >= 0 and quick == 0:
        WARN.append("CH76: 6-1b 速填表为空（若命名角色只有 3 人可忽略）")

    # --- CH77 ---
    i62 = find_line(lines, "### 6-2")
    if i62 < 0:
        FAIL.append("CH77: 缺「### 6-2. 前史与世界观」段")
    else:
        wrows, _ = tables_after(lines, i62)
        if len(wrows) < 2:
            FAIL.append("CH77: 6-2 前史与世界观表不存在")
        else:
            for label, keys in WORLD_ROWS:
                hit = None
                for r in wrows[1:]:
                    if r and any(k in r[0] for k in keys):
                        hit = r
                        break
                if hit is None:
                    FAIL.append("CH77: 6-2 缺行「%s」" % label)
                elif jp(hit[1] if len(hit) > 1 else "") < 4:
                    FAIL.append("CH77: 6-2「%s」未填 / 过短（<4 字）" % label)
                else:
                    OKS.append("CH77: 6-2「%s」已填" % label)

    irel = -1
    for _i, _ln in enumerate(lines):
        if _ln.strip().startswith("**信息释放表"):
            irel = _i
            break
    if irel < 0:
        FAIL.append("CH77: 缺「信息释放表」")
    else:
        rrows, _ = tables_after(lines, irel)
        data = [r for r in rrows[1:] if r and jp(r[0]) > 0]
        if not data:
            FAIL.append("CH77: 信息释放表无数据行")
        for r in data:
            missing = [k + 1 for k in range(min(4, len(r))) if jp(r[k]) == 0]
            if missing:
                FAIL.append("CH77: 信息释放表有一行缺列 %s" % missing)
        if data:
            OKS.append("CH77: 信息释放表 %d 行" % len(data))
        late = [r[1] for r in data if len(r) > 1 and ("后段" in " ".join(r) or "后段" in r[1])]
        if not late:
            WARN.append("CH77: 信息释放表里没有标「后段」释放的信息（底层真相一般应留到后段）")


# ---------------- CH78 ----------------
EP_RE = re.compile(r"EP\s*0*(\d+)", re.I)


def scan_outline(path, episodes=None):
    text = read(path)
    lines = text.split("\n")

    for k in ["## 一、故事梗概", "### 1.1", "### 1.2", "### 1.3", "### 1.4"]:
        if find_line(lines, k) < 0:
            FAIL.append("CH78: 缺「%s」" % k)

    def body_after(marker, minlen, label):
        i = find_line(lines, marker)
        if i < 0:
            return
        buf = []
        for j in range(i + 1, len(lines)):
            s = lines[j].strip()
            if s.startswith("#") or (s.startswith("|") and buf):
                break
            if s.startswith("|"):
                continue
            buf.append(strip_clean(s))
        txt = " ".join(buf)
        n = jp(txt)
        if n < minlen:
            FAIL.append("CH78: %s 内容过短（去标点 %d 字，应 >=%d）" % (label, n, minlen))
        else:
            OKS.append("CH78: %s 去标点 %d 字" % (label, n))

    body_after("### 1.1", 15, "1.1 一句话故事")
    body_after("### 1.2", 15, "1.2 主题句")
    body_after("### 1.4", 60, "1.4 全剧梗概")

    # 1.3 分段梗概
    i13 = find_line(lines, "### 1.3")
    if i13 >= 0:
        srows, _ = tables_after(lines, i13)
        data = [r for r in srows[1:] if r and jp(r[0]) > 0]
        if len(data) < 2:
            FAIL.append("CH78: 1.3 分段故事梗概 <2 段（至少免费段 + 一卡段）")
        for r in data:
            seg = r[0]
            blob = " ".join(r)
            if jp(r[2] if len(r) > 2 else "") < 30:
                FAIL.append("CH78: 1.3「%s」这一段梗概过短（<30 字）" % seg)
            if jp(r[4] if len(r) > 4 else "") == 0:
                FAIL.append("CH78: 1.3「%s」未写「结尾卡在哪」" % seg)
        if not data:
            FAIL.append("CH78: 1.3 分段梗概表为空")
        else:
            OKS.append("CH78: 分段梗概 %d 段" % len(data))

    # 卡点集
    cards = set()
    ic = find_line(lines, "卡点集")
    if ic >= 0:
        tail = lines[ic].split("卡点集", 1)[1]
        cards = set(int(x) for x in re.findall(r"\d+", tail))
    if not cards:
        for ln in lines:
            if ln.strip().startswith("|") and "★" in ln:
                m = EP_RE.search(ln)
                if m:
                    cards.add(int(m.group(1)))
    if not cards:
        WARN.append("CH78: 未解析到卡点集（抬头「卡点集 …」缺失）")

    # 分集表
    ih = -1
    for i, ln in enumerate(lines):
        if ln.strip().startswith("|") and ("因果承接" in ln) and ("价值转变" in ln) and ("卡点性质" in ln):
            ih = i
            break
    if ih < 0:
        FAIL.append("CH78: 分集表缺表头（须含「因果承接 / 价值转变 / 卡点性质」三列）")
        return
    hdr = cells(lines[ih])
    idx = {}
    for name in ["事件", "因果承接", "价值转变", "卡点性质"]:
        idx[name] = next((k for k, c in enumerate(hdr) if name in c), -1)
    for name in ["因果承接", "价值转变", "卡点性质"]:
        if idx[name] < 0:
            FAIL.append("CH78: 分集表缺列「%s」" % name)
            return

    eps = []
    probs = []
    for j in range(ih + 1, len(lines)):
        s = lines[j].strip()
        if not s.startswith("|"):
            if s == "":
                continue
            break
        r = cells(lines[j])
        if is_sep(r) or not r:
            continue
        m = EP_RE.search(r[0])
        if not m:
            continue
        n = int(m.group(1))
        eps.append(n)
        get = lambda k: (r[k] if 0 <= k < len(r) else "").strip()
        ev, cs, vv, cd = get(idx["事件"]), get(idx["因果承接"]), get(idx["价值转变"]), get(idx["卡点性质"])
        if jp(ev) < 6:
            probs.append("EP%d 事件过短" % n)
        if jp(cs) == 0:
            probs.append("EP%d 因果承接为空" % n)
        elif n >= 2 and "因为" not in cs:
            probs.append("EP%d 因果承接未写成「因为…」（现：%s）" % (n, cs[:24]))
        if jp(vv) == 0:
            probs.append("EP%d 价值转变为空" % n)
        elif ("→" not in vv) and ("->" not in vv):
            probs.append("EP%d 价值转变缺方向箭头（现：%s）" % (n, vv[:24]))
        is_card = (n in cards) or ("★" in " ".join(r))
        if is_card:
            if jp(cd) == 0 or jp(strip_clean(cd)) == 1 and cd.strip() == "—":
                probs.append("EP%d 是卡点集但未写「卡点性质」" % n)
        else:
            if cd and cd not in ("—", "-", "－"):
                WARN.append("EP%d 非卡点集却填了卡点性质（%s）" % (n, cd[:16]))

    if not eps:
        FAIL.append("CH78: 分集表未解析到任何 EP 行")
        return
    exp = list(range(1, max(eps) + 1))
    miss = sorted(set(exp) - set(eps))
    if miss:
        FAIL.append("CH78: 分集表集号不连续，缺 %s" % miss[:12])
    if episodes:
        if max(eps) != episodes:
            FAIL.append("CH78: 分集表末集 = EP%d，与 --episodes %d 不一致" % (max(eps), episodes))
    for p in probs:
        FAIL.append("CH78: " + p)
    OKS.append("CH78: 分集表 %d 行（EP1–EP%d），卡点集 %s" % (len(eps), max(eps), sorted(cards) or "未解析"))


# ---------------- CH79 / CH80 / CH83 / CH84（设定卡侧） ----------------
RHYTHM_CODES = ["RT-A", "RT-B", "RT-C", "RT-D", "RT-E"]


def scan_card_v6621(path):
    text = read(path)
    lines = text.split("\n")
    i63 = find_line(lines, "6-3")
    if i63 < 0:
        FAIL.append("CH84: 设定卡缺「### 6-3. 节奏型与反派恶报」段（v1.0）")
    hits = [c for c in RHYTHM_CODES if c in text]
    if not hits:
        FAIL.append("CH84: 未找到节奏型代码（RT-A - RT-E），rhythm_type 未登记")
    else:
        OKS.append("CH84: 节奏型代码命中 %s" % " ".join(hits))
    if "transition_ep" not in text:
        WARN.append("CH84: 未见 transition_ep（过渡集/缓冲集）登记项")
    if "恶报" not in text:
        FAIL.append("CH79: 缺反派恶报台账（表 21 / 6-3 2）")
    else:
        iV = find_line(lines, "恶报形式")
        if iV < 0:
            iV = i63
        rows, _ = tables_after(lines, iV) if iV >= 0 else ([], 0)
        filled = sum(1 for r in rows[1:] if r and jp(r[0]) > 0)
        if filled == 0:
            WARN.append("CH79: 反派恶报台账为空（未填反派行）")
        else:
            OKS.append("CH79: 反派恶报台账 %d 行" % filled)
    if "暖底" not in text:
        FAIL.append("CH80: 缺结局暖底条（6-3 3）")
    else:
        OKS.append("CH80: 结局暖底条已填")
    if "hero_golden_lines" not in text:
        WARN.append("CH83: 未见 hero_golden_lines（主角金句清单）登记项")
    else:
        OKS.append("CH83: hero_golden_lines 已登记")


# ---------------- CH81 / CH82（分集大纲侧） ----------------
Q_CODES = ["QT1", "QT2", "QT3", "QT4", "QT5", "QT6"]
HINT_WORDS = ["存进收藏", "抬了一下眼皮", "一句没说", "没说话", "没回头"]


def scan_outline_v6621(path):
    text = read(path)
    lines = text.split("\n")
    hidx = -1
    for i, ln in enumerate(lines):
        if ln.strip().startswith("|") and "卡点性质" in ln and "卡点类型" in ln:
            hidx = i
            break
    if hidx < 0:
        WARN.append("CH82: 分集表未见「卡点类型」列（v1.0）；无法核验 QT 分布")
        return
    header = cells(lines[hidx])
    kq = -1
    for i, c in enumerate(header):
        if "卡点类型" in c:
            kq = i
            break
    if kq < 0:
        WARN.append("CH82: 分集表「卡点类型」列表头未识别")
        return
    types = []
    hits = set()
    for ln in lines[hidx + 1:]:
        if not ln.strip().startswith("|"):
            break
        r = cells(ln)
        if is_sep(r) or not r:
            continue
        m = EP_RE.search(r[0])
        if not m:
            continue
        v = r[kq] if kq < len(r) else ""
        qs = [q for q in Q_CODES if q in v]
        if qs:
            types.append((int(m.group(1)), qs[0]))
        for w in HINT_WORDS:
            if w in ln:
                hits.add(w)
    if not types:
        WARN.append("CH82: 卡点类型列已建但未填（未解析到 QT1 - QT6）")
    else:
        distinct = sorted(set(t for _, t in types))
        if len(types) >= 4 and len(distinct) < 4:
            FAIL.append("CH82: 卡点类型仅 %d 种（应 >=4）：%s" % (len(distinct), " ".join(distinct)))
        else:
            OKS.append("CH82: 卡点类型 %d 种（%s）" % (len(distinct), " ".join(distinct)))
        adj = [types[i][1] for i in range(1, len(types)) if types[i][1] == types[i - 1][1]]
        if adj:
            FAIL.append("CH82: 相邻卡点同型 %d 处（%s）" % (len(adj), " ".join(adj)))
    if hits:
        WARN.append("CH81: 分集表出现暗示式写法 %s -- 人工复核是否已由场戏承担（代理指标）" % " ".join(sorted(hits)))
    else:
        OKS.append("CH81: 分集表未见暗示式写法（指标）")

# ---------------- CH85（打脸手段多样性 · 分集大纲侧 · v1.0 新增） ----------------
PK_CODES = ["PK1", "PK2", "PK3", "PK4", "PK5"]
PK_CORE = ["PK1", "PK2", "PK3", "PK4"]
LEDGER_B = {"B12", "B19", "B20"}


def scan_pk_outline(path):
    text = read(path)
    lines = text.split("\n")
    hidx = -1
    for i, ln in enumerate(lines):
        if ln.strip().startswith("|") and "打脸手段" in ln:
            hidx = i
            break
    if hidx < 0:
        WARN.append("CH85: 分集表未见「打脸手段」列（v1.0）；无法核验 PK 分布")
        return
    header = cells(lines[hidx])
    kp = kb = -1
    for i, c in enumerate(header):
        if "打脸手段" in c:
            kp = i
        if "桥段" in c:
            kb = i
    if kp < 0:
        WARN.append("CH85: 分集表「打脸手段」列表头未识别")
        return
    rows = []
    for ln in lines[hidx + 1:]:
        if not ln.strip().startswith("|"):
            break
        r = cells(ln)
        if is_sep(r) or not r:
            continue
        m = EP_RE.search(r[0])
        if not m:
            continue
        v = r[kp] if kp < len(r) else ""
        pks = [c for c in PK_CODES if c in v]
        bs = set(re.findall(r"\bB\d+\b", v))
        if not bs and kb >= 0:
            v2 = r[kb] if kb < len(r) else ""
            bs = set(re.findall(r"\bB\d+\b", v2))
        if pks or bs:
            rows.append((int(m.group(1)), pks[0] if pks else "", bs))
    if not rows:
        WARN.append("CH85: 「打脸手段」列已建但未填（未解析到 PK1 - PK5）")
        return
    distinct = sorted(set(p for _, p, _ in rows if p))
    if len(rows) >= 3 and len(distinct) < 3:
        FAIL.append("CH85: 打脸 PK 仅 %d 类（应 >=3）：%s" % (len(distinct), " ".join(distinct) or "无"))
    else:
        OKS.append("CH85: 打脸 PK %d 类（%s）" % (len(distinct), " ".join(distinct) or "-"))
    if len(rows) >= 4:
        miss = [c for c in PK_CORE if c not in distinct]
        if miss:
            FAIL.append("CH85: PK1 - PK4 未各出现 1 次，缺 %s" % " ".join(miss))
    adjp = [rows[i][1] for i in range(1, len(rows)) if rows[i][1] and rows[i][1] == rows[i - 1][1]]
    if adjp:
        FAIL.append("CH85: 相邻打脸同 PK 类 %d 处（%s）" % (len(adjp), " ".join(adjp)))
    adjb = []
    for i in range(1, len(rows)):
        both = rows[i][2] & rows[i - 1][2]
        if both:
            adjb.append("/".join(sorted(both)))
    if adjb:
        FAIL.append("CH85: 相邻打脸同 B 编号 %d 处（%s）" % (len(adjb), " ".join(adjb)))
    ledger = sum(1 for _, _, bs in rows if bs & LEDGER_B)
    if ledger > 3:
        FAIL.append("CH85: 摊账本（B12/B19/B20）合计 %d 次 > 3（配额超限）" % ledger)
    else:
        OKS.append("CH85: 摊账本 %d 次（配额 <=3）" % ledger)


def selftest():
    """自检：用内置样例跑 CH82 / CH85 解析，须 0 FAIL。"""
    global FAIL, WARN, OKS
    sample = [
        "| 集数 | 事件 | 因果承接 | 价值转变 | 信息增量 | 钩子 | 结尾钩子原句 | 桥段 | 卡点性质 | 卡点类型（`QT1`-`QT6`） | 打脸手段（`PK1`-`PK5`） |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        "| EP1 | a | 开篇 | x→y | z | H01 | e | B02 | — | — | — |",
        "| EP9 ★ | a | b | x→y | z | H02 | e | B19 | g | `QT1` | `PK3`（B19） |",
        "| EP15 ★ | a | b | x→y | z | H03 | e | B21 | g | `QT2` | `PK4`（B21） |",
        "| EP21 ★ | a | b | x→y | z | H06 | e | B03 | g | `QT3` | `PK1`（B03） |",
        "| EP27 ★ | a | b | x→y | z | H08 | e | B52 | g | `QT4` | `PK2`（B52） |",
    ]
    import tempfile
    fd, fp = tempfile.mkstemp(suffix=".md")
    os.close(fd)
    io.open(fp, "w", encoding="utf-8", newline="").write("\n".join(sample) + "\n")
    f0, w0, o0 = list(FAIL), list(WARN), list(OKS)
    FAIL.clear(); WARN.clear(); OKS.clear()
    scan_outline_v6621(fp)
    scan_pk_outline(fp)
    nf = len(FAIL)
    print("selftest CH82/CH85：", "PASS" if nf == 0 else "FAIL")
    for s in FAIL:
        print("   [FAIL]", s)
    os.remove(fp)
    FAIL[:] = f0; WARN[:] = w0; OKS[:] = o0
    return nf == 0


def main():
    ap = sys.argv[1:]
    card = outline = None
    episodes = None
    k = 0
    while k < len(ap):
        if ap[k] == "--card":
            card = ap[k + 1]; k += 2
        elif ap[k] == "--outline":
            outline = ap[k + 1]; k += 2
        elif ap[k] == "--episodes":
            episodes = int(ap[k + 1]); k += 2
        elif ap[k] == "--selftest":
            sys.exit(0 if selftest() else 1)
        else:
            sys.stderr.write("unknown arg " + ap[k] + "\n"); sys.exit(2)
    if not card and not outline:
        sys.stderr.write(__doc__); sys.exit(2)
    if card:
        if not os.path.exists(card):
            FAIL.append("设定卡不存在: " + card)
        else:
            scan_card(card); scan_card_v6621(card)
    if outline:
        if not os.path.exists(outline):
            FAIL.append("分集大纲不存在: " + outline)
        else:
            scan_outline(outline, episodes); scan_outline_v6621(outline); scan_pk_outline(outline)

    print("=" * 66)
    print("scan_outline.py  ·  CH76 - CH85 初筛（代理指标 · 非语义判定）")
    print("=" * 66)
    for s in OKS:
        print("  [OK]   " + s)
    for s in WARN:
        print("  [WARN] " + s)
    for s in FAIL:
        print("  [FAIL] " + s)
    print("-" * 66)
    print("结果：%s   （FAIL %d / WARN %d）" % ("PASS" if not FAIL else "FAIL", len(FAIL), len(WARN)))
    sys.exit(0 if not FAIL else 1)


if __name__ == "__main__":
    main()