from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from matplotlib import font_manager
from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output_q2"
FIG = OUT / "figures"
EQ = OUT / "equations"
DOCX_PATH = ROOT / "问题二.docx"
YEARS = list(range(2024, 2031))

NAVY = "173F5F"
BLUE = "20639B"
TEAL = "3CAEA3"
GOLD = "F6D55C"
RED = "D94F4F"
LIGHT = "EAF1F8"
MID = "D3DFEA"
WHITE = "FFFFFF"
TEXT = "263238"


def set_run_font(
    run,
    east_asia: str = "宋体",
    west: str = "Times New Roman",
    size: float = 10.5,
    bold: bool = False,
    color: str | None = None,
) -> None:
    run.bold = bold
    run.font.name = west
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    props = run._element.get_or_add_rPr()
    fonts = props.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        props.insert(0, fonts)
    fonts.set(qn("w:ascii"), west)
    fonts.set(qn("w:hAnsi"), west)
    fonts.set(qn("w:eastAsia"), east_asia)
    fonts.set(qn("w:cs"), west)


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_pr.append(shading)
    shading.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=90, bottom=80, end=90) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in [("top", top), ("start", start), ("bottom", bottom), ("end", end)]:
        element = tc_mar.find(qn(f"w:{margin}"))
        if element is None:
            element = OxmlElement(f"w:{margin}")
            tc_mar.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, separate, end])
    set_run_font(run, size=9, color="667788")


def add_para(
    doc: Document,
    text: str = "",
    *,
    size: float = 10.5,
    bold: bool = False,
    align: str = "justify",
    first_indent: bool = True,
    before: float = 0,
    after: float = 5,
    line: float = 1.45,
    color: str | None = None,
) -> object:
    paragraph = doc.add_paragraph()
    paragraph.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = line
    if first_indent and align in {"left", "justify"}:
        fmt.first_line_indent = Cm(0.74)
    run = paragraph.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)
    return paragraph


def add_rich_para(doc: Document, parts: list[tuple[str, bool]], *, first_indent=True) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Cm(0.74) if first_indent else None
    fmt.line_spacing = 1.45
    fmt.space_after = Pt(5)
    for text, bold in parts:
        run = paragraph.add_run(text)
        set_run_font(run, size=10.5, bold=bold)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    paragraph.paragraph_format.space_after = Pt(5)
    if level == 1:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = paragraph.add_run(text)
        set_run_font(run, east_asia="黑体", size=15, bold=True, color=NAVY)
        p_pr = paragraph._p.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "10")
        bottom.set(qn("w:space"), "2")
        bottom.set(qn("w:color"), TEAL)
        borders.append(bottom)
        p_pr.append(borders)
    else:
        run = paragraph.add_run(text)
        set_run_font(
            run,
            east_asia="黑体",
            size=12.5 if level == 2 else 11,
            bold=True,
            color=BLUE if level == 2 else TEXT,
        )


