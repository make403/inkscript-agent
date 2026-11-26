#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""verify_title.py -- 剧名长度体检器（v1.0 新增 · 档②③④ 通用）

规则（唯一口径）：
  剧名去掉书名号后 <= 20 个字符，标点计入。
  档② 复刻换皮 / 档③ 仿生迭代 / 档④ 原创的新剧名全部适用。
  档① 拆解只记录原剧名，不改原稿，不受本闸约束。

用法：
  python -P -B tools/verify_title.py --title "《新剧名》"
  python -P -B tools/verify_title.py --file "03-第01-09集剧本.md"
  python -P -B tools/verify_title.py --selftest

只读检查，不改任何文件。超 1 个字符即退出码 1。
"""

from __future__ import print_function

import argparse
import io
import re
import sys

MAX_TITLE_LEN = 20


def clean_title(text):
    """去掉外层书名号与空白；保留剧名内部标点，标点计入长度。"""
    if not text:
        return ""
    s = text.replace("\ufeff", "").strip()
    s = re.sub(r"^#{1,6}\s*", "", s).strip()
    s = re.sub(r"^(?:剧名|片名)\s*[:：]\s*", "", s).strip()
    s = s.strip("《》").strip()
    return s


def title_len(title):
    return len(clean_title(title))


def extract_title(text):
    """从剧本卷首提取剧名，兼容《剧名》、剧名：、## 《剧名》。"""
    lines = [x.strip() for x in (text or "").replace("\ufeff", "").splitlines() if x.strip()]
    for raw in lines[:24]:
        s = re.sub(r"^#{1,6}\s*", "", raw).strip()
        if not s or s.startswith("```"):
            continue
        if s.startswith("剧本信息"):
            break
        if s.startswith("剧名") or s.startswith("片名"):
            return clean_title(s)
        if s.startswith("《"):
            return clean_title(s)
        if re.match(r"^(第\s*\d+\s*集|人物\s*[:：]|△|【)", s):
            continue
        if len(s) <= 40 and re.match(r"^[\u4e00-\u9fa5A-Za-z0-9]", s):
            return clean_title(s)
    return ""


def check(title, max_len=MAX_TITLE_LEN):
    t = clean_title(title)
    n = len(t)
    return {
        "title": t,
        "length": n,
        "max_len": max_len,
        "ok": bool(t) and n <= max_len,
        "empty": not bool(t),
    }


def render(result):
    if result["empty"]:
        return "结果：FAIL  （未识别到剧名；请用 --title 指定）"
    status = "PASS" if result["ok"] else "FAIL"
    return "剧名：《%s》\n字符数：%d / 上限 %d（标点计入）\n结果：%s" % (
        result["title"], result["length"], result["max_len"], status)


def selftest():
    cases = []
    cases.append(("书名号剥离", clean_title("《新剧名》") == "新剧名"))
    cases.append(("剧名冒号剥离", clean_title("剧名：新剧名") == "新剧名"))
    cases.append(("20 字符通过", check("一二三四五六七八九十一二三四五六七八九十")["ok"] is True))
    cases.append(("21 字符不通过", check("一二三四五六七八九十一二三四五六七八九十一")["ok"] is False))
    cases.append(("标点计入", title_len("你好，世界！") == 6))
    cases.append(("卷首书名号提取", extract_title("《测试剧名》\n\n剧本信息\n") == "测试剧名"))
    cases.append(("卷首剧名行提取", extract_title("剧名：测试剧名\n\n故事大纲\n") == "测试剧名"))
    cases.append(("Markdown 标题提取", extract_title("## 《测试剧名》\n\n剧本信息\n") == "测试剧名"))
    cases.append(("空剧名不通过", check("")["ok"] is False))
    passed = sum(1 for _, ok in cases if ok)
    for name, ok in cases:
        print("[%s] %s" % ("OK" if ok else "FAIL", name))
    print("selftest: %d/%d pass" % (passed, len(cases)))
    return 0 if passed == len(cases) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="剧名长度体检器（去书名号后 <=20 字符，标点计入）")
    ap.add_argument("--title", default="", help="直接输入剧名（可带《》）")
    ap.add_argument("--file", default="", help="从剧本卷首提取剧名")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()

    if not a.title and not a.file:
        ap.error("请给 --title 或 --file")

    title = a.title
    if not title and a.file:
        try:
            with io.open(a.file, "r", encoding="utf-8-sig") as f:
                title = extract_title(f.read())
        except IOError as e:
            print("读文件失败：%s" % e)
            return 2

    result = check(title)
    if a.json:
        import json
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())