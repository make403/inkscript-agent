# -*- coding: utf-8 -*-
# build_voice_corpus.py  ——  v1.0 新建 · 台词原文语料抽取管线
#   v1.0（解析缺陷批 · GAP-648 ~ GAP-651）：
#     ① 新增 strip_front_matter() —— 剥掉卷首（剧本信息 / 故事梗概 / 人物设定 / 分集梗概块）。
#        旧版 SKIP_HEAD 只有 15 条**前缀**黑名单、且只管行首，管不住「卷首也写『第N集』」的源文 →
#        整卷卷首被当正文解析（D-HG-111 因此集数 40→80，并产生 39 条 who=结尾钩子 的假台词）。
#     ② 新增元数据行拦截（人物 / 主要人物 / 人 / 时 / 景 / 说明 / 结尾钩子 …）→ 不入台词层。
#     ③ 「第N集完」「第N集《集名》」不再当集头；重复集头改为并入同集（不再使集数翻倍）。
#     ④ read_text() 的 .docx 分支加 stdlib 兜底（不再硬依赖 python-docx）。
# 对应 modules/story-structure.md 的 D2.7
# 输入：投喂源文件（.txt / .docx / .pdf）；输出：
#   corpus/scripts/<drama_id>.json         台词原文层
#   corpus/voice-profiles/<drama_id>.json  语感指纹层
# 用法：
#   python build_voice_corpus.py --manifest manifest.json --out <skill或暂存目录> [--limit N] [--json]
#   python build_voice_corpus.py --selftest
# 纪律：源文件只读不写；corpus/scripts 属内部学习素材，不得出现在交付物正文中。
import io, os, re, sys, json, collections

# v1.0（GAP-607 收口）：V06 / V07 与 tools/scan_voice.py 共用「同一口径 + 同一词表」。
#   旧版此处内置的 PARTICLES / ORAL / INTERJ 是 v1.0 遗留的硬编码副本 —— 漏掉最高频的「了」
#   与整组 oral_weak，导致 corpus/voice-profiles 的 particle_density / oral_density
#   与 scan_voice.py 的 V06 / V07 不可比（实测同剧可差 2 倍 / 3 倍）。
#   唯一词表 = references/voice-lexicon.md §〇（运行时只读）。
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import scan_voice as _SV

_LEX = _SV.load_lexicon(_SV.DEFAULT_LEX)
LEX_PARTICLE = [c for w in _LEX.get("particle", []) for c in w]
LEX_INTERJ = _LEX.get("interjection", [])
LEX_ORAL = _LEX.get("oral_strong", []) + _LEX.get("oral_weak", [])

EP_RE = re.compile(r"^\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集\s*(.*)$")
SCENE_RE = re.compile(r"^\s*(\d{1,3})\s*[-\u2013\u2014]\s*(\d{1,2})\s*(.*)$")
SCENE_ALT = re.compile(r"^\s*【?\s*场景\s*(\d{1,3})\s*[】\uff1a:](.*)$")
SCENE_NUM = re.compile(r"^\s*场景\s*(\d{1,3})\s*[、.．:：]\s*(.*)$")
SCENE_BARE = re.compile(r"^\s*(\d{1,3})\s*[、.．]\s*(.*)$")
DASH_RE = re.compile(r"^\s*(\d{1,3})\s*[-\u2013\u2014]\s*\d{1,2}")
CHARS_RE = re.compile(r"^\s*(?:人物|主要人物|出场人物|人物表|角色表|角色|人)\s*[\uff1a:]\s*(.+)$")
DIA_RE = re.compile(r"^(?P<who>[^\u25b3\u25b2\u3010\uff08(]{1,12}?)(?:[\uff08(](?P<cue>[^\uff09)]{0,12})[\uff09)])?[\uff1a:](?P<text>.+)$")
ACTION_MARKS = ("\u25b3", "\u25b2")
SKIP_HEAD = ("剧本信息", "故事大纲", "人物设定", "剧情简介", "主题", "对标剧", "参考图片",
             "发型方案", "服饰", "标志物", "外观", "身份", "每集预估", "主要场景", "总集数", "免费集数")