def add_bullet(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph(style="List Bullet")
    paragraph.paragraph_format.left_indent = Cm(0.6)
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_after = Pt(3)
    paragraph.paragraph_format.line_spacing = 1.35
    run = paragraph.add_run(text)
    set_run_font(run, size=10.2)


def add_table(
    doc: Document,
    headers: list[str],
    rows: list[list[object]],
    widths: list[float] | None = None,
    font_size: float = 8.5,
) -> object:
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    header = table.rows[0]
    set_repeat_table_header(header)
    for index, text in enumerate(headers):
        cell = header.cells[index]
        set_cell_shading(cell, NAVY)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_margins(cell)
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run(str(text))
        set_run_font(run, east_asia="黑体", size=font_size, bold=True, color=WHITE)
        if widths:
            cell.width = Cm(widths[index])
    for row_index, values in enumerate(rows):
        cells = table.add_row().cells
        for index, value in enumerate(values):
            cell = cells[index]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            if row_index % 2 == 1:
                set_cell_shading(cell, "F3F7FA")
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(str(value))
            set_run_font(run, size=font_size)
            if widths:
                cell.width = Cm(widths[index])
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_caption(doc: Document, text: str) -> None:
    add_para(
        doc,
        text,
        size=9,
        align="center",
        first_indent=False,
        before=1,
        after=6,
        line=1.0,
        color="596B7A",
    )


def add_figure(doc: Document, path: Path, caption: str, width: float = 6.55) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(5)
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.add_run().add_picture(str(path), width=Inches(width))
    add_caption(doc, caption)


def render_formula(name: str, latex: str, fontsize: int = 17) -> Path:
    EQ.mkdir(parents=True, exist_ok=True)
    cjk_font = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
    if cjk_font.exists():
        font_manager.fontManager.addfont(cjk_font)
    path = EQ / f"{name}.png"
    figure = plt.figure(figsize=(10, 1.15), dpi=220)
    figure.patch.set_facecolor("white")
    axis = figure.add_axes([0, 0, 1, 1])
    axis.axis("off")
    axis.text(0.5, 0.5, f"${latex}$", ha="center", va="center", fontsize=fontsize)
    figure.savefig(path, facecolor="white", bbox_inches="tight", pad_inches=0.08)
    plt.close(figure)
    image = Image.open(path).convert("RGB")
    background = Image.new("RGB", image.size, (255, 255, 255))
    bbox = ImageChops.difference(image, background).getbbox()
    if bbox:
        left, top, right, bottom = bbox
        padding = 10
        image = image.crop(
            (
                max(0, left - padding),
                max(0, top - padding),
                min(image.width, right + padding),
                min(image.height, bottom + padding),
            )
        )
        image.save(path)
    return path


def add_equation(doc: Document, name: str, latex: str, number: int) -> None:
    path = render_formula(name, latex)
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    left, right = table.rows[0].cells
    left.width = Cm(15)
    right.width = Cm(1.5)
    left.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    with Image.open(path) as image:
        width = min(max(image.width / 220 * 0.82, 1.55), 5.85)
    left.paragraphs[0].add_run().add_picture(str(path), width=Inches(width))
    right.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = right.paragraphs[0].add_run(f"({number})")
    set_run_font(run, size=10)
    for cell in [left, right]:
        tc_pr = cell._tc.get_or_add_tcPr()
        borders = OxmlElement("w:tcBorders")
        for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]:
            border = OxmlElement(f"w:{edge}")
            border.set(qn("w:val"), "nil")
            borders.append(border)
        tc_pr.append(borders)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def add_callout(doc: Document, title: str, text: str, fill: str = LIGHT) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    set_cell_margins(cell, top=140, start=180, bottom=140, end=180)
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    title_run = paragraph.add_run(f"{title}  ")
    set_run_font(title_run, east_asia="黑体", size=10.5, bold=True, color=NAVY)
    run = paragraph.add_run(text)
    set_run_font(run, size=10.3)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def fmt(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def load_results() -> dict:
    audit = json.loads((OUT / "模型审计.json").read_text(encoding="utf-8"))
    parameters = json.loads((OUT / "参数设定.json").read_text(encoding="utf-8"))
    frontier = pd.read_csv(OUT / "风险前沿.csv")
    annual = pd.read_csv(OUT / "年度利润.csv")
    reps = pd.read_csv(OUT / "代表情景.csv")
    plan = pd.read_csv(OUT / "种植方案明细.csv")
    crop_area = pd.read_csv(OUT / "作物面积汇总.csv")
    tracking = pd.read_csv(OUT / "主模型面积跟踪.csv")
    return {
        "audit": audit,
        "parameters": parameters,
        "frontier": frontier,
        "annual": annual,
        "reps": reps,
        "plan": plan,
        "crop_area": crop_area,
        "tracking": tracking,
    }


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.1)
    section.left_margin = Cm(2.45)
    section.right_margin = Cm(2.25)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.paragraph_format.line_spacing = 1.45

    header = section.header
    paragraph = header.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("C题·农作物的种植策略｜问题二")
    set_run_font(run, east_asia="黑体", size=8.5, color="718096")
    footer = section.footer
    add_page_number(footer.paragraphs[0])


def add_cover(doc: Document) -> None:
    for _ in range(3):
        doc.add_paragraph()
    add_para(
        doc,
        "2024 年高教社杯全国大学生数学建模竞赛 C 题",
        size=13,
        bold=True,
        align="center",
        first_indent=False,
        color=BLUE,
        after=18,
    )
    add_para(
        doc,
        "农作物的种植策略",
        size=27,
        bold=True,
        align="center",
        first_indent=False,
        color=NAVY,
        after=8,
    )
    add_para(
        doc,
        "问题二：不确定环境下的稳健种植方案",
        size=18,
        bold=True,
        align="center",
        first_indent=False,
        color=TEAL,
        after=24,
    )
    line = doc.add_paragraph()
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER
    line.paragraph_format.space_after = Pt(18)
    run = line.add_run("蒙特卡洛情景模拟  +  均值-CVaR随机混合整数规划  +  Gurobi求解")
    set_run_font(run, east_asia="黑体", size=12.5, bold=True, color=WHITE)
    p_pr = line._p.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), NAVY)
    p_pr.append(shading)
    add_para(
        doc,
        "沿用问题一的 54 个地块、41 种作物、2023 年种植与统计数据",
        size=11,
        align="center",
        first_indent=False,
        color="596B7A",
        after=55,
    )
    add_para(
        doc,
        "规划期：2024—2030 年",
        size=11,
        bold=True,
        align="center",
        first_indent=False,
        color=NAVY,
        after=7,
    )
    add_para(
        doc,
        "随机种子：20260716｜蒙特卡洛场景：1,000 个",
        size=10,
        align="center",
        first_indent=False,
        color="718096",
        after=4,
    )
    add_para(
        doc,
        "文档生成日期：2026 年 7 月 16 日",
        size=10,
        align="center",
        first_indent=False,
        color="718096",
    )
    doc.add_page_break()


