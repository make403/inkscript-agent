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
  换装行              正文里「△…换装…」的行自动打黄色底纹（全稿唯一允许的高亮）；
                      用 --no-costume-highlight 关闭。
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
import argparse, io, json, os, re, shutil
from datetime import datetime
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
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
# 换装节点：△ 行且行内出现「换装」二字 → 导出时打黄色底纹（全稿唯一允许的高亮）
COSTUME_RE = re.compile(r"^△.*换装")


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


def add_run(p, text, size, bold, red=False, highlight=False):
    if text == "":
        return None
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = "Times New Roman"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    if red:
        r.font.color.rgb = RED
    if highlight:
        r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return r


def add_para(doc, text, size, bold, spacing=1.5, align=None, exact_pt=None, red_markers=True,
             force_red=False, highlight=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = Pt(exact_pt) if exact_pt else spacing
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    if align is not None:
        p.alignment = align
    if force_red:
        add_run(p, text, size, bold, red=True, highlight=highlight)
    elif red_markers and MARKER_RE.search(text):
        pos = 0
        for m in MARKER_RE.finditer(text):
            add_run(p, text[pos:m.start()], size, bold, highlight=highlight)
            add_run(p, m.group(0), size, bold, red=True, highlight=highlight)
            pos = m.end()
        add_run(p, text[pos:], size, bold, highlight=highlight)
    else:
        add_run(p, text, size, bold, highlight=highlight)
    return p


def build(front_path, body_path, title, out_prefix, outdir, body_spacing=1.5, title_size=18,
          appendix_path=None, red_markers=False, red_path=None, costume_highlight=True):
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
        hl = bool(costume_highlight and COSTUME_RE.match(tt.strip()))
        add_para(doc, tt, 10.5, head, spacing=body_spacing, red_markers=red_markers,
                 force_red=bi in red_lines, highlight=hl)
    if appendix:
        add_para(doc, "", 10.5, False, spacing=body_spacing, red_markers=False)
        for line in appendix:
            tt = line.rstrip()
            add_para(doc, tt, 10.5, tt.strip() in APPENDIX_HEAD, spacing=body_spacing,
                     red_markers=red_markers,
                     highlight=bool(costume_highlight and COSTUME_RE.match(tt.strip())))

    docx_path = outdir.rstrip("\\/") + "\\" + out_prefix + ".docx"
    txt_path = outdir.rstrip("\\/") + "\\" + out_prefix + ".txt"
    doc.save(docx_path)
    txt = title + "\n\n" + "\n".join(front).rstrip("\n") + "\n" + "\n".join(body).rstrip("\n") + "\n"
    if appendix:
        txt += "\n" + "\n".join(appendix).rstrip("\n") + "\n"
    io.open(txt_path, "w", encoding="utf-8").write(txt)
    return docx_path, txt_path, len(doc.paragraphs), len(txt)


def publish(docx_path, txt_path, title, outdir, stats, keep_stale=False):
    """落盘后再做两件事：归档同剧名旧版；写 当前版本.txt / .stats.json。"""
    d, t = os.path.basename(docx_path), os.path.basename(txt_path)
    moved, arch = ([], "") if keep_stale else archive_stale(
        outdir, title, {os.path.splitext(d)[0], os.path.splitext(t)[0]})
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = ["当前版本", "", "docx：%s" % d, "txt ：%s" % t,
             "导出时间：%s" % stamp]
    if moved:
        lines += ["", "已归档的旧版（%s）：" % arch] + ["  - %s" % m for m in moved]
    lines += ["", "统计：",
              "  集数 %d ／ 场次 %d ／ 对白 %d 条 ／ 带括号 %d 条（%.1f%%）／ 换装节点 %d 处"
              % (stats["episodes"], stats["scenes"], stats["dialogues"],
                 stats["dialogue_marked"], stats["dialogue_marked_pct"],
                 stats["costume_changes"])]
    io.open(os.path.join(outdir, "当前版本.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    io.open(os.path.join(outdir, os.path.splitext(d)[0] + ".stats.json"), "w",
            encoding="utf-8").write(json.dumps(dict(stats, export_time=stamp,
                                                   docx=d, txt=t, archived=moved),
                                              ensure_ascii=False, indent=2))
    return moved


SPEAK_STAT_RE = re.compile(r"^([\u4e00-\u9fa5·]{1,10})(（[^）]*）)?\s*(OS|VO|vo|os)?\s*[：:]")


def body_stats(body):
    """从最终正文自动生成统计，避免报告里的数字靠手写。"""
    eps = sum(1 for x in body if EP_RE.match(x.strip()))
    scenes = sum(1 for x in body if SCENE_RE.match(x.strip()))
    talk = marked = costume = 0
    for x in body:
        t = x.strip()
        if not t:
            continue
        if t.startswith("△") and "换装" in t:
            costume += 1
        if t.startswith("△") or t.startswith("【") or PERSON_RE.match(t) or APPENDIX_HEAD_ANY.match(t):
            continue
        m = SPEAK_STAT_RE.match(t)
        if m and not t.startswith("第") and not SCENE_RE.match(t):
            talk += 1
            if m.group(2):
                marked += 1
    return dict(episodes=eps, scenes=scenes, dialogues=talk,
                dialogue_marked=marked,
                dialogue_marked_pct=round(100.0 * marked / talk, 1) if talk else 0.0,
                costume_changes=costume, characters=sum(len(x) for x in body))


APPENDIX_HEAD_ANY = re.compile(r"^附录\s*[：:]?")


def archive_stale(outdir, title, keep_names):
    """把同剧名的旧版本（括号清理版／最终稿／换皮版…）移进 _旧版本/，只留一个 canonical 名。"""
    core = title.strip().strip("《》")
    arch = os.path.join(outdir, "_旧版本")
    moved = []
    for fn in sorted(os.listdir(outdir)):
        if not fn.lower().endswith((".docx", ".txt")):
            continue
        stem = os.path.splitext(fn)[0]
        if stem in keep_names or core not in stem:
            continue
        if fn.startswith("~$"):
            continue
        os.makedirs(arch, exist_ok=True)
        dst = os.path.join(arch, fn)
        if os.path.exists(dst):
            dst = os.path.join(arch, "%s-%s%s" % (stem, datetime.now().strftime("%H%M%S"),
                                                  os.path.splitext(fn)[1]))
        shutil.move(os.path.join(outdir, fn), dst)
        moved.append(fn)
    return moved, arch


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
    ap.add_argument("--no-costume-highlight", dest="no_costume_highlight", action="store_true",
                    help="关闭「换装行黄色高亮」（默认开启：含「换装」二字的 △ 行自动打黄色底纹）")
    ap.add_argument("--keep-stale", dest="keep_stale", action="store_true",
                    help="保留同剧名的旧版文件（默认自动移进 _旧版本/，只留一个 canonical 名）")
    a = ap.parse_args()
    d, t, n, c = build(a.front, a.body, a.title, a.out_prefix, a.outdir, a.body_spacing,
                       a.title_size, a.appendix, bool(a.red_markers), a.red_lines,
                       costume_highlight=not a.no_costume_highlight)
    print("docx:", d)
    print("txt :", t)
    print("paras %d ; chars %d" % (n, c))
    print("appendix:", a.appendix or "-")
    print("red-markers:", "on" if a.red_markers else "off (default)")
    print("red-lines:", a.red_lines or "-")
    print("costume-highlight:", "off" if a.no_costume_highlight else "on")
    st = body_stats(normalize_body(read_lines(a.body)))
    moved = publish(d, t, a.title, a.outdir, st, a.keep_stale)
    print("stats: episodes %d ; scenes %d ; dialogues %d ; bracketed %d (%.1f%%) ; costume %d"
          % (st["episodes"], st["scenes"], st["dialogues"], st["dialogue_marked"],
             st["dialogue_marked_pct"], st["costume_changes"]))
    print("stale archived:", ("%d -> %s" % (len(moved), os.path.dirname(d))) if moved else "-")
    print("manifest: 当前版本.txt")


if __name__ == "__main__":
    main()
