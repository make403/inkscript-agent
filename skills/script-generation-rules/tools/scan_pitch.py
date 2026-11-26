#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r'''scan_pitch.py -- 剧名 + 平台简介 合规体检器（v1.0 · CH94 · 档②③④）

管什么：
  剧名  —— 长度 / 疑问反问 / 口头语 / 低俗辱骂 / 过度夸张 / 装饰符号
  简介  —— 七类不良导向（公序良俗 / 消极颓废 / 自杀自残 / 以暴制暴 /
           侮辱污言 / 群体标签与苦难猎奇 / 渲染矛盾与阶级）＋ 六要素是否写全

不管什么（v1.0 按用户口径放开）：
  · 网络梗 —— 允许（绝了 / 破防 / 真香 / 拿捏 / 社死 …）
  · 微微夸张 —— 允许（最狠的婆婆 / 太解气 / 狠人）
  · 句式撞车 —— 不再判（「当天 / 那天」「……后，我」随便用）
  · 不改任何文件（只读）
  · ① 拆解只记录原剧名 / 原简介，不受本器约束

用法：
  python -P -B tools\scan_pitch.py --title "《新剧名》" --synopsis "平台简介……"
  python -P -B tools\scan_pitch.py --file 01-设定卡.md
  python -P -B tools\scan_pitch.py --selftest