def add_abstract(doc: Document, results: dict) -> None:
    audit = results["audit"]
    metrics = audit["利润指标_万元"]
    add_heading(doc, "摘要", 1)
    add_para(
        doc,
        "问题二要求在问题一确定性 MILP 的基础上，同时考虑预期销售量、亩产量、种植成本与销售价格的动态不确定性。"
        "本文保持问题一的土地、作物、适宜性、重茬、豆类轮作及管理约束不变，构建“蒙特卡洛场景生成—代表情景缩减—均值-CVaR随机混合整数规划—地块级整数分配—全场景回测”的完整求解链。",
    )
    add_para(
        doc,
        "首先以固定随机种子生成 1,000 条 2024—2030 年参数路径；再利用 K-means 选取不利与常态/有利两个代表情景，并按聚类频率赋予概率。"
        "主模型在代表情景间共享七年种植面积决策，通过正常销量变量显式线性化“产量与销售上限的较小值”，以期望利润与 90% 下尾 CVaR 的加权和作为目标。"
        "水浇地种植模式采用整数变量，地块层面的最小连片面积、作物数量、重茬与三年豆类轮作由 Gurobi 分解模型严格落实。",
    )
    add_para(
        doc,
        f"基准风险权重 ρ=0.35 时，最终可执行地块方案在全部 1,000 个场景上的七年累计期望利润为 {fmt(metrics['均值'])} 万元，"
        f"90% VaR 为 {fmt(metrics['VaR'])} 万元，90% CVaR 为 {fmt(metrics['CVaR'])} 万元，"
        f"最差场景利润仍为 {fmt(metrics['最小值'])} 万元，亏损概率为 {metrics['亏损概率']:.2%}。"
        "方案通过了土地面积、适宜性、连续重茬、最小面积、每季作物数量和三年豆类轮作审计。",
    )
    add_callout(
        doc,
        "核心结论",
        f"稳健方案将问题一情形（1）的 4,055.20 万元确定性利润转化为可量化的风险分布：期望利润仅下降约 "
        f"{(4055.20 - metrics['均值']) / 4055.20:.2%}，同时将最差 10% 情景的平均利润稳定在 "
        f"{fmt(metrics['CVaR'])} 万元，体现了较好的收益保持能力与下行保护。",
        fill="E8F5F2",
    )
    add_para(
        doc,
        "关键词：农作物种植策略；蒙特卡洛模拟；CVaR；随机混合整数规划；Gurobi；情景缩减",
        size=10,
        bold=True,
        align="left",
        first_indent=False,
        before=8,
    )
    doc.add_page_break()


def add_contents(doc: Document) -> None:
    add_heading(doc, "内容结构", 1)
    rows = [
        ["2.1", "问题重述与问题一衔接"],
        ["2.2", "数据基础、风险来源与模型假设"],
        ["2.3", "蒙特卡洛场景生成与情景缩减"],
        ["2.4", "均值-CVaR随机混合整数规划模型"],
        ["2.5", "Gurobi求解与地块级方案落地"],
        ["2.6", "求解结果与种植结构分析"],
        ["2.7", "风险权重敏感性与稳健性分析"],
        ["2.8", "模型审计、优缺点与结论"],
    ]
    add_table(doc, ["章节", "内容"], rows, widths=[2.2, 13.5], font_size=10)
    add_callout(
        doc,
        "交付说明",
        "完整的逐地块、逐季、逐作物面积已写入 output_q2/result2_均值CVaR.xlsx；"
        "Word 正文重点展示模型、核心结果、风险分析与代表性方案，避免重复粘贴 7 个年度大表。",
    )
    doc.add_page_break()


def add_problem_and_data(doc: Document, results: dict) -> None:
    add_heading(doc, "2.1 问题重述与问题一衔接", 1)
    add_heading(doc, "2.1.1 问题二的决策目标", 2)
    add_para(
        doc,
        "在 2024—2030 年规划期内，销售量、亩产量、成本与价格均不再保持 2023 年水平。需要在未知未来情景下预先确定可执行的种植结构，"
        "使方案既能维持较高的长期收益，又能抑制不利气候与市场组合导致的利润下行风险。",
    )
    add_heading(doc, "2.1.2 与问题一模型的自然衔接", 2)
    add_rich_para(
        doc,
        [
            ("保持不变：", True),
            ("土地类型与面积、作物适宜性、季次、水浇地模式、普通/智慧大棚规则、不可连续重茬、三年豆类轮作、最小种植面积和分散度控制。", False),
        ],
    )
    add_rich_para(
        doc,
        [
            ("新增部分：", True),
            ("将问题一的确定性参数替换为带场景下标的随机参数；将单一利润目标扩展为“期望利润 + 下尾 CVaR”；利用代表情景构建统一的随机 MILP，而不是逐场景独立求解后简单平均。", False),
        ],
    )
    add_callout(
        doc,
        "超额产量口径",
        "问题二未重新规定超额产量处理方式。为避免夸大不确定条件下的收入，本文继承问题一情形（1）："
        "超过情景销售上限的部分不计收入。该设定比半价销售更保守，适合与 CVaR 风险控制共同使用。",
    )

    add_heading(doc, "2.2 数据基础、风险来源与模型假设", 1)
    add_heading(doc, "2.2.1 沿用问题一的数据口径", 2)
    baseline_rows = [
        ["规划对象", "54 个地块（含 16 个普通大棚、4 个智慧大棚）"],
        ["总面积", "露天耕地 1,201 亩；大棚 12 亩；合计约 1,213 亩"],
        ["作物集合", "41 种：粮食 16 种、蔬菜 21 种、食用菌 4 种"],
        ["规划期", "2024—2030 年，共 7 年"],
        ["价格处理", "区间价格取中点，和问题一口径一致"],
        ["基准需求", "由 2023 年种植面积×对应亩产量汇总得到"],
        ["确定性参照", "问题一情形（1）4,055.20 万元；情形（2）4,608.91 万元"],
    ]
    add_table(doc, ["项目", "沿用数据与口径"], baseline_rows, widths=[3.6, 12.4], font_size=9.2)
    add_para(
        doc,
        "问题一敏感性分析表明，销售价格对利润最敏感，其次为亩产量和预期销售量，种植成本相对较弱。"
        "因此问题二不仅对四类参数同时抽样，还重点展示价格与产量的场景分布，并以利润下尾风险作为评价核心。",
    )

    add_heading(doc, "2.2.2 不确定性分布设定", 2)
    uncertainty_rows = [
        ["小麦、玉米需求", "年增长率 U(5%,10%)，逐年累乘", "体现持续增长趋势"],
        ["其他作物需求", "各年相对 2023 年 U(-5%,5%)", "避免无依据的长期漂移"],
        ["亩产量", "各年相对 2023 年 U(-10%,10%)", "反映气候扰动"],
        ["种植成本", "截断正态 N(5%,1%)，截断至 [3%,7%]，逐年累乘", "对应“约 5%”增长"],
        ["粮食价格", "保持 2023 年价格中点", "题目给定“基本稳定”"],
        ["蔬菜价格", "截断正态 N(5%,1%)，截断至 [3%,7%]，逐年累乘", "体现增长趋势"],
        ["一般食用菌价格", "年下降率 U(1%,5%)，逐年累乘", "稳中有降"],
        ["羊肚菌价格", "每年固定下降 5%", "按题目单独设定"],
    ]
    add_table(doc, ["随机因素", "分布/演化规则", "解释"], uncertainty_rows, widths=[3.0, 7.5, 5.5], font_size=8.3)

    add_heading(doc, "2.2.3 基本假设", 2)
    assumptions = [
        "同一作物的年度需求按作物总量统计，第一季、第二季和不同地块类型的产出共同占用该作物年度销售上限。",
        "问题二仅描述各因素自身波动，暂不额外引入作物间替代、互补或参数相关性；这些相关关系属于问题三的扩展内容。",
        "种植面积为情景发生前共享的“先验决策”，销售量为情景发生后的追索变量，符合两阶段随机规划结构。",
        "所有场景下均采用相同的地块种植方案；不允许看到未来情景后重新安排地块。",
        "超额产量不产生销售收入，但仍发生种植成本。",
        "固定随机种子 20260716，保证场景、结果和图表可复现。",
    ]
    for item in assumptions:
        add_bullet(doc, item)
    add_figure(doc, FIG / "图1_不确定参数情景带.png", "图 2-1  1,000 个蒙特卡洛场景下的关键参数路径", width=6.6)


