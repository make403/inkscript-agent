# -*- coding: utf-8 -*-
"""把「卷首 front.txt + 正文 body.txt + 附录 appendix.txt」组装成《冷宫第二季》标准版式 docx + txt。

用法:
  python build_docx.py --front front.txt --body body.txt --title "剧名" \
      --out-prefix "《剧名》67集-中文口语化规整稿" [--outdir .] \
      [--appendix appendix.txt] [--body-spacing 1.5] [--title-size 18]

  ★ 本版已废除标红与标注：正文一律 10.5pt 黑色。--red-markers / --red-lines 仅为兼容保留，
    正常导出不要使用（verify_script.py 检出红色字体或标记行会直接 FAIL）。

版式（唯一标准，参考《冷宫第二季》）:
  剧名                18pt 居中、不加粗、不带书名号
  卷首区块标题        10.5pt 加粗（剧本信息 / 剧情简介： / 故事大纲 / 人物设定 / 正文 / 剧集篇幅）
  卷首其余文字        10.5pt 常规、两端对齐、行距固定值 18 磅
  正文行距            1.5
     「第X集」/ 场头「X-Y：日 外 场景名」/「人物：…」三行   10.5pt 加粗
     △ / 对白 / OS-VO / 【…】                                10.5pt 常规
  文末附录            标题「附录：…」10.5pt 加粗，条目 10.5pt 常规、行距 1.5
  标红/标注           已废除。默认完全不标红、不识别【高光】【钩子】等标记词。
                      仅为兼容保留 --red-markers（开启行内标记标红）与 --red-lines（整行标红）。
全文西文 Times New Roman + 中文宋体，段前段后 0。
front.txt 不含剧名行（剧名由 --title 传入）。

场次排版（导出时自动规整，不依赖上游手写是否规范）:
  第1集
  1-1：日 内 济安医院分娩室
  人物：女医生、温棠、产房护士
  △产房外的走廊亮着惨白的灯，监护仪的滴答声一下下敲在耳边。
  △手术灯明亮，画面出现字幕“三年前”。
  → 「人物：」行若被写在 △ 之后，导出时自动提到场头正下方（场头与人物行之间不留空行）。
"""
import argparse, io, json, re
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

HEAD = {"剧本信息", "剧情简介", "剧情简介：", "故事大纲", "人物设定", "人物小传", "剧集篇幅", "正文"}
APPENDIX_HEAD = {"附录：问题清单", "附录:问题清单", "附录 问题清单", "附录",
                 "附录：补写清单", "附录：标注清单", "附录：整理说明"}
FRONT_SPACING_PT = 18
RED = RGBColor(0xFF, 0x00, 0x00)

MARKER_WORDS = ["高光", "钩子", "卡点", "一卡前", "二卡前", "重点",
                "反转", "泪点", "爽点", "名场面", "爆点"]
MARKER_RE = re.compile("【(?:%s)】" % "|".join(MARKER_WORDS))

EP_RE = re.compile(r"^第\d+集$")
SCENE_RE = re.compile(r"^\d+-\d+[：:]\s*\S")
PERSON_RE = re.compile(r"^人物\s*[：:]")


def normalize_body(lines):
    """正文规整：保证「人物：」行紧跟场头（中间不留空行），且排在本场所有 △／对白之前。"""
    out, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i].rstrip()
        if not SCENE_RE.match(line.strip()):
            out.append(line)
            i += 1
            continue
        j = i + 1
        block = []
        while j < n:
            tt = lines[j].strip()
            if SCENE_RE.match(tt) or EP_RE.match(tt):
                break
            block.append(lines[j].rstrip())
            j += 1
        persons = [x for x in block if PERSON_RE.match(x.strip())]
        rest = [x for x in block if not PERSON_RE.match(x.strip())]
        while rest and not rest[0].strip():
            rest.pop(0)
        while rest and not rest[-1].strip():
            rest.pop()
        out.append(line)
        out.extend(persons)
        out.extend(rest)
        i = j
    return out


def read_lines(path):
    return io.open(path, encoding="utf-8-sig").read().splitlines()