# --- v1.0 新增（解析缺陷批）--------------------------------------------------
# 元数据字段行：`时：夜雨` / `景：杜公馆` / `人物：A、B` / `说明：…` / `结尾钩子：…`
#   旧版一律落进 DIA_RE → who = 时 / 景 / 说明 / 结尾钩子（假说话人 + 假台词）。
META_FIELD = re.compile(
    r"^\s*(人物|主要人物|出场人物|人物表|角色表|角色|人|时间|地点|场景|时|景"
    r"|说明|备注说明|备注|结尾钩子|钩子|集名|剧情|故事|分集大纲|大纲|原稿没有)\s*[\uff1a:]\s*(.*)$")
META_AS_CHARS = ("人物", "主要人物", "出场人物", "人物表", "角色表", "角色", "人")
# 集头残留：`第一集完` / `第7集（卡点）` / `第1集《情敌上门》`
EP_TAIL_BAD = re.compile(r"^\s*(完|完毕|结束|剧终|全剧终|终|完本)\s*$")
# v1.0：缺「第」的集头（`十五集：` / `五十一集：`）—— D-HG-017 有 23 条这种写法，
#   旧版 EP_RE 要求「第」→ 这 23 集被整段丢掉（100 集只解析出 75 集）。
EP_RE2 = re.compile(r"^\s*([0-9\u4e00-\u9fff]{1,6})\s*集\s*[\uff1a:]?\s*$")
EP_TAIL_TITLE = re.compile(r"^\s*[《【]")
# 正文锚点：`1-1 场地 日 外`
BODY_SCENE = re.compile(r"^\s*\d{1,3}\s*[-\u2013\u2014]\s*\d{1,2}(?:\D|$)")
# v1.0：场头「N-M：日 外 场地」形态。旧版靠 `not DIA_RE.match(s)` 挡误判，
#   结果把带冒号的场头整批当成台词（who = 1-1 / 2-3 …）—— 实测 70 部中招、单部最多 337 条。
SCENE_TAIL_CHARS = ("\u65e5", "\u591c", "\u5185", "\u5916", "\u6668", "\u660f")


FM_MARK = re.compile(r"^[\uff08(]?\s*(?:[一二三四五六七八九十]+\s*[、.．]\s*)?(?:剧本)?正文\s*[\uff09)]?\s*$")


def _valid_ep_header(s):
    """v1.0：集头行判定 → 返回 (集号串, 残留串) 或 None。

    排除：`第N集完`（每集末尾的结束标记）与卷首 `第N集《集名》`（分集梗概）；
    兼容：缺「第」的 `十五集：`（EP_RE2）。
    """
    m = EP_RE.match(s)
    if m and len(s) <= 14:
        tail = m.group(2) or ""
        if EP_TAIL_BAD.match(tail) or EP_TAIL_TITLE.match(tail):
            return None
        return (m.group(1), tail)
    m = EP_RE2.match(s)
    if m:
        return (m.group(1), "")
    return None


def _is_scene_head(s):
    """v1.0：场头判定。

    覆盖 4 种真实写法：
      `1-1 青石村井台边 日 外` / `1-1：日 外 小区门口` / `场景1：广场，雨夜。` / 裸 `1-1`
    旧版用 `not DIA_RE.match(s)` 挡误判 → `1-1：日 外 X` 整批被当台词。
    """
    for rx, explicit in ((SCENE_RE, False), (SCENE_ALT, True), (SCENE_NUM, True), (SCENE_BARE, False)):
        m = rx.match(s)
        if not m:
            continue
        rest = (m.group(m.re.groups) or "").strip().lstrip("\uff1a:").strip()
        if rest == "":
            return True
        # 「场景N：」前缀本身即强信号 → 短残句直接认；纯「N-M」前缀要再看向日/夜/内/外
        if explicit and len(rest) <= 60:
            return True
        if len(rest) <= 24 and any(c in rest for c in SCENE_TAIL_CHARS):
            return True
    return False