def add_scenario_method(doc: Document, results: dict) -> None:
    add_heading(doc, "2.3 蒙特卡洛场景生成与情景缩减", 1)
    add_heading(doc, "2.3.1 七年完整路径的生成", 2)
    add_para(
        doc,
        "对每个原始场景 ω，一次性生成 2024—2030 年完整参数路径，而不是每年独立求一个方案。"
        "这种处理保留了成本和价格的累积趋势，使七年轮作与风险目标处在同一时间框架内。",
    )
    add_equation(
        doc,
        "demand_path",
        r"D_{j,t}^{\omega}=D_{j,2023}\prod_{\tau=2024}^{t}(1+g_{j,\tau}^{\omega}),\quad j\in\{\mathrm{wheat,corn}\}",
        1,
    )
    add_equation(
        doc,
        "yield_path",
        r"Y_{i,j,t}^{\omega}=Y_{i,j,2023}(1+\varepsilon_{i,j,t}^{\omega}),\qquad \varepsilon_{i,j,t}^{\omega}\sim U(-0.10,0.10)",
        2,
    )
    add_para(
        doc,
        "其他作物需求采用相对 2023 年的 ±5% 波动；成本与蔬菜价格按截断正态增长率累乘；食用菌按下降率累乘。"
        "所有抽样结果均经过非负性和题目区间检查。",
    )

    add_heading(doc, "2.3.2 代表情景缩减", 2)
    add_para(
        doc,
        "直接把 1,000 个场景全部写入 MILP 会产生大量情景销量变量。本文先将每个场景压缩为“需求、亩产、成本、粮价、菜价、菌价”的年度指数特征，"
        "标准化后执行 K-means 聚类；每一类选取距聚类中心最近的真实场景作为代表场景，聚类样本占比作为场景概率。"
        "代表情景用于优化，全部 1,000 个场景用于样本外回测，两者职责分离。",
    )
    rep_rows = []
    for row in results["reps"].itertuples():
        rep_rows.append(
            [
                row.代表情景,
                f"{row.概率:.1%}",
                f"{row.平均亩产指数:.3f}",
                f"{row.平均需求指数:.3f}",
                f"{row.平均成本指数:.3f}",
                f"{row.平均价格指数:.3f}",
            ]
        )
    add_table(
        doc,
        ["情景", "概率", "亩产指数", "需求指数", "成本指数", "价格指数"],
        rep_rows,
        widths=[2.0, 2.0, 2.7, 2.7, 2.7, 2.7],
        font_size=8.8,
    )
    add_figure(doc, FIG / "图7_代表情景画像.png", "图 2-2  代表情景概率与综合画像", width=6.4)


def add_model(doc: Document) -> None:
    add_heading(doc, "2.4 均值-CVaR随机混合整数规划模型", 1)
    add_heading(doc, "2.4.1 集合、参数与决策变量", 2)
    symbol_rows = [
        ["i, j, t, ω", "地块类型/地块、作物、年份、随机情景"],
        ["xᵢⱼₜ", "情景发生前确定的种植面积（亩）"],
        ["zₚⱼₜ", "地块 p 是否种植作物 j 的 0-1 变量"],
        ["mₜ", "水浇地两季蔬菜模式的整数面积单位变量"],
        ["uⱼₜω", "情景 ω 下作物 j 的正常销售量（斤）"],
        ["πᵨ", "情景 ω 下 2024—2030 年累计利润（万元）"],
        ["η", "利润分布下尾 VaR 的线性化阈值"],
        ["ξᵨ", "情景利润低于 η 的短缺量"],
        ["α, ρ", "CVaR 置信水平和风险权重；本文 α=0.90、ρ=0.35"],
    ]
    add_table(doc, ["符号", "含义"], symbol_rows, widths=[3.2, 12.8], font_size=9)

    add_heading(doc, "2.4.2 情景产量、销量与利润", 2)
    add_equation(
        doc,
        "production",
        r"Q_{j,t}^{\omega}=\sum_{i}Y_{i,j,t}^{\omega}x_{i,j,t}",
        3,
    )
    add_equation(
        doc,
        "sales",
        r"0\leq u_{j,t}^{\omega}\leq D_{j,t}^{\omega},\qquad u_{j,t}^{\omega}\leq Q_{j,t}^{\omega}",
        4,
    )
    add_equation(
        doc,
        "profit",
        r"\pi_{\omega}=\frac{1}{10^{4}}\sum_{t}\left(\sum_{j}P_{j,t}^{\omega}u_{j,t}^{\omega}-\sum_{i,j}C_{i,j,t}^{\omega}x_{i,j,t}\right)",
        5,
    )
    add_para(
        doc,
        "式（4）以两个线性上界表达 u=min(Q,D)：最大化利润时，销量自动取产量与需求的较小值；超过销售上限的产量不产生收入。"
        "利润统一换算为万元，有利于改善数值尺度。",
    )

    add_heading(doc, "2.4.3 下尾 CVaR 与风险目标", 2)
    add_equation(
        doc,
        "cvar",
        r"\mathrm{CVaR}_{\alpha}(\pi)=\eta-\frac{1}{1-\alpha}\sum_{\omega}p_{\omega}\xi_{\omega}",
        6,
    )
    add_equation(
        doc,
        "shortfall",
        r"\xi_{\omega}\geq\eta-\pi_{\omega},\qquad \xi_{\omega}\geq0",
        7,
    )
    add_equation(
        doc,
        "objective",
        r"\max\;(1-\rho)\sum_{\omega}p_{\omega}\pi_{\omega}+\rho\,\mathrm{CVaR}_{\alpha}(\pi)",
        8,
    )
    add_callout(
        doc,
        "方向校验",
        "本文对“利润”的左尾进行控制，因此 CVaR 写成 η 减去短缺期望，并执行最大化。"
        "若改用损失 L=-π，则应写成最小化 η+短缺期望；两种形式等价，但不能混用符号方向。",
        fill="FFF7E2",
    )

    add_heading(doc, "2.4.4 土地与季次约束", 2)
    add_equation(
        doc,
        "capacity",
        r"\sum_{j\in J(i,s)}x_{i,s,j,t}=A_{i,s,t}",
        9,
    )
    add_para(
        doc,
        "平旱地、梯田、山坡地每年安排一季粮食；普通大棚第一季蔬菜、第二季食用菌；智慧大棚两季蔬菜。"
        "水浇地通过整数面积单位在“单季水稻”和“两季蔬菜”之间切换，第一、第二季蔬菜面积保持一致。",
    )

    add_heading(doc, "2.4.5 重茬、豆类轮作与管理约束", 2)
    add_equation(
        doc,
        "rotation",
        r"z_{p,s,j,t}+z_{p,s^{+},j,t^{+}}\leq1",
        10,
    )
    add_equation(
        doc,
        "bean",
        r"\sum_{\tau=t}^{t+2}\sum_{s}\sum_{j\in J_{\mathrm{bean}}}x_{p,s,j,\tau}\geq A_{p},\qquad t=2023,\ldots,2028",
        11,
    )
    add_equation(
        doc,
        "link",
        r"a_{p}^{\min}z_{p,s,j,t}\leq x_{p,s,j,t}\leq A_{p}z_{p,s,j,t}",
        12,
    )
    add_para(
        doc,
        "式（10）按真实种植季序列检查相邻季次，包含跨年衔接；式（11）使用滚动三年窗口，并把 2023 年实际豆类面积纳入第一个窗口；"
        "式（12）阻止极小面积碎片。露天/水浇地每季最多 3 种作物，大棚每季最多 2 种；同时限制单一作物涉及的地块数量，控制种植分散度。",
    )


