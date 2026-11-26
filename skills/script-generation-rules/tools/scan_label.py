# -*- coding: utf-8 -*-
# scan_label.py  ——  v1.0 新建 · 标签可见度扫描器
# 服务硬红线：CH21 前 3 秒露头 / CH44 标签可见度
# 用法：
#   python scan_label.py <剧本文件> [--card 设定卡.md] [--tags 隐藏身份,后悔流] [--free 10] [--json] [--selftest]
# 判据：写入 tags / TX 的每个卖点，必须在免费段内 >=1 次「可截图复述」级提醒（隐晦暗示只算伏笔，不算提醒）。
import io, os, re, sys, json

EP_RE = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集")
_ZH = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}

def zh2int(t):
    t = (t or "").strip()
    if t.isdigit():
        return int(t)
    if not t:
        return None
    if t == '十':
        return 10
    if t.startswith('十'):
        return 10 + _ZH.get(t[1], 0)
    if '十' in t:
        a, _, b = t.partition('十')
        return _ZH.get(a, 0) * 10 + (_ZH.get(b, 0) if b else 0)
    n = 0
    for c in t:
        if c not in _ZH:
            return None
        n = n * 10 + _ZH[c]
    return n
TAG_LINE = re.compile(r"^\s*(?:题材类型|tags|标签)[\uff1a:]\s*(.+)$")
SCENE_RE = re.compile(r"^\d+\s*[-\u2013\u2014]\s*\d+\s*[\uff1a:]")

DEFAULT_ANCHOR = {
    "隐藏身份": ["名片", "董事长", "总裁", "千金", "大小姐", "身份", "来头", "背景", "盛庭"],
    "后悔流": ["早知道", "后悔", "要是", "当初", "没想到", "良心"],
    "甜宠": ["宠", "疼", "喜欢", "心动"],
    "马甲": ["其实我", "真实身份", "真正的"],
    "打脸": ["看清楚", "睁大眼", "没想到吧"],
    "萌宝": ["妈妈", "爹地", "宝贝"],
    "婆媳": ["婆婆", "儿媳", "亲家"],
    "重生": ["上一世", "重生", "这辈子"],
    # v1.0 补：中老年女性主投标签（依据 w665 剧目 tags 实况）
    "家庭伦理": ["这个家", "一家人", "老宅", "老房", "亲人", "长辈", "亲戚", "分家", "养老"],
    "母女矛盾": ["妈", "女儿", "闺女", "养你", "母女", "生你"],
    "父子矛盾": ["爸", "儿子", "养你", "父子", "生的"],
    "婚姻背叛": ["离婚", "小三", "出轨", "第三者", "别的女人"],
    "养老": ["养老", "退休金", "养老金", "托老所", "敬老院", "老年公寓"],
    "房产": ["房子", "房产证", "过户", "拆迁", "补偿款", "老宅", "签字"],
    "逆袭": ["翻身", "轮到我", "从今天起", "走着瞧", "东山再起"],
    "复仇": ["报仇", "算账", "一笔一笔", "你等着", "血债"],
    "年代": ["工分", "供销社", "粮票", "大队", "知青", "八零", "七零"],
    "悬疑": ["线索", "证据", "是谁", "真相", "凶手"],
    "战神": ["战神", "归位", "军令", "属下", "参见"],
    "赘婿": ["赘婿", "入赘", "上门女婿"],
    "神医": ["医术", "神针", "脉象", "药方", "诊金"],
    # v1.0 补（GAP-596）：世情写实流（PH32–PH41）与「后悔」二标签原缺锚点词表 →
    #   一律记「不可核验」，自动 Agent 无法判定。锚点取自 D-HG-008 / D-HG-013 等 6 部
    #   worldly_drama 样本的高频可截图词（生活费 / 工资卡 / 账本 等）。
    "世情写实": ["过日子", "生活费", "工资卡", "菜钱", "记账", "账本", "月月", "攒"],
    "世情": ["过日子", "生活费", "工资卡", "菜钱", "记账", "账本", "月月", "攒"],
    "后悔": ["后悔", "早知道", "当初", "要是", "不该", "良心", "我错了"],
    # v1.0 补（GAP-635）：婆媳矛盾 / 中年逆袭 / 亲情 三个高频标签原缺锚点词表，
    #   实测生成侧一律落「不可核验」→ 无法交稿。锚点取自本司 139 部语料的高频可截图词。
    "婆媳矛盾": ["婆婆", "儿媳", "媳妇", "亲家母", "亲家", "婆家", "这屋朝南"],
    "中年逆袭": ["自己挣", "重新", "站起来", "轮到我", "翻身", "何老师", "挣的钱"],
    "亲情": ["一家人", "亲人", "亲妈", "亲儿子", "亲孙子", "亲闺女"],
}


def read_tags(path, tags_arg, card):
    tags = []
    if tags_arg:
        tags = [t.strip() for t in re.split(r"[,\uff0c]", tags_arg) if t.strip()]
    srcs = [p for p in ([card] if card else []) + [path] if p and os.path.exists(p)]
    for s in srcs:
        raw = io.open(s, encoding="utf-8-sig", errors="replace").read()
        for ln in raw.splitlines()[:60]:
            m = TAG_LINE.match(ln)
            if m:
                for t in re.split(r"[\u3001\uff0c,\u00b7/|]", m.group(1)):
                    t = t.strip()
                    if t and t not in tags:
                        tags.append(t)
    return tags


