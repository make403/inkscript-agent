# -*- coding: utf-8 -*-
# scan_text_consistency.py  ——  v1.0 新建 · 文字呈现自洽初筛器
# 服务硬红线：CH56 文字呈现自洽（治「屏幕上两个字：哥」）
# 用法：
#   python scan_text_consistency.py <剧本文件> [--json] [--selftest]
# 说明：本器只做「机器初筛」，凡报出项必须人工确认后在 表 19 登记裁定。
import io, os, re, sys, json

EP_RE = re.compile(r"^[#>*]{0,6}\s*第\s*([0-9一二三四五六七八九十百零两]{1,6})\s*集")
SCENE_RE = re.compile(r"^\d+\s*[-\u2013\u2014]\s*\d+\s*[\uff1a:]")

_ZH = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5,
       '六': 6, '七': 7, '八': 8, '九': 9}


def zh2int(t):
    t = (t or "").strip()
    if not t:
        return None
    if t.isdigit():
        return int(t)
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


# 载体词：出现这些词，才说明是「屏幕上写出来的内容」
CARRIER = ("屏幕", "手机", "来电", "显示", "字幕", "纸条", "便签", "短信", "微信",
           "名牌", "工牌", "通知", "告示", "贴", "账单", "借条", "合同", "名单",
           "通讯录", "标题", "弹窗", "对话框", "封皮", "病历", "化验单", "名片", "信封")

# 「N 个字：XX」
CNT_CHAR = re.compile(
    r"(?:只有|就)?\s*([0-9一二三四五六七八九十两]{1,3})\s*个字\s*[，,。：:\-—]*\s*(?:写着|写的是|写|显示|是|：|:)?\s*[：:]\s*(.+)")

# 「N 张 / 笔 / 份 / 条 …：A、B、C」
CNT_ITEM = re.compile(
    r"([0-9一二三四五六七八九十两]{1,3})\s*(张|笔|份|条|封|页|块|杯|瓶|行|句|串|沓|叠|摞)\s*"
    r"(?:字|短信|消息|名片|纸条|便签|账单|借条|合同|文件|单据|名单|卡|纸|凭证|发票|收据)?\s*"
    r"[：:]\s*(.+)")

_STRIP = "「」『』“”\"'‘’【】《》()（）[]［］ \u3000\t"


def _clean(s):
    return s.strip().strip(_STRIP)


def _head_token(s):
    """取冒号后第一个「呈现内容」——遇到标点或空白即止。"""
    s = s.strip()
    out = []
    for ch in s:
        if ch in "。，、；：！？,. ;:!?…—\u3000\t":
            break
        out.append(ch)
    return "".join(out).strip().strip(_STRIP)


def _count_items(s):
    s = s.strip().rstrip("。！？!?")
    for sep in ("、", "，", ",", "；", ";", "／", "/"):
        if sep in s:
            parts = [p for p in s.split(sep) if p.strip()]
            if len(parts) > 1:
                return len(parts)
    return 1


def scan_line(s):
    """返回本行的不自洽记录列表。"""
    hits = []
    if not any(c in s for c in CARRIER):
        return hits
    m = CNT_CHAR.search(s)
    if m:
        want = zh2int(m.group(1))
        got_text = _head_token(m.group(2))
        got = len(got_text)
        if want is not None and got_text and want != got:
            hits.append({"kind": "字符数", "want": want, "got": got,
                         "content": got_text, "line": s})
    m = CNT_ITEM.search(s)
    if m:
        want = zh2int(m.group(1))
        got = _count_items(_head_token(m.group(2)) or m.group(2))
        got_text = _head_token(m.group(2))
        if want is not None and got_text and want != got:
            hits.append({"kind": "项目数（" + m.group(2) + "）", "want": want, "got": got,
                         "content": got_text, "line": s})
    return hits


def parse(path):
    raw = io.open(path, encoding="utf-8-sig", errors="replace").read()
    eps, cur, order = {}, None, []
    for ln in raw.splitlines():
        s = ln.strip().strip("\u3000").strip()
        if not s:
            continue
        m = EP_RE.match(s)
        if m:
            n = zh2int(m.group(1))
            key = str(n if n is not None else len(order) + 1)
            while key in eps:
                key = str(int(key) + 1)
            eps[key] = {"n": int(key), "lines": []}
            order.append(key)
            cur = key
            continue
        if cur is None:
            continue
        eps[cur]["lines"].append(s)
    return eps, order


def find_issues(eps, order):
    out = []
    for k in order:
        for s in eps[k]["lines"]:
            for h in scan_line(s):
                h["ep"] = eps[k]["n"]
                out.append(h)
    return out


def selftest():
    import tempfile
    body = "\n".join([
        "第1集",
        "1-1：夜 内 出租屋",
        "人物：林知夏",
        "△林知夏手机震了一下，屏幕上两个字：哥。她指尖停了一下。",
        "1-2：夜 内 医院",
        "人物：林知夏、护士",
        "△屏幕上两个字：陈屹。",
        "△护士掏出两张卡：工资卡、医保卡。",
    ])
    fd, p = tempfile.mkstemp(suffix=".md"); os.close(fd)
    io.open(p, "w", encoding="utf-8").write(body)
    eps, order = parse(p)
    issues = find_issues(eps, order)
    os.remove(p)
    assert len(issues) == 1, "应只有 1 条不自洽，实得 %d" % len(issues)
    assert issues[0]["content"] == "哥" and issues[0]["want"] == 2 and issues[0]["got"] == 1
    ok = scan_line("△屏幕上两个字：陈屹。")
    assert not ok, "两个字：陈屹 应通过"
    ok2 = scan_line("△护士掏出两张卡：工资卡、医保卡。")
    assert not ok2, "两张卡两项 应通过"
    print("[selftest] OK  抓到 1 条「两个字：哥」，正确放行「两个字：陈屹」与「两张卡：A、B」")


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        selftest(); return
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if not args:
        raise SystemExit("用法：python scan_text_consistency.py <剧本文件> [--json] [--selftest]")
    path = args[0]
    eps, order = parse(path)
    if not eps:
        raise SystemExit("没解析到任何集：确认文件里有『第N集』行")
    issues = find_issues(eps, order)
    res = {"file": os.path.basename(path), "episodes": len(eps),
           "issues": issues, "count": len(issues),
           "verdict": "RED 红" if issues else "GREEN 绿"}
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=1)); return
    print("== scan_text_consistency ==", res["file"], "| 集数", res["episodes"])
    print("[CH56] 文字呈现不自洽：", res["count"], "条（应为 0）")
    for x in issues:
        print("    EP%-3s %s：写「%s」实际 %s（%s）" % (x["ep"], x["kind"], x["want"], x["got"], x["content"]))
        print("         %s" % x["line"])
    print("  判读：", res["verdict"])
    print("  注：本器只做初筛；报出项必须人工确认后在 表 19 登记裁定。")


if __name__ == "__main__":
    main()