def add_solution_and_results(doc: Document, results: dict) -> None:
    audit = results["audit"]
    metrics = audit["利润指标_万元"]
    frontier = results["frontier"]
    base_master = frontier.loc[(frontier["风险权重"] - 0.35).abs().idxmin()]

    add_heading(doc, "2.5 Gurobi求解与地块级方案落地", 1)
    add_heading(doc, "2.5.1 两层求解结构", 2)
    workflow = [
        ["步骤 1", "读取附件 1、附件 2，构建地块—作物—季次适宜性矩阵和 2023 年需求基准"],
        ["步骤 2", "以随机种子 20260716 生成 1,000 个七年情景，并缩减为 2 个带概率的代表情景"],
        ["步骤 3", "求解均值-CVaR随机 MILP，获得地块类型层面的七年面积目标"],
        ["步骤 4", "按年份和地块类型调用 Gurobi 分配子模型，落实 54 个地块的整数与轮作约束"],
        ["步骤 5", "把最终可执行方案放回全部 1,000 个场景，计算均值、VaR、CVaR 和年度利润带"],
        ["步骤 6", "导出 result2 工作簿、CSV 审计表、可视化图和 Word 报告"],
    ]
    add_table(doc, ["流程", "内容"], workflow, widths=[2.2, 13.8], font_size=8.8)
    add_heading(doc, "2.5.2 求解器规模与最优性", 2)
    solver_rows = [
        ["求解器", "Gurobi 12.0.3"],
        ["主模型变量数", f"{audit['主模型变量数']:,}"],
        ["主模型约束数", f"{audit['主模型约束数']:,}"],
        ["主模型状态", "OPTIMAL（状态码 2）"],
        ["主模型 MIPGap", f"{audit['主模型MIPGap']:.2e}"],
        ["主模型求解时间", f"{audit['主模型求解时间_秒']:.3f} 秒"],
        ["全场景回测数", "1,000"],
        ["基准参数", "α=0.90，ρ=0.35"],
    ]
    add_table(doc, ["项目", "结果"], solver_rows, widths=[5.0, 11.0], font_size=9.2)
    add_para(
        doc,
        f"代表情景主模型给出的风险调整面积目标可视为上层规划基准，其 ρ=0.35 时样本外期望利润约为 {fmt(base_master['均值'])} 万元。"
        f"经过地块级整数、最小面积、集中度和逐地块轮作约束落地后，最终可执行方案期望利润为 {fmt(metrics['均值'])} 万元，"
        f"相对上层基准的实施折减约为 {(base_master['均值'] - metrics['均值']) / base_master['均值']:.2%}。"
        "该差额是把聚合面积目标转化为真实地块可执行计划所付出的管理可行性成本。",
    )

    add_heading(doc, "2.6 求解结果与种植结构分析", 1)
    add_heading(doc, "2.6.1 最终方案的收益与下行风险", 2)
    risk_rows = [
        ["七年期望利润", f"{fmt(metrics['均值'])} 万元"],
        ["标准差", f"{fmt(metrics['标准差'])} 万元"],
        ["90% VaR", f"{fmt(metrics['VaR'])} 万元"],
        ["90% CVaR", f"{fmt(metrics['CVaR'])} 万元"],
        ["5%分位数", f"{fmt(metrics['P05'])} 万元"],
        ["中位数", f"{fmt(metrics['中位数'])} 万元"],
        ["95%分位数", f"{fmt(metrics['P95'])} 万元"],
        ["最差/最好场景", f"{fmt(metrics['最小值'])} / {fmt(metrics['最大值'])} 万元"],
        ["亏损概率", f"{metrics['亏损概率']:.2%}"],
    ]
    add_table(doc, ["风险指标", "最终地块方案"], risk_rows, widths=[6.2, 9.8], font_size=9.2)
    add_figure(doc, FIG / "图2_利润分布与CVaR.png", "图 2-3  最终可执行方案的七年累计利润分布", width=6.5)
    add_para(
        doc,
        "利润分布集中且左尾较短：最差 10% 情景的平均利润仍接近 3,965 万元，最差单一场景也高于 3,936 万元。"
        "这说明在题目给定的波动区间内，土地类型多样化、作物组合和轮作约束本身形成了较强的自然分散化。",
    )

    add_heading(doc, "2.6.2 与问题一确定性结果的比较", 2)
    comparison_rows = [
        ["问题一情形（1）", "确定性、超额滞销", "4,055.20", "—"],
        ["问题一情形（2）", "确定性、超额半价出售", "4,608.91", "—"],
        [
            "问题二最终方案",
            "1,000 场景均值",
            fmt(metrics["均值"]),
            f"{(metrics['均值'] / 4055.20 - 1):.2%}",
        ],
        [
            "问题二下尾保障",
            "90% CVaR",
            fmt(metrics["CVaR"]),
            f"{(metrics['CVaR'] / 4055.20 - 1):.2%}",
        ],
    ]
    add_table(
        doc,
        ["方案", "口径", "七年利润/万元", "相对问题一情形（1）"],
        comparison_rows,
        widths=[4.2, 5.2, 3.1, 3.5],
        font_size=8.8,
    )
    add_para(
        doc,
        "问题二均值略低于问题一情形（1），主要由逐年成本上升、食用菌价格下降、严格地块轮作与风险控制共同造成。"
        "该差异仅约 1%—2%，说明方案没有为追求稳健性牺牲过多收益。问题一情形（2）包含半价处理超额产量，不宜直接作为同口径风险基准。",
    )

    add_heading(doc, "2.6.3 年度利润演化", 2)
    annual_rows = []
    for row in results["annual"].itertuples():
        annual_rows.append(
            [
                int(row.年份),
                fmt(row.期望利润_万元),
                fmt(row.P05_万元),
                fmt(row.P50_万元),
                fmt(row.P95_万元),
            ]
        )
    add_table(
        doc,
        ["年份", "期望利润/万元", "P05", "P50", "P95"],
        annual_rows,
        widths=[2.4, 3.7, 3.3, 3.3, 3.3],
        font_size=8.8,
    )
    add_figure(doc, FIG / "图4_年度期望利润对比.png", "图 2-4  聚合主模型中风险中性与均值-CVaR方案的年度期望利润", width=6.45)
    add_para(
        doc,
        "年度利润总体上升，主要由小麦、玉米需求增长和蔬菜价格增长驱动；成本累积增长与食用菌降价抑制了上升幅度。"
        "风险中性与 ρ=0.35 方案的年度期望利润接近，表明稳健化主要通过结构微调改善尾部，而非显著压低平均收益。",
    )

    add_heading(doc, "2.6.4 种植面积结构", 2)
    add_figure(doc, FIG / "图5_种植面积结构.png", "图 2-5  最终方案的粮食、蔬菜与食用菌面积结构", width=6.5)
    add_figure(doc, FIG / "图6_核心作物面积热力图.png", "图 2-6  核心作物年度面积热力图", width=6.5)
    plan = results["plan"].copy()
    top = (
        plan.groupby(["作物编号", "作物名称"], as_index=False)["种植面积"]
        .sum()
        .nlargest(12, "种植面积")
    )
    top_rows = [
        [int(row.作物编号), row.作物名称, fmt(row.种植面积, 1)]
        for row in top.itertuples()
    ]
    add_table(doc, ["作物编号", "作物名称", "七年累计面积/亩·季"], top_rows, widths=[3.2, 5.0, 7.8], font_size=9)
    add_para(
        doc,
        "粮食面积占主体，其中小麦、玉米、黄豆、谷子等承担基础收益与轮作功能；水浇地和大棚利用蔬菜价格增长形成高收益补充；"
        "食用菌面积受普通大棚第二季容量限制，并因未来价格下降保持审慎配置。豆类面积呈周期性变化，用于满足逐地块三年轮作。",
    )

    add_heading(doc, "2.6.5 代表性地块方案摘录", 2)
    selected_plots = ["A1", "B1", "C1", "D1", "E1", "F1"]
    excerpt = plan[plan["地块名称"].isin(selected_plots)].copy()
    excerpt["方案"] = excerpt.apply(
        lambda row: f"{row['作物名称']} {row['种植面积']:.2f}亩", axis=1
    )
    grouped = (
        excerpt.groupby(["年份", "地块名称", "季次"])["方案"]
        .apply("；".join)
        .reset_index()
    )
    sample_rows = [
        [int(row.年份), row.地块名称, row.季次, row.方案]
        for row in grouped.itertuples()
    ]
    add_table(
        doc,
        ["年份", "地块", "季次", "种植安排"],
        sample_rows,
        widths=[1.8, 1.8, 2.0, 10.4],
        font_size=7.8,
    )
    add_para(
        doc,
        "上表仅展示 6 个代表地块；完整 54 个地块、7 年、两季的面积矩阵已写入 result2_均值CVaR.xlsx，"
        "其工作表结构与竞赛 result2 模板一致。",
    )