def load(path):
    raw = io.open(path, encoding="utf-8-sig", errors="replace").read()
    eps, cur = [], None
    for ln in raw.splitlines():
        s = ln.strip().strip("\u3000").strip()
        if not s:
            continue
        m = EP_RE.match(s)
        if m:
            n = zh2int(m.group(1))
            eps.append({"n": (n if n is not None else len(eps) + 1), "lines": []})
            cur = len(eps) - 1
            continue
        if cur is None:
            continue
        eps[cur]["lines"].append(s)
    return eps


def first_chars(eps, n=15):
    if not eps or not eps[0]["lines"]:
        return ""
    body = [x for x in eps[0]["lines"] if x and not x.startswith("人物")
            and not x.startswith("\u3010") and not SCENE_RE.match(x)]
    return "".join(body)[:n]


# v1.0：机制 / 结局类标签不要求在整段免费集里「可见」—— 按 CH43 只判免费段末集
# 依据：后悔流 / 打脸 / 马甲 / 重生这类标签在真实爆款里 EP1-10 也不「可见」，
#       它们是「承诺」，由免费段末镜预告；要求整段可见＝误杀真爆款。
MECH_TAGS = {"后悔流", "打脸", "马甲", "重生", "穿越", "逆袭", "复仇", "战神", "赘婿",
             "神医", "悬疑", "扮猪吃虎", "追妻火葬场", "萌宝逆袭"}

def scan(eps, tags, free):
    """v1.0 修：① 按**真实集号** <= free 判定（旧版按文件内第 N 个，分批稿必错）
              ② 无锚点词表的标签 → 标 `no_anchor`（不可核验），不再报 0 命中
              ③ 机制类标签（MECH_TAGS）只判免费段**末集**（对齐 CH43）"""
    out = []
    head15 = first_chars(eps, 15)
    in_free = [e for e in eps if e["n"] <= free]
    last_free = max([e["n"] for e in in_free], default=0)
    for t in tags:
        extra = DEFAULT_ANCHOR.get(t, [])
        anchors = [t] + extra
        mech = t in MECH_TAGS
        scope = [e for e in in_free if (not mech or e["n"] == last_free)]
        hits = []
        for e in scope:
            if e["n"] > free:
                continue
            txt = "\n".join(e["lines"])
            for a in anchors:
                if a in txt:
                    hits.append({"ep": e["n"], "anchor": a})
                    break
        out.append({"tag": t, "hits": hits, "count": len(hits),
                    "mechanism": mech, "scope": ("免费段末集 EP%d" % last_free) if mech else "免费段 EP1-%d" % free,
                    "no_anchor": (not extra and not hits),
                    "in_first_15": any(a in head15 for a in anchors)})
    return out


def selftest():
    sample = "\n".join(["第1集", "1-1：日 内 客厅", "人物：甲、乙",
                        "\u25b3乙把一张名片拍在桌上。", "甲：盛庭集团？", "乙：你以为她是谁。",
                        "第2集", "2-1：日 内 客厅", "甲：算了。"])
    p = os.path.join(os.environ.get("TEMP", "."), "_lb_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    eps = load(p)
    r = scan(eps, ["隐藏身份"], 10)
    assert r[0]["count"] >= 1, "标签命中失败"
    assert r[0]["in_first_15"], "前 15 字露头判定失败"
    os.remove(p)
    print("[selftest] OK  隐藏身份 命中=%d 前15字=有" % r[0]["count"])


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    card = None; tags_arg = None; free = 10
    if "--card" in args:
        i = args.index("--card"); card = args[i + 1]; del args[i:i + 2]
    if "--tags" in args:
        i = args.index("--tags"); tags_arg = args[i + 1]; del args[i:i + 2]
    if "--free" in args:
        i = args.index("--free"); free = int(args[i + 1]); del args[i:i + 2]
    if not args:
        raise SystemExit("用法：python scan_label.py <剧本文件> [--card 设定卡.md] [--tags 隐藏身份,后悔流] [--free 10] [--json] [--selftest]")
    path = args[0]
    tags = read_tags(path, tags_arg, card)
    if not tags:
        raise SystemExit("没有读到任何标签：请用 --tags 指定，或确认卷首有『题材类型：』行")
    eps = load(path)
    if not eps:
        raise SystemExit("没解析到任何集：确认文件里有『第N集』行")
    rows = scan(eps, tags, free)
    bad = [r for r in rows if r["count"] == 0 and not r.get("no_anchor")]
    noanc = [r for r in rows if r.get("no_anchor")]
    res = {"file": os.path.basename(path), "free": free, "tags": rows,
           "no_anchor": [r["tag"] for r in noanc],
           "verdict": "RED 红" if bad else ("YELLOW 黄（无锚点·不可核验）" if noanc else "GREEN 绿")}
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1)); return
    print("== scan_label ==", res["file"], "| 免费段 EP1-%d" % free, "| 标签", len(rows))
    for r in rows:
        if r.get("no_anchor"):
            detail = "**无锚点词表 → 记『不可核验』，须补 DEFAULT_ANCHOR**"
        else:
            detail = "\uff0c".join("EP%d(%s)" % (h["ep"], h["anchor"]) for h in r["hits"][:6]) or "**零提醒**"
        print("  %-10s 命中 %-3d 前15字露头 %-3s %s" % (r["tag"], r["count"], "是" if r["in_first_15"] else "否", detail))
    print("  判读：", res["verdict"])
    print("  注：CH44 要求每个标签在免费段内 >=1 次『可截图复述』级提醒；隐晦暗示只算伏笔。")
    if res["no_anchor"]:
        print("  ⚠ 无锚点标签（按『不可核验』处理，不得记『通过』）：" + "、".join(res["no_anchor"]))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