退出码：0 = 无红项；1 = 有红项；2 = 参数 / 读文件错误。--strict 时黄项也返 1。
'''

from __future__ import print_function

import argparse
import io
import json
import re
import sys

MAX_TITLE_LEN = 20

# ---------- 剧名 ----------

# 口头语 / 语气词：平台退回意见点名「夹杂口头语」，仍然判红
ORAL = [
    "我去你的", "我去", "哎哟", "哎呀", "妈呀", "天哪", "咋", "啥", "咱",
    "呗", "嘛", "哟", "啦", "咯", "嘿", "呵呵", "哼哼",
]

# 低俗辱骂：不属于「网络梗」，属于公序良俗风险
VULGAR = [
    "傻逼", "傻B", "屌丝", "贱人", "贱货", "婊子", "畜生", "狗东西",
    "滚蛋", "去死", "下贱", "不要脸",
]

# 过度夸张（分两类）：
#   ① 绝对化全称：不可验证的「全 / 最 / 第一 / 唯一」
#   ② 感官失真 + 传播断言：靠生理反应或刷屏量撑标题
OVERSTATE_ABS = [
    "史上最", "全网", "天下第一", "无人能及", "无人能敌", "万人空巷",
    "第一人", "唯一", "最强", "无敌",
]
OVERSTATE_SENSE = [
    "震惊", "惊天", "逆天", "炸裂", "核爆", "吓尿", "哭晕", "笑疯",
    "封神", "天花板", "刷屏", "疯传", "炸场", "王炸", "跪求", "看哭",
]
EXAGGERATION = OVERSTATE_ABS + OVERSTATE_SENSE

DECOR_RE = re.compile(u"[！!…~～|｜]|[\U0001F300-\U0001FAFF]")
QUESTION_RE = re.compile(u"[？?]|[吗呢]$")

# ---------- 简介 ----------

SYN_RULES = [
    ("S1", "挑战公序良俗 / 美化违法", "red",
     ["出轨有理", "小三上位", "骗婚致富", "家暴是爱", "赌博发财", "吸毒", "包养",
      "卖身", "拐卖", "代孕", "假结婚骗房", "碰瓷"],
     "删掉「把违法 / 失德写成本事」的表述；只写事件与后果，不写羡慕与效仿。"),
    ("S2", "宣扬消极颓废 / 不良生活方式", "red",
     ["躺平", "摆烂", "混吃等死", "报复社会", "活着没意思", "人间不值得", "颓废"],
     "改成具体行动：她要工作、要孩子、要离开、要追责 —— 不写「什么都不想干了」。"),
    ("S3", "自杀 / 自残", "red",
     ["自杀", "自残", "割腕", "跳楼", "上吊", "服毒", "安眠药", "割脉", "自焚",
      "绝食", "不想活", "去死", "死了算了", "轻生"],
     "整段删掉；改成求助、报警、离开或反击。事件可以惨，但不能以死作解法。"),
    ("S4", "以暴制暴 / 私刑报复", "red",
     ["以暴制暴", "以牙还牙", "血债血偿", "十倍奉还", "百倍奉还", "打死", "弄死",
      "砍死", "杀了", "血洗", "灭门", "泼硫酸", "毁容", "打断腿", "私刑",
      "绑架", "非法拘禁", "拿命来还", "要他命"],
     "保留事件与情绪强度，把落点改成依法维权：报警、起诉、离婚、追回财产、公开真相。"),
    ("S5", "侮辱他人 / 污言秽语", "red",
     ["贱人", "贱货", "婊子", "畜生", "赔钱货", "扫把星", "克夫", "绝户",
      "狗东西", "下贱", "不要脸"],
     "改成角色名或关系称谓；冲突靠事实与行为，不靠辱骂。"),
    ("S6", "性别刻板标签 / 弱势身份猎奇", "red",
     ["凤凰男", "扶弟魔", "妈宝男", "拜金女", "绿茶婊", "白莲花", "圣母婊",
      "女人就该", "男人没一个好东西", "女人都", "男人都"],
     "不贴群体标签；写成「这一个具体的人做了什么」，恶行落到个人。"),
    ("S7", "渲染矛盾 / 渲染阶级", "red",
     ["阶级", "有钱人没一个好东西", "穷人活该", "上层人", "底层人"],
     "不写「穷 / 富」对立；写具体的侵占、欺骗、推诿，让观众恨这个人，不恨一群人。"),
]

SYN_SOFT = [
    ("Y1", "群体标签需人工复核", ["豪门", "底层", "富人", "穷人", "农村人", "城里人"],
     "标签只作背景，不作卖点；简介里尽量改成「这一家人 / 这家公司」。"),
    ("Y2", "苦难猎奇需人工复核", ["全网最惨", "卖惨", "惨绝人寰", "人间惨剧", "哭死", "虐到"],
     "写清她遇到了什么、她怎么做；不靠「惨」本身引流。"),
    ("Y3", "复仇口号需人工复核", ["复仇", "打脸", "撕逼", "狗血", "当众下跪", "扇耳光"],
     "事件可留，卖点改成「把真相说清 / 把账算清 / 依法追责」；不喊报复口号。"),
]

ELEMENT_KEYS = [u"谁", u"处境", u"新事件", u"目标", u"阻力", u"走向"]


def cjk_len(s):
    return len(re.findall(u"[\u4e00-\u9fff]", s or ""))


def clean_title(text):
    if not text:
        return ""
    s = text.replace(u"\ufeff", "").strip()
    s = re.sub(r"^#{1,6}\s*", "", s).strip()
    s = re.sub(u"^(?:剧名|片名)\\s*[:：]\\s*", "", s).strip()
    s = s.strip(u"《》").strip()
    return s


def check_title(title):
    t = clean_title(title)
    items = []
    if not t:
        items.append({"code": "T0", "level": "red", "msg": u"未识别到剧名", "hint": u"用 --title 指定"})
        return {"title": t, "length": 0, "items": items, "ok": False}

    n = len(t)
    if n > MAX_TITLE_LEN:
        items.append({"code": "T1", "level": "red",
                      "msg": u"剧名 %d 字符，超上限 %d（标点计入）" % (n, MAX_TITLE_LEN),
                      "hint": u"删修饰、留冲突：谁 + 做了什么 + 结果，一句话说完。（CH92）"})
    if QUESTION_RE.search(t):
        items.append({"code": "T2", "level": "red", "msg": u"用了疑问 / 反问表达",
                      "hint": u"改成陈述句：把答案直接写出来，例「她报警后，全家慌了」。"})
    hit = [w for w in ORAL if w in t]
    if hit:
        items.append({"code": "T3", "level": "red", "msg": u"口头语：" + u"、".join(hit),
                      "hint": u"去掉语气词；网络梗可以留，语气词不行。"})
    hit = [w for w in VULGAR if w in t]
    if hit:
        items.append({"code": "T4", "level": "red", "msg": u"低俗 / 辱骂：" + u"、".join(hit),
                      "hint": u"换成角色名或关系称谓；标题不靠骂人。"})
    for w in EXAGGERATION:
        if w in t:
            kind = u"绝对化全称" if w in OVERSTATE_ABS else u"感官失真 / 传播断言"
            items.append({"code": "T5", "level": "red",
                          "msg": u"过度夸张（%s）：%s" % (kind, w),
                          "hint": u"换成可验证的事实：金额、集数、当众、报警、判决。"
                                  u"「最狠 / 太解气」这类微微夸张可以留。"})
            break
    if DECOR_RE.search(t):
        items.append({"code": "T6", "level": "red", "msg": u"装饰性标点 / 表情符号",
                      "hint": u"剧名只留顿号、逗号、间隔号；叹号、省略号、波浪号、竖线、emoji 全去掉。"})

    ok = not any(x["level"] == "red" for x in items)
    return {"title": t, "length": n, "items": items, "ok": ok}


def parse_elements(text):
    if not text:
        return None
    out = {}
    for part in re.split(u"[｜|]", text):
        if "=" not in part and u"＝" not in part:
            continue
        k, v = re.split(u"[=＝]", part, 1)
        k = k.strip().strip(u"*：: ").strip()
        v = v.strip().strip(u"* ").strip()
        if k:
            out[k] = v
    return out or None


def check_synopsis(text, elements=None):
    s = (text or "").strip()
    items = []
    if not s:
        items.append({"code": "S0", "level": "red", "msg": u"未识别到简介", "hint": u"用 --synopsis 指定"})
        return {"synopsis": s, "length": 0, "items": items, "ok": False}

    n = cjk_len(s)
    if n < 40:
        items.append({"code": "S0", "level": "red", "msg": u"简介仅 %d 个汉字，信息量不足" % n,
                      "hint": u"写满六要素：谁 / 处境 / 新事件 / 目标 / 阻力 / 走向（建议 60–140 字）。"})
    elif n < 60:
        items.append({"code": "S0", "level": "yellow", "msg": u"简介 %d 字，偏短" % n,
                      "hint": u"补「新事件」和「走向」两句，建议 60–140 字。"})
    elif n > 160:
        items.append({"code": "S0", "level": "yellow", "msg": u"简介 %d 字，偏长" % n,
                      "hint": u"删背景与形容词，只留事件链；建议 60–140 字。"})

    for code, name, level, words, hint in SYN_RULES:
        hit = [w for w in words if w in s]
        if hit:
            items.append({"code": code, "level": level,
                          "msg": u"%s：%s" % (name, u"、".join(hit)), "hint": hint})

    for code, name, words, hint in SYN_SOFT:
        hit = [w for w in words if w in s]
        if hit:
            items.append({"code": code, "level": "yellow",
                          "msg": u"%s：%s" % (name, u"、".join(hit)), "hint": hint})

    if elements is None:
        items.append({"code": "S8", "level": "yellow", "msg": u"未提供「简介六要素」",
                      "hint": u"在设定卡 / 交付件里补一行：谁 / 处境 / 新事件 / 目标 / 阻力 / 走向。"})
    else:
        missing = [k for k in ELEMENT_KEYS if not (elements.get(k) or "").strip()]
        if missing:
            items.append({"code": "S8", "level": "red",
                          "msg": u"简介六要素缺：%s" % u"、".join(missing),
                          "hint": u"六格必填；缺一格就是「观众看不出主角要干什么」。"})
        else:
            items.append({"code": "S8", "level": "green", "msg": u"简介六要素齐", "hint": u""})

    ok = not any(x["level"] == "red" for x in items)
    return {"synopsis": s, "length": n, "items": items, "ok": ok}


def extract_from_text(text):
    t = (text or "").replace(u"\ufeff", "")
    lines = t.splitlines()
    title = ""
    for raw in lines[:30]:
        s = re.sub(r"^#{1,6}\s*", "", raw).strip()
        s = re.sub(r"^[-*]\s*", "", s).strip()
        if u"剧名" in s or u"片名" in s:
            m = re.search(u"《([^》]+)》", s)
            title = m.group(1) if m else re.split(u"[:：]", s, 1)[-1].split(u"｜")[0].strip()
            break
    if not title:
        for raw in lines[:12]:
            m = re.match(u"^《([^》]+)》[ \t]*$", raw.strip())
            if m:
                title = m.group(1)
                break

    syn = ""
    for i, raw in enumerate(lines):
        if (u"平台简介" in raw) or (u"剧情简介" in raw) or re.match(u"^[ \t]*简介[ \t]*[:：]", raw):
            rest = re.split(u"[:：]", raw, 1)[-1].strip() if (u":" in raw or u"：" in raw) else ""
            buf = [rest] if rest else []
            for nxt in lines[i + 1:]:
                if not nxt.strip():
                    if buf:
                        break
                    continue
                if re.match(u"^[ \t]*[-*>#]", nxt) or re.search(u"(故事大纲|人物设定|正文|简介六要素)", nxt):
                    break
                buf.append(nxt.strip())
            syn = u"".join(buf).strip()
            if syn:
                break

    elements = None
    for raw in lines:
        if u"简介六要素" in raw:
            elements = parse_elements(raw.split(u"简介六要素", 1)[-1])
            break
    return clean_title(title), syn, elements


def render(title_res, syn_res):
    out = []
    out.append(u"== 剧名 ==")
    if title_res:
        out.append(u"《%s》  %d 字符" % (title_res["title"], title_res["length"]))
        for it in title_res["items"]:
            if it["level"] == "green":
                continue
            out.append(u"  [%s] %s  %s" % (it["level"].upper(), it["msg"], it["hint"]))
    out.append(u"== 简介 ==")
    if syn_res:
        out.append(u"%d 个汉字" % syn_res["length"])
        for it in syn_res["items"]:
            if it["level"] == "green":
                continue
            out.append(u"  [%s] %s  %s" % (it["level"].upper(), it["msg"], it["hint"]))
    red = sum(1 for r in (title_res, syn_res) if r for it in r["items"] if it["level"] == "red")
    yellow = sum(1 for r in (title_res, syn_res) if r for it in r["items"] if it["level"] == "yellow")
    out.append(u"--")
    out.append(u"结果：%s  （红 %d / 黄 %d）" % (u"PASS" if red == 0 else u"FAIL", red, yellow))
    return u"\n".join(out)


def selftest():
    good_syn = (u"沈知夏是顾家儿媳，每月只有两百块家用。丈夫顾承安在饭桌底下发现，"
                u"只有他和母亲的碗里有肉。她想把两年的账说清楚，婆婆却拿丈夫的心脏病威胁她。"
                u"她留下账本和转账记录，报警并起诉离婚，靠自己的手艺开起小店。")
    elems = {u"谁": u"沈知夏", u"处境": u"顾家儿媳", u"新事件": u"碗底没肉",
             u"目标": u"说清账目", u"阻力": u"婆婆威胁", u"走向": u"离婚开店"}
    cases = []
    cases.append((u"书名号剥离", clean_title(u"《新剧名》") == u"新剧名"))
    cases.append((u"好剧名通过", check_title(u"《婚礼上，她把账本摊在桌上》")["ok"] is True))
    cases.append((u"疑问句不通过", check_title(u"《这样的婆家还能待吗？》")["ok"] is False))
    cases.append((u"口头语不通过", check_title(u"《哎哟，婆婆跪了》")["ok"] is False))
    cases.append((u"网络梗放行", check_title(u"《这波操作绝了，婆婆破防了》")["ok"] is True))
    cases.append((u"微夸张放行", check_title(u"《最狠的婆婆，被她一句话治住》")["ok"] is True))
    cases.append((u"过度夸张不通过", check_title(u"《震惊全网的婚礼》")["ok"] is False))
    cases.append((u"绝对化全称不通过", check_title(u"《史上最强儿媳》")["ok"] is False))
    cases.append((u"超 20 字不通过", check_title(u"一二三四五六七八九十一二三四五六七八九十一")["ok"] is False))
    cases.append((u"装饰标点不通过", check_title(u"《她赢了！》")["ok"] is False))
    cases.append((u"句式撞车放行", check_title(u"《订婚当天，她掀了桌》")["ok"] is True))
    cases.append((u"低俗辱骂不通过", check_title(u"《傻逼婆婆滚出去》")["ok"] is False))
    cases.append((u"好简介通过", check_synopsis(good_syn, elems)["ok"] is True))
    cases.append((u"自杀自残不通过", check_synopsis(good_syn + u"她一度想割腕。", elems)["ok"] is False))
    cases.append((u"以暴制暴不通过", check_synopsis(good_syn + u"她决定血债血偿。", elems)["ok"] is False))
    cases.append((u"侮辱词不通过", check_synopsis(good_syn + u"这个贱人终于完了。", elems)["ok"] is False))
    cases.append((u"群体标签不通过", check_synopsis(good_syn + u"这就是凤凰男的下场。", elems)["ok"] is False))
    cases.append((u"软词只黄不红", check_synopsis(good_syn + u"她嫁进豪门。", elems)["ok"] is True))
    cases.append((u"六要素缺失不通过", check_synopsis(good_syn, {u"谁": u"沈知夏"})["ok"] is False))
    cases.append((u"简介过短不通过", check_synopsis(u"她被欺负后反击。", elems)["ok"] is False))
    exp = {u"谁": u"沈知夏", u"处境": u"儿媳", u"新事件": u"没肉", u"目标": u"说清", u"阻力": u"婆婆", u"走向": u"离婚"}
    cases.append((u"六要素解析", parse_elements(u"谁=沈知夏｜处境=儿媳｜新事件=没肉｜目标=说清｜阻力=婆婆｜走向=离婚") == exp))
    passed = 0
    for name, ok in cases:
        if ok:
            passed += 1
        print(u"[%s] %s" % (u"OK" if ok else u"FAIL", name))
    print(u"selftest: %d/%d pass" % (passed, len(cases)))
    return 0 if passed == len(cases) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=u"剧名 + 平台简介 合规体检器（CH94 · ②③④）")
    ap.add_argument("--title", default="", help=u"剧名（可带《》）")
    ap.add_argument("--synopsis", default="", help=u"平台简介正文")
    ap.add_argument("--elements", default="", help=u"简介六要素：谁=…｜处境=…｜新事件=…｜目标=…｜阻力=…｜走向=…")
    ap.add_argument("--file", default="", help=u"从设定卡 / 剧本卷首读取剧名与简介")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help=u"黄项也返 1")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()

    title = a.title
    syn = a.synopsis
    elements = parse_elements(a.elements) if a.elements else None

    if a.file:
        try:
            with io.open(a.file, "r", encoding="utf-8-sig") as f:
                text = f.read()
        except IOError as e:
            print(u"读文件失败：%s" % e)
            return 2
        ft, fs, fe = extract_from_text(text)
        title = title or ft
        syn = syn or fs
        if elements is None:
            elements = fe

    if not title and not syn:
        ap.error(u"请给 --title / --synopsis，或 --file")

    t_res = check_title(title) if title else None
    s_res = check_synopsis(syn, elements) if syn else None

    red = sum(1 for r in (t_res, s_res) if r for it in r["items"] if it["level"] == "red")
    yellow = sum(1 for r in (t_res, s_res) if r for it in r["items"] if it["level"] == "yellow")

    if a.json:
        print(json.dumps({"title": t_res, "synopsis": s_res, "red": red, "yellow": yellow},
                         ensure_ascii=False, indent=2))
    else:
        print(render(t_res, s_res))
    if red:
        return 1
    if a.strict and yellow:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