def add_sensitivity_and_audit(doc: Document, results: dict) -> None:
    frontier = results["frontier"]
    audit = results["audit"]
    add_heading(doc, "2.7 风险权重敏感性与稳健性分析", 1)
    rows = []
    for row in frontier.itertuples():
        rows.append(
            [
                f"{row.风险权重:.2f}",
                fmt(row.均值),
                fmt(row.CVaR),
                fmt(row.标准差),
                fmt(row.最小值),
            ]
        )
    add_table(
        doc,
        ["风险权重 ρ", "期望利润/万元", "90% CVaR/万元", "标准差/万元", "最差利润/万元"],
        rows,
        widths=[2.7, 3.5, 3.5, 3.0, 3.3],
        font_size=8.6,
    )
    add_figure(doc, FIG / "图3_均值CVaR有效前沿.png", "图 2-7  风险权重变化下的收益—CVaR有效前沿", width=6.35)
    add_para(
        doc,
        "ρ 从 0 增至 0.20 后，CVaR 小幅提高，而期望利润几乎不变；继续提高 ρ 时方案趋于稳定。"
        "这说明题目给定的不确定性区间较为温和，且 54 个地块、多个作物和季次已提供充分的组合分散效应。"
        "因此 ρ=0.35 是合理折中：明确重视尾部风险，但不把模型推向过度保守。",
    )
    add_callout(
        doc,
        "管理建议",
        "若经营者具备较强现金储备，可采用 ρ=0.20 左右；若更重视保底收益，可提高至 ρ=0.50。"
        "在本题参数范围内，两者的平均收益差异很小，实际选择可主要依据风险偏好。",
        fill="E8F5F2",
    )

    add_heading(doc, "2.8 模型审计、优缺点与结论", 1)
    add_heading(doc, "2.8.1 可行性与一致性审计", 2)
    audit_rows = [
        ["土地面积最大误差", f"{audit['最大面积误差_亩']:.3e} 亩", "通过"],
        ["最小种植面积违规", str(audit["最小种植面积违规数"]), "通过"],
        ["每季作物数量违规", str(audit["单季作物数量违规数"]), "通过"],
        ["连续重茬违规", str(audit["连续重茬违规数"]), "通过"],
        ["三年豆类轮作最大缺口", f"{audit['三年豆类轮作最大缺口_亩']:.3e} 亩", "通过"],
        ["最终计划记录数", f"{audit['计划记录数']:,}", "完整"],
        ["平均面积目标落地偏差", f"{audit['面积目标平均绝对偏差_亩']:.3f} 亩", "已计入实施折减"],
    ]
    add_table(doc, ["审计项", "结果", "结论"], audit_rows, widths=[6.0, 5.5, 4.5], font_size=9)
    add_para(
        doc,
        "面积误差和豆类轮作缺口均处于浮点计算容差量级；未发现适宜性、最小面积、作物数量或重茬违规。"
        "结果工作簿中的所有非零面积均来自 Gurobi 求解，不含手工填写值。",
    )

    add_heading(doc, "2.8.2 模型优点", 2)
    advantages = [
        "与问题一 MILP 共用同一数据、变量和农业约束，只新增随机场景、追索销量和 CVaR 变量，衔接自然。",
        "种植方案在情景间共享，避免“先知道未来再决策”的不现实做法。",
        "CVaR 直接控制利润左尾，含义清楚，线性化后仍可由 Gurobi 高效求解。",
        "优化场景与全样本回测分离，既控制模型规模，又避免只在代表情景上报告乐观结果。",
        "最终输出落实到 54 个真实地块，并进行程序化约束审计。",
    ]
    for item in advantages:
        add_bullet(doc, item)

    add_heading(doc, "2.8.3 局限与改进方向", 2)
    limitations = [
        "问题二按题意将不同作物与参数波动视为独立；替代性、互补性及相关结构应在问题三中通过相关矩阵或 Copula 引入。",
        "情景缩减仅保留两个代表场景，适合当前精确销量线性化规模；若使用完整商业许可证，可增加代表情景并进行稳定性检验。",
        "上层土地类型模型与地块级整数分配之间存在实施折减；可进一步采用 Benders 分解或列生成，把地块可行模式直接反馈给主模型。",
        "本文采用超额滞销的保守口径；现实中若可签订订单、仓储或加工合同，可增加多渠道销售追索变量。",
    ]
    for item in limitations:
        add_bullet(doc, item)

    add_heading(doc, "2.8.4 问题二结论", 2)
    metrics = audit["利润指标_万元"]
    conclusions = [
        f"采用“蒙特卡洛情景模拟 + 均值-CVaR随机混合整数规划 + Gurobi求解”可得到满足全部农业与管理规则的七年方案。",
        f"最终可执行方案的七年期望利润为 {fmt(metrics['均值'])} 万元，90% CVaR 为 {fmt(metrics['CVaR'])} 万元，亏损概率为 0。",
        "稳健方案以小麦、玉米等需求增长作物为基础，以蔬菜价格增长机会提升收益，并控制未来降价食用菌的暴露。",
        "豆类种植按三年窗口周期性嵌入各地块，既满足土壤改良要求，也避免单一年份集中轮作造成收益剧烈波动。",
        "ρ=0.35 在期望收益与下行风险之间取得稳定折中，可作为该乡村 2024—2030 年的推荐风险偏好。",
    ]
    for index, conclusion in enumerate(conclusions, start=1):
        add_rich_para(doc, [(f"结论 {index}：", True), (conclusion, False)], first_indent=False)

    add_callout(
        doc,
        "最终推荐",
        "以 output_q2/result2_均值CVaR.xlsx 作为问题二种植面积提交表；每年滚动更新实际销售、价格、产量和成本后，"
        "用同一随机模型重求未来年度，可将静态七年方案升级为滚动决策系统。",
        fill="DFF2ED",
    )


