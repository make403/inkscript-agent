# -*- coding: utf-8 -*-
"""apply_mainline.py - v1.0 主线回填（剧卡 11c `mainline` / 集卡 33 `mainline_step`）

用法：
  python tools/apply_mainline.py --check
  python tools/apply_mainline.py --apply
  python tools/apply_mainline.py --selftest

口径（唯一权威 = modules/story-structure.md §4.3 字段 33）：

  剧卡 `mainline`（11c）：谁 · 要什么 · 被谁挡着 · 赌注是什么 —— 一句话、第三视角。
      数据源 = `corpus/_machine/mainline-v666.json`（**逐剧归纳，禁止机器生成**）。
      未细拆的卡写 `null`（样例：D-HG-018 / D-HG-019）。

  集卡 `mainline_step`（33）：`推进 / 受阻 / 原地` ＋ `｜` ＋ <=12 字说明。
      ⚠ 本工具产出的是**机器代理口径**，不是人工判读：
        ① 只对 `main_event.type not in (null, 待判)` 的**已拆解**集卡判定；
           `待判` = 机器卡占位值，无逐集核验依据 -> **不判、不写**（GAP-580）。
        ② 判据只有一条极性代理：`emotion_value >= +2 -> 推进`；`<= -3 -> 受阻`；其余 -> 原地。
        ③ 说明 = `main_event.what` 首个分句，去尾部标点，截 <= 12 字。
        ④ 每个写值集卡同时写 `mainline_step_source = "machine-derived"`；
           **代理值不得作为单集结论引用**。

写入纪律：UTF-8 无 BOM + LF。
  剧卡走**文本插入**（`"story_engine"` 行后插一行），其余字节零改动 —— 旧卡缩进不规整，
  json 重新序列化会改动无关字节，故禁用。
  集卡走 json 重序列化（缩进与末尾换行按原文件探测），重序列化前后逐字节自校验。
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CARDS = os.path.join(ROOT, "corpus", "cards")
EPISODES = os.path.join(ROOT, "corpus", "episodes")
MAP = os.path.join(ROOT, "corpus", "_machine", "mainline-v666.json")

LOCUS = ("推进", "受阻", "原地")
PLACEHOLDER = "待判"
LOW = -3
HIGH = 2
EXPECT_CARDS = 111
EXPECT_MAP = 111


def load_json(path):
    with io.open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_text(path):
    with io.open(path, "rb") as fh:
        raw = fh.read()
    return raw, raw.decode("utf-8")


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def detect_indent(text, default=1):
    m = re.search(r"\n([ \t]+)\"", text)
    return len(m.group(1)) if m else default


def note12(what):
    s = (what or "").strip()
    for sep in ("，", "。", "；", "、", ",", ".", ";", "："):
        if sep in s:
            s = s.split(sep)[0]
            break
    return s.strip().rstrip("。，；、,.;：")[:12]


def judge(card):
    me = card.get("main_event") or {}
    if me.get("type") in (None, PLACEHOLDER):
        return None
    ev = card.get("emotion_value")
    if not isinstance(ev, (int, float)) or isinstance(ev, bool):
        return None
    if ev >= HIGH:
        state = "推进"
    elif ev <= LOW:
        state = "受阻"
    else:
        state = "原地"
    return state + "｜" + note12(me.get("what"))


def splice_card(text, value):
    """在唯一的 `"story_engine"` 行之后插入 `"mainline"`，其余字节零改动。"""
    lines = text.split("\n")
    hits = [i for i, ln in enumerate(lines) if re.match(r"^[ ]*\"story_engine\"\s*:", ln)]
    if len(hits) != 1:
        raise ValueError("story_engine 行数 = %d" % len(hits))
    i = hits[0]
    indent = re.match(r"^([ ]*)", lines[i]).group(1)
    if not lines[i].rstrip().endswith(","):
        lines[i] = lines[i].rstrip() + ","
    lines.insert(i + 1, "%s\"mainline\": %s," % (indent, json.dumps(value, ensure_ascii=False)))
    return "\n".join(lines)


def backfill_cards(entries, apply=False):
    stats = {"files": 0, "written": 0, "null": 0, "same": 0, "fail": []}
    for name in sorted(os.listdir(CARDS)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(CARDS, name)
        raw, text = read_text(path)
        old = json.loads(text)
        did = old.get("drama_id")
        stats["files"] += 1
        if did not in entries:
            stats["fail"].append("%s:not-in-map" % did)
            continue
        if "mainline" in old and old["mainline"] == entries[did]:
            stats["same"] += 1
            continue
        try:
            new_text = splice_card(text, entries[did])
            new = json.loads(new_text)
        except Exception as exc:  # pragma: no cover
            stats["fail"].append("%s:%s" % (did, exc))
            continue
        if set(new) != set(old) | {"mainline"}:
            stats["fail"].append("%s:keyset" % did)
            continue
        if any(new[k] != v for k, v in old.items()):
            stats["fail"].append("%s:value-drift" % did)
            continue
        if new["mainline"] != entries[did]:
            stats["fail"].append("%s:verify" % did)
            continue
        if apply:
            write_text(path, new_text)
        stats["written"] += 1
        if entries[did] is None:
            stats["null"] += 1
    return stats


def backfill_episodes(apply=False):
    stats = {"files": 0, "touched": 0, "written": 0, "skipped": 0, "fail": []}
    for name in sorted(os.listdir(EPISODES)):
        if not name.endswith(".episodes.json"):
            continue
        path = os.path.join(EPISODES, name)
        raw, text = read_text(path)
        doc = json.loads(text)
        stats["files"] += 1
        indent = detect_indent(text, 1)
        tail = "\n" if text.endswith("\n") else ""
        if json.dumps(doc, ensure_ascii=False, indent=indent) + tail != text:
            stats["fail"].append("%s:roundtrip" % name)
            continue
        cards = doc.get("cards") or []
        if any(c.get("mainline_step") for c in cards):
            stats["skipped"] += 1
            continue
        new_cards = []
        hits = 0
        for card in cards:
            val = judge(card)
            if val is None:
                new_cards.append(card)
                continue
            card = dict(card)
            card["mainline_step"] = val
            card["mainline_step_source"] = "machine-derived"
            new_cards.append(card)
            hits += 1
        if not hits:
            continue
        newdoc = dict(doc)
        newdoc["cards"] = new_cards
        newdoc["mainline_step_basis"] = (
            "machine-derived v1.0（emotion_value 极性代理 + main_event.what 首分句）；"
            "未拆集（main_event.type = 待判）不判 -> GAP-580；代理值不得作为单集结论引用"
        )
        ordered = {}
        for k, v in doc.items():
            ordered[k] = newdoc[k]
        ordered["mainline_step_basis"] = newdoc["mainline_step_basis"]
        out = json.dumps(ordered, ensure_ascii=False, indent=indent) + tail
        check = json.loads(out)
        if any(check["cards"][i] != new_cards[i] for i in range(len(new_cards))):
            stats["fail"].append("%s:verify" % name)
            continue
        if apply:
            write_text(path, out)
        stats["touched"] += 1
        stats["written"] += hits
    return stats


def selftest():
    errs = []
    if note12("朋友在饭桌上看到三个素菜后沉默离席，陈砚质问苏念") != "朋友在饭桌上看到三个素菜":
        errs.append("note12 截断口径不符")
    if judge({"main_event": {"type": PLACEHOLDER, "what": "x"}, "emotion_value": -5}) is not None:
        errs.append("待判集不应判定")
    if judge({"main_event": {"type": "冲突", "what": "她痛倒在地"}, "emotion_value": -4}) != "受阻｜她痛倒在地":
        errs.append("受阻口径不符")
    if judge({"main_event": {"type": "打脸", "what": "他当众认错"}, "emotion_value": 4}) != "推进｜他当众认错":
        errs.append("推进口径不符")
    if judge({"main_event": {"type": "温情", "what": "两人和好"}, "emotion_value": 0}) != "原地｜两人和好":
        errs.append("原地口径不符")
    if judge({"main_event": {"type": None, "what": "x"}, "emotion_value": 3}) is not None:
        errs.append("无 type 不应判定")
    if judge({"main_event": {"type": "冲突", "what": "x"}, "emotion_value": True}) is not None:
        errs.append("布尔不应判为数值")
    if set(LOCUS) != {"推进", "受阻", "原地"}:
        errs.append("状态域不符")
    src = '{\n "drama_id": "D-X",\n "story_engine": "worldly_drama",\n "notes": "n"\n}'
    out = splice_card(src, "测试句子")
    got = json.loads(out)
    if got.get("mainline") != "测试句子" or got.get("notes") != "n" or got.get("drama_id") != "D-X":
        errs.append("splice_card 口径不符")
    if out.count("\n") != src.count("\n") + 1:
        errs.append("splice_card 行数不符")
    print("selftest: 10 项断言 / %d 失败" % len(errs))
    for e in errs:
        print("  FAIL", e)
    return 1 if errs else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not (args.check or args.apply):
        ap.error("需要 --check / --apply / --selftest")
    entries = load_json(MAP)["entries"]
    if len(entries) != EXPECT_MAP:
        print("MAP 条数 %d != %d" % (len(entries), EXPECT_MAP))
        return 1
    cs = backfill_cards(entries, apply=args.apply)
    es = backfill_episodes(apply=args.apply)
    print("mode=%s" % ("apply" if args.apply else "check"))
    print("cards: files=%d written=%d null=%d same=%d fail=%s" % (
        cs["files"], cs["written"], cs["null"], cs["same"], cs["fail"][:5]))
    print("episodes: files=%d touched=%d written=%d skipped=%d fail=%s" % (
        es["files"], es["touched"], es["written"], es["skipped"], es["fail"][:5]))
    return 1 if (cs["fail"] or es["fail"]) else 0


if __name__ == "__main__":
    sys.exit(main())