def add_run(p, text, size, bold, red=False):
    if text == "":
        return None
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = "Times New Roman"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    if red:
        r.font.color.rgb = RED
    return r


def add_para(doc, text, size, bold, spacing=1.5, align=None, exact_pt=None, red_markers=True,
             force_red=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = Pt(exact_pt) if exact_pt else spacing
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    if align is not None:
        p.alignment = align
    if force_red:
        add_run(p, text, size, bold, red=True)
    elif red_markers and MARKER_RE.search(text):
        pos = 0
        for m in MARKER_RE.finditer(text):
            add_run(p, text[pos:m.start()], size, bold)
            add_run(p, m.group(0), size, bold, red=True)
            pos = m.end()
        add_run(p, text[pos:], size, bold)
    else:
        add_run(p, text, size, bold)
    return p


def build(front_path, body_path, title, out_prefix, outdir, body_spacing=1.5, title_size=18,
          appendix_path=None, red_markers=False, red_path=None):
    front = read_lines(front_path)
    body = normalize_body(read_lines(body_path))
    red_lines = set(json.load(io.open(red_path, encoding="utf-8-sig"))) if red_path else set()
    appendix = read_lines(appendix_path) if appendix_path else []
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    add_para(doc, title, title_size, False, exact_pt=FRONT_SPACING_PT,
             align=WD_ALIGN_PARAGRAPH.CENTER, red_markers=False)
    for line in front:
        t = line.rstrip()
        add_para(doc, t, 10.5, t.strip() in HEAD, exact_pt=FRONT_SPACING_PT,
                 align=WD_ALIGN_PARAGRAPH.JUSTIFY, red_markers=red_markers)
    add_para(doc, "", 10.5, False, spacing=body_spacing, red_markers=False)
    for bi, line in enumerate(body):
        tt = line.rstrip()
        head = bool(EP_RE.match(tt.strip()) or SCENE_RE.match(tt.strip()) or PERSON_RE.match(tt.strip()))
        add_para(doc, tt, 10.5, head, spacing=body_spacing, red_markers=red_markers,
                 force_red=bi in red_lines)
    if appendix:
        add_para(doc, "", 10.5, False, spacing=body_spacing, red_markers=False)
        for line in appendix:
            tt = line.rstrip()
            add_para(doc, tt, 10.5, tt.strip() in APPENDIX_HEAD, spacing=body_spacing,
                     red_markers=red_markers)

    docx_path = outdir.rstrip("\\/") + "\\" + out_prefix + ".docx"
    txt_path = outdir.rstrip("\\/") + "\\" + out_prefix + ".txt"
    doc.save(docx_path)
    txt = title + "\n\n" + "\n".join(front).rstrip("\n") + "\n" + "\n".join(body).rstrip("\n") + "\n"
    if appendix:
        txt += "\n" + "\n".join(appendix).rstrip("\n") + "\n"
    io.open(txt_path, "w", encoding="utf-8").write(txt)
    return docx_path, txt_path, len(doc.paragraphs), len(txt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--front", required=True)
    ap.add_argument("--body", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--out-prefix", required=True)
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--appendix")
    ap.add_argument("--body-spacing", type=float, default=1.5)
    ap.add_argument("--title-size", type=float, default=18)
    ap.add_argument("--no-red-markers", action="store_true",
                    help="（兼容保留，默认即不标红）")
    ap.add_argument("--red-markers", action="store_true",
                    help="（已废除）开启行内【…】标记标红")
    ap.add_argument("--red-lines", help="（已废除）JSON 数组：需要整行标红的正文行号（0 起）")
    a = ap.parse_args()
    d, t, n, c = build(a.front, a.body, a.title, a.out_prefix, a.outdir, a.body_spacing,
                       a.title_size, a.appendix, bool(a.red_markers), a.red_lines)
    print("docx:", d)
    print("txt :", t)
    print("paras %d ; chars %d" % (n, c))
    print("appendix:", a.appendix or "-")
    print("red-markers:", "on" if a.red_markers else "off (default)")
    print("red-lines:", a.red_lines or "-")


if __name__ == "__main__":
    main()