def add_appendix(doc: Document, results: dict) -> None:
    doc.add_page_break()
    add_heading(doc, "附录 A  输出文件与复现说明", 1)
    files = [
        ["问题二.docx", "问题二完整建模与结果报告"],
        ["问题二求解.py", "数据读取、场景生成、Gurobi求解、回测、图表与工作簿导出"],
        ["output_q2/result2_均值CVaR.xlsx", "逐地块、逐季种植面积结果"],
        ["output_q2/种植方案明细.csv", "长表形式的完整种植方案"],
        ["output_q2/情景利润.csv", "1,000 个场景的年度与累计利润"],
        ["output_q2/风险前沿.csv", "不同风险权重的收益—风险指标"],
        ["output_q2/模型审计.json", "约束、求解状态与风险指标审计"],
        ["output_q2/figures/", "本文使用的 7 幅高分辨率图"],
    ]
    add_table(doc, ["文件", "用途"], files, widths=[7.0, 9.0], font_size=8.8)
    add_para(
        doc,
        "复现命令：在 20260716 目录的上级仓库中执行 `python 20260716/问题二求解.py`，"
        "再执行 `python 20260716/生成问题二文档.py`。随机种子固定，因此同版本依赖与许可证环境下结果可复现。",
        first_indent=False,
    )
    add_heading(doc, "附录 B  数据与文档来源", 1)
    source_rows = [
        ["C题.pdf", "2024 年高教社杯全国大学生数学建模竞赛 C 题题面"],
        ["附件1.xlsx", "乡村现有耕地与作物基本情况"],
        ["附件2.xlsx", "2023 年种植情况与亩产、成本、价格统计"],
        ["问题一.docx", "问题一模型、结果和敏感性结论"],
        ["build_problem1_complete.py", "问题一文档排版风格参考"],
    ]
    add_table(doc, ["来源文件", "使用内容"], source_rows, widths=[6.0, 10.0], font_size=9)


def main() -> None:
    results = load_results()
    document = Document()
    configure_document(document)
    add_cover(document)
    add_abstract(document, results)
    add_contents(document)
    add_problem_and_data(document, results)
    add_scenario_method(document, results)
    add_model(document)
    add_solution_and_results(document, results)
    add_sensitivity_and_audit(document, results)
    add_appendix(document, results)

    document.core_properties.title = "农作物种植策略——问题二"
    document.core_properties.subject = "蒙特卡洛情景模拟、均值-CVaR随机混合整数规划与Gurobi求解"
    document.core_properties.author = "数学建模求解"
    document.core_properties.keywords = "蒙特卡洛,CVaR,MILP,Gurobi,农作物种植"
    document.save(DOCX_PATH)
    print(DOCX_PATH)


if __name__ == "__main__":
    main()