def _body_like_after(lines, j, look=6):
    """v1.0：判断第 j 行集头之后是否像「正文」（而非卷首分集梗概的散文）。"""
    seen = 0
    dia = 0
    for k in range(j + 1, len(lines)):
        s = lines[k].strip()
        if not s:
            continue
        if s.startswith(ACTION_MARKS) or s.startswith("\u3010"):
            return True
        if CHARS_RE.match(s) or META_FIELD.match(s):
            return True
        if SCENE_RE.match(s) or SCENE_ALT.match(s) or SCENE_NUM.match(s) or BODY_SCENE.match(s):
            return True
        if re.match(r"^\s*\S{0,16}\s*(?:日|夜)\s*(?:内|外)\s*(?:\S.*)?$", s):
            return True
        if DIA_RE.match(s) and len((DIA_RE.match(s).group("who") or "").strip()) <= 6:
            dia += 1
            if dia >= 2:
                return True
        seen += 1
        if seen >= look:
            break
    return False


def strip_front_matter(lines):
    """v1.0：剥离卷首块（剧本信息 / 故事梗概 / 人物设定 / 分集梗概）。

    旧版只靠 15 条 SKIP_HEAD 前缀黑名单 + 「集头必须 ≤14 字」，对「卷首也按『第N集』列梗概」
    的源文完全失效 —— 卷首 40 条梗概被解析成 40 集，正文 40 集再接一遍 → 集数翻倍
    （D-HG-111：40 集被解析成 80 集，并产生 39 条 who=结尾钩子 的假台词）。
    本函数以「正文式集头」为锚：卷首那种「集头 + 每集一句散文梗概」不算正文。
    """
    for i, l in enumerate(lines[:600]):
        if FM_MARK.match(l.strip()):
            for j in range(i + 1, min(i + 120, len(lines))):
                if _valid_ep_header(lines[j].strip()):
                    return lines[j:]
            return lines[i + 1:]
    first = None
    for i, l in enumerate(lines):
        if _valid_ep_header(l.strip()):
            if first is None:
                first = i
            if _body_like_after(lines, i):
                return lines[i:] if i > 0 and first != i else lines
    return lines


ZH = {'零':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}

def zh2int(t):
    t = t.strip()
    if t.isdigit():
        return int(t)
    if t in ZH:
        return ZH[t]
    m = re.match(r"^十([一二三四五六七八九])?$", t)
    if m:
        return 10 + (ZH.get(m.group(1), 0) if m.group(1) else 0)
    m = re.match(r"^([一二三四五六七八九])十([一二三四五六七八九])?$", t)
    if m:
        return ZH[m.group(1)] * 10 + (ZH.get(m.group(2), 0) if m.group(2) else 0)
    return None

def read_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".txt":
        return io.open(path, encoding="utf-8-sig", errors="replace").read()
    if ext == ".docx":
        try:
            import docx
            return "\n".join(p.text for p in docx.Document(path).paragraphs)
        except ImportError:
            return _docx_stdlib(path)
    if ext == ".pdf":
        try:
            import pdfplumber
        except ImportError:
            raise RuntimeError("unsupported_format: .pdf（未装 pdfplumber · 请先取同名 .clean.txt 或转 .docx）")
        out = []
        with pdfplumber.open(path) as pdf:
            for pg in pdf.pages:
                out.append(pg.extract_text() or "")
        return "\n".join(out)
    if ext == ".doc":
        # v1.0 兜底：word97 二进制里文本多为 UTF-16LE 或 GBK，取汉字更多的那个
        b = io.open(path, "rb").read()
        best = ""
        for enc in ("utf-16-le", "gbk", "cp936", "utf-8"):
            try:
                s = b.decode(enc, errors="ignore")
            except Exception:
                continue
            runs = re.findall(r"[\u4e00-\u9fff\uff0c\u3002\uff1a\u201c\u201d\uff01\uff1f0-9A-Za-z]{4,}", s)
            txt = "\n".join(runs)
            if len(txt) > len(best):
                best = txt
        if len(best) < 2000:
            raise RuntimeError("unsupported_format: .doc（二进制兜底抽取不足 · 需先转 .docx）")
        return best
    raise RuntimeError("unsupported_format: " + ext)

def _docx_stdlib(path):
    """v1.0 兜底：不装 python-docx 也能读 .docx（zip 里的 word/document.xml）。"""
    import zipfile
    out = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.startswith("word/document") and n.endswith(".xml")]
        for n in names:
            xml = z.read(n).decode("utf-8", "replace")
            xml = re.sub(r"<w:br\b[^>]*/?>", "\n", xml)
            xml = re.sub(r"<w:tab\b[^>]*/?>", " ", xml)
            xml = xml.replace("</w:p>", "</w:p>\n")
            xml = re.sub(r"<[^>]+>", "", xml)
            xml = (xml.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                      .replace("&quot;", '"').replace("&apos;", "'"))
            out.extend(s.strip() for s in xml.split("\n"))
    return "\n".join(out)

def normalize_ep_headers(raw):
    """v1.0 兜底：源文件没有『第N集』时，按『裸数字行』或『N-M 场头』合成集头。"""
    lines = raw.splitlines()
    epcnt = sum(1 for l in lines if _valid_ep_header(l.strip()))
    if epcnt >= 2:
        return lines
    if sum(1 for l in lines if re.fullmatch(r"\s*\d{1,3}\s*", l)) >= 3:
        return ["第%s集" % l.strip() if re.fullmatch(r"\s*\d{1,3}\s*", l) else l for l in lines]
    if sum(1 for l in lines if DASH_RE.match(l)) >= 3:
        out, cur = [], None
        for l in lines:
            m = DASH_RE.match(l)
            if m and m.group(1) != cur:
                cur = m.group(1)
                out.append("第%s集" % cur)
            out.append(l)
        return out
    return lines


def parse(raw):
    lines = strip_front_matter(raw.splitlines())
    raw = "\n".join(normalize_ep_headers("\n".join(lines)))
    eps, scenes, cur_ep, cur_sc, order = [], [], None, None, []
    classified = 0
    total_lines = 0
    for ln in raw.splitlines():
        s = ln.replace("\u3000", " ").strip()
        if not s:
            continue
        if s.startswith("#") or s.startswith(">") or s.startswith("|"):
            total_lines += 1
            continue
        h = _valid_ep_header(s)
        if h:
            v = zh2int(h[0])
            key = v if v is not None else (len(eps) + 1)
            if key in order:
                # v1.0：重复集头（源文里同一集号写两遍）→ 并入同集，不再新建一集
                scenes = next(e["scenes"] for e in eps if e["ep"] == key)
                cur_sc = None
                classified += 1
                total_lines += 1
                continue
            eps.append({"ep": key, "scenes": []})
            scenes = eps[-1]["scenes"]
            cur_sc = None
            order.append(key)
            classified += 1
            total_lines += 1
            continue
        if s.startswith(SKIP_HEAD):
            total_lines += 1
            continue
        if not eps:
            total_lines += 1
            continue
        total_lines += 1
        if _is_scene_head(s) and len(s) <= 60:
            cur_sc = {"head": s, "chars": [], "lines": []}
            scenes.append(cur_sc)
            classified += 1
            continue
        if cur_sc is None:
            cur_sc = {"head": "", "chars": [], "lines": []}
            scenes.append(cur_sc)
        m = META_FIELD.match(s)
        if m:
            # v1.0：场次头字段 / 说明行 / 结尾钩子行 —— 不入台词层
            if m.group(1) in META_AS_CHARS:
                cur_sc["chars"] = [x.strip() for x in re.split(r"[\u3001\uff0c,\u00b7/|]", m.group(2)) if x.strip()]
            else:
                cur_sc.setdefault("meta", []).append(s)
            classified += 1
            continue
        m = CHARS_RE.match(s)
        if m:
            cur_sc["chars"] = [x.strip() for x in re.split(r"[\u3001\uff0c,\u00b7/|]", m.group(1)) if x.strip()]
            classified += 1
            continue
        if s.startswith(ACTION_MARKS) or s.startswith("\u3010"):
            cur_sc["lines"].append({"type": "action", "text": s.lstrip("\u25b3\u25b2").strip()})
            classified += 1
            continue
        m = DIA_RE.match(s)
        if m and m.group("text").strip():
            who = m.group("who").strip()
            typ = "vo" if re.search(r"vo\s*$", who, re.I) else "dialogue"
            who = re.sub(r"\s*vo\s*$", "", who, flags=re.I).strip()
            cur_sc["lines"].append({"type": typ, "who": who, "cue": (m.group("cue") or "").strip(),
                                    "text": m.group("text").strip()})
            classified += 1
            continue
        cur_sc["lines"].append({"type": "action", "text": s})
        classified += 1
    coverage = classified / total_lines if total_lines else 0.0
    return eps, coverage

# ⚠ 旧内置词表 PARTICLES / INTERJ / ORAL 已作废（v1.0 · GAP-607）——
#   一律改用文件头加载的 voice-lexicon.md 词表（LEX_PARTICLE / LEX_INTERJ / LEX_ORAL）。
CJK = re.compile(r"^[\u4e00-\u9fff]+$")

def role_metrics(lines):
    dia = [d["text"] for d in lines if d["type"] in ("dialogue", "vo")]
    lens = [len(re.sub(r"[^\u4e00-\u9fff]", "", d)) for d in dia]
    n = len(dia) or 1
    txt = "".join(dia)
    cnt = collections.Counter()
    for i in range(len(txt) - 1):
        g = txt[i:i + 2]
        if CJK.match(g):
            cnt[g] += 1
    tics = [g for g, c in cnt.most_common(6) if c >= 3][:2]
    samples = sorted([d for d in dia if len(d) >= 8], key=lambda s: (-("？" in s or "！" in s), -len(s)))[:8]
    return {
        "lines": len(dia),
        "avg_len": round(sum(lens) / len(lens), 1) if lens else 0.0,
        "short_le15": round(100.0 * sum(1 for L in lens if L <= 15) / n, 1),
        "long_ge21": round(100.0 * sum(1 for L in lens if L >= 21) / n, 1),
        "q_ratio": round(100.0 * sum(1 for d in dia if "？" in d or "?" in d) / n, 1),
        "excl_ratio": round(100.0 * sum(1 for d in dia if "！" in d or "!" in d) / n, 1),
        # 口径与 scan_voice.py 的 V06 / V07 完全一致（v1.0 · GAP-607）
        "particle_density": round((sum(_SV.clause_final_particles(d, LEX_PARTICLE) for d in dia)
                                    + sum(_SV.count_any(d, LEX_INTERJ) for d in dia)) / n, 2),
        "oral_density": round(sum(_SV.count_any(d, LEX_ORAL) for d in dia) / n, 2),
        "tics": tics,
        "samples": samples,
    }

def build(drama_id, title, path, expected_eps=None):
    raw = read_text(path)
    eps, coverage = parse(raw)
    all_lines = [l for e in eps for sc in e["scenes"] for l in sc["lines"]]
    by_role = collections.defaultdict(list)
    for l in all_lines:
        if l["type"] in ("dialogue", "vo"):
            by_role[l["who"]].append(l)
    prof = {
        "drama_id": drama_id, "title": title, "source_path": os.path.basename(path),
        "episodes": len(eps), "coverage": round(coverage, 3),
        # v1.0：语料层自证质量位。expected_eps 来自剧卡（cards/<id>.json 的 episodes_total）；
        # 解析集数 < 60% 期望值 → data_quality=degraded（源文归属错 / 源为大纲稿 / 抽取出错），
        # 消费侧（voice-craft 等）可据此排除，不再把大纲散文当台词语料。
        "expected_eps": expected_eps,
        "data_quality": ("unknown" if not expected_eps else
                         ("ok" if len(eps) >= 0.6 * expected_eps else "degraded")),
        "overall": role_metrics(all_lines),
        "by_role": {k: role_metrics(v) for k, v in
                    sorted(by_role.items(), key=lambda kv: -len(kv[1]))[:12]},
    }
    script = {
        "drama_id": drama_id, "title": title, "source_path": os.path.basename(path),
        "episodes": len(eps),
        "body": [{"ep": e["ep"], "scenes": [
            {"head": sc["head"], "chars": sc["chars"], "lines": sc["lines"]} for sc in e["scenes"]]}
            for e in eps],
    }
    return script, prof, coverage

def selftest():
    sample = "\n".join([
        "一、剧本信息", "总集数：2集", "",
        "四、剧本正文", "第1集", "",
        "1-1 神树林 日 外", "人物：小宝", "\u25b3金色葫芦在枝头闪光。",
        "小宝（喜悦）：妈妈，福宝来找你啦！", "林月：别乱跑。",
        "1-2 村口 日 外", "人物：林月、小宝", "\u25b3林月抱起小宝。", "小宝：妈妈！",
        "第2集", "2-1 院里 日 内", "人物：林月", "林月：吃饭了。",
    ])
    p = os.path.join(os.environ.get("TEMP", "."), "_bv_selftest.txt")
    io.open(p, "w", encoding="utf-8", newline="\n").write(sample)
    script, prof, cov = build("D-TEST", "测试剧", p)
    assert script["episodes"] == 2, "集数解析失败: %d" % script["episodes"]
    assert cov >= 0.6, "覆盖率过低: %.2f" % cov
    assert prof["by_role"]["小宝"]["lines"] == 2, "角色台词统计失败: %r" % prof["by_role"]
    assert prof["by_role"]["小宝"]["tics"] is not None
    os.remove(p)
    print("[selftest] OK  集数=2 覆盖率=%.2f 角色=%s" % (cov, ",".join(prof["by_role"].keys())))

def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return
    man = out = cards = None; limit = 0; as_json = False
    i = 0
    while i < len(args):
        if args[i] == "--manifest": man = args[i + 1]; i += 2
        elif args[i] == "--out": out = args[i + 1]; i += 2
        elif args[i] == "--cards": cards = args[i + 1]; i += 2
        elif args[i] == "--limit": limit = int(args[i + 1]); i += 2
        elif args[i] == "--json": as_json = True; i += 1
        else: raise SystemExit("未知参数：" + args[i])
    if not man or not out:
        raise SystemExit("用法：python build_voice_corpus.py --manifest manifest.json --out <目录> [--limit N] [--json]")
    items = json.load(io.open(man, encoding="utf-8"))
    if limit:
        items = dict(list(items.items())[:limit])
    os.makedirs(os.path.join(out, "corpus", "scripts"), exist_ok=True)
    os.makedirs(os.path.join(out, "corpus", "voice-profiles"), exist_ok=True)
    report = []
    for did, info in items.items():
        path = info["path"] if isinstance(info, dict) else info
        title = info.get("title", "") if isinstance(info, dict) else ""
        st = {"drama_id": did, "source": os.path.basename(path)}
        try:
            if not os.path.exists(path):
                st["status"] = "missing"; report.append(st); continue
            exp = None
            if cards:
                cp = os.path.join(cards, did + ".json")
                if os.path.exists(cp):
                    exp = json.load(io.open(cp, encoding="utf-8")).get("episodes_total") or None
            script, prof, cov = build(did, title, path, exp)
            st["episodes"] = script["episodes"]
            st["coverage"] = round(cov, 3)
            st["expected_eps"] = exp
            st["data_quality"] = prof["data_quality"]
            if cov < 0.6 or script["episodes"] < 2:
                st["status"] = "partial"
            elif prof["data_quality"] == "degraded":
                st["status"] = "degraded"
            else:
                st["status"] = "ok"
            io.open(os.path.join(out, "corpus", "scripts", did + ".json"), "w",
                    encoding="utf-8", newline="\n").write(json.dumps(script, ensure_ascii=False))
            io.open(os.path.join(out, "corpus", "voice-profiles", did + ".json"), "w",
                    encoding="utf-8", newline="\n").write(json.dumps(prof, ensure_ascii=False))
        except Exception as ex:
            st["status"] = "error"; st["error"] = str(ex)[:120]
        report.append(st)
    ok = sum(1 for r in report if r.get("status") == "ok")
    print("== build_voice_corpus == 处理 %d 部 | ok %d | partial %d | degraded %d | other %d" %
          (len(report), ok,
           sum(1 for r in report if r.get("status") == "partial"),
           sum(1 for r in report if r.get("status") == "degraded"),
           sum(1 for r in report if r.get("status") not in ("ok", "partial", "degraded"))))
    for r in report:
        print("  %-12s %-9s eps=%-4s cov=%s %s" % (r["drama_id"], r.get("status"), r.get("episodes", "-"),
                                                   r.get("coverage", "-"), r.get("error", "")))
    io.open(os.path.join(out, "corpus", "_voice_build_report.json"), "w",
            encoding="utf-8", newline="\n").write(json.dumps(report, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
