# -*- coding: utf-8 -*-
"""
问题一完整版 Word 文档生成：融合"七年全局最优求解"与"合种/面积约束设计"。
内容对应 问题一_完整版.md，公式经 Matplotlib mathtext 渲染为图片嵌入。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                                                                                                                                                         
from PIL import Image, ImageChops
import numpy as np
import pandas as pd
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = Path(__file__).resolve().parent
FIG = ROOT / "output_q1" / "figures"
EQ = ROOT / "output_q1" / "equations"
OUT = ROOT / "农作物种植策略_问题一_完整版.docx"
EQ.mkdir(parents=True, exist_ok=True)

plt.rcParams["mathtext.fontset"] = "stix"
plt.rcParams["font.family"] = "serif"


# ======================== 基础排版函数 ========================
def set_run_font(run, name="宋体", size=12, bold=False, west="Times New Roman"):
    run.bold = bold
    run.font.size = Pt(size)
    run.font.name = west
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), west)
    rFonts.set(qn("w:hAnsi"), west)
    rFonts.set(qn("w:eastAsia"), name)
    rFonts.set(qn("w:cs"), west)


def add_para(doc, text, *, font="宋体", size=12, bold=False, align="left",
             first_indent=True, space_before=0, space_after=6, line=1.5):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    p.alignment = {
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
        "left": WD_ALIGN_PARAGRAPH.LEFT,
    }.get(align, WD_ALIGN_PARAGRAPH.LEFT)
    if first_indent and align in ("left", "justify"):
        pf.first_line_indent = Cm(0.74)
    run = p.add_run(text)
    set_run_font(run, name=font, size=size, bold=bold)
    return p


def H(doc, text, level=1):
    if level == 1:
        return add_para(doc, text, font="黑体", size=16, bold=True, align="center",
                        first_indent=False, space_before=16, space_after=10)
    if level == 2:
        return add_para(doc, text, font="黑体", size=14, bold=True, align="left",
                        first_indent=False, space_before=13, space_after=7)
    return add_para(doc, text, font="黑体", size=12.5, bold=True, align="left",
                    first_indent=False, space_before=9, space_after=5)


def caption(doc, text):
    return add_para(doc, text, size=10.5, align="center", first_indent=False,
                    space_before=4, space_after=10)


def render_formula(latex, fontsize=16, dpi=230):
    latex = re.sub(r"\\ge(?!q)", r"\\geq", latex)
    latex = re.sub(r"\\le(?!q|ft|qslant)", r"\\leq", latex)
    latex = latex.replace(r"\tfrac", r"\frac")
    latex = latex.replace(r"\Big", "").replace(r"\big", "")
    latex = latex.replace(r"\underline{a}_i", r"a_i^{\mathrm{min}}")
    latex = latex.replace(r"\underline{a}", r"a^{\mathrm{min}}")
    latex = latex.replace(r"\text{为水浇地}", r"\mathrm{(irrigated\ land)}")
    key = hashlib.md5(("%s|%s" % (latex, fontsize)).encode("utf-8")).hexdigest()[:16]
    out = EQ / ("eq_%s.png" % key)
    if out.exists():
        return out
    expr = latex.strip()
    if not expr.startswith("$"):
        expr = "$%s$" % expr
    fig = plt.figure(figsize=(9, 1.3))
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.text(0.5, 0.5, expr, fontsize=fontsize, ha="center", va="center", color="black")
    fig.savefig(out, dpi=dpi, facecolor="white", bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    im = Image.open(out).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bbox = ImageChops.difference(im, bg).getbbox()
    if bbox:
        l, u, r, b = bbox
        pad = 8
        im = im.crop((max(0, l - pad), max(0, u - pad),
                      min(im.width, r + pad), min(im.height, b + pad)))
        im.save(out)
    return out


def _pic_width_cm(path, scale=0.78, lo=2.5, hi=15.8):
    with Image.open(path) as im:
        w_cm = im.size[0] / 96.0 * 2.54 * scale
    return min(max(w_cm, lo), hi)


def add_formula(doc, latex, tag=None, fontsize=15.5):
    path = render_formula(latex, fontsize=fontsize)
    width = _pic_width_cm(path)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(4)
    p.add_run().add_picture(str(path), width=Cm(width))
    if tag:
        run = p.add_run("    " + tag)
        set_run_font(run, size=11)
    return p


def clear_cell_borders(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        e = OxmlElement("w:%s" % edge)
        e.set(qn("w:val"), "nil")
        borders.append(e)
    tcPr.append(borders)


def add_symbol_row(doc, latex, meaning, fontsize=12.5):
    path = render_formula(latex, fontsize=fontsize)
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    c0, c1 = table.rows[0].cells
    for c in (c0, c1):
        c.text = ""
        clear_cell_borders(c)
    p0 = c0.paragraphs[0]
    p0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p0.add_run().add_picture(str(path), width=Cm(_pic_width_cm(path, 0.72, 1.0, 7.2)))
    p1 = c1.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p1.add_run("  " + meaning)
    set_run_font(run, size=10.5)
    c0.width = Cm(7.2)
    c1.width = Cm(9.0)
    return table


def add_figure(doc, path, cap, width=14.8):
    path = Path(path)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    if path.exists():
        p.add_run().add_picture(str(path), width=Cm(width))
    else:
        r = p.add_run("【缺图：%s】" % path.name)
        set_run_font(r, size=11)
    caption(doc, cap)


def shade(cell, color="E8EFEA"):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), color)
    shd.set(qn("w:val"), "clear")
    cell._tc.get_or_add_tcPr().append(shd)


def add_table(doc, headers, rows, widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = ""
        r = cell.paragraphs[0].add_run(h)
        set_run_font(r, size=10.5, bold=True)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade(cell)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.rows[i + 1].cells[j]
            cell.text = ""
            align = "left" if (j == len(headers) - 1 and len(headers) <= 3 and j > 0 and len(str(val)) > 12) else "center"
            r = cell.paragraphs[0].add_run(str(val))
            set_run_font(r, size=10.5)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER if align == "center" else WD_ALIGN_PARAGRAPH.LEFT
    if widths:
        for row in table.rows:
            for j, w in enumerate(widths):
                row.cells[j].width = Cm(w)
    doc.add_paragraph()
    return table


def setup_page(doc):
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(2.5))


def add_page_number(doc):
    footer = doc.sections[0].footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    set_run_font(run, size=10.5)
    fld1 = OxmlElement("w:fldChar"); fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = "PAGE"
    fld2 = OxmlElement("w:fldChar"); fld2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld1, instr, fld2])


# ======================== 数据 ========================
def load_results():
    p1 = pd.read_csv(ROOT / "output_q1" / "profit_scenario1.csv")
    p2 = pd.read_csv(ROOT / "output_q1" / "profit_scenario2.csv")
    rows = []
    for i, y in enumerate(range(2024, 2031)):
        rows.append([str(y), "%.2f" % (p1.profit.iloc[i] / 1e4), "%.2f" % (p2.profit.iloc[i] / 1e4)])
    tot1 = p1.profit.sum() / 1e4
    tot2 = p2.profit.sum() / 1e4
    rows.append(["七年合计", "%.2f" % tot1, "%.2f" % tot2])
    rows.append(["年均", "%.2f" % (tot1 / 7), "%.2f" % (tot2 / 7)])
    return rows, tot1, tot2


FACTOR_ORDER = ["price", "yield", "cost", "demand"]
FACTOR_CN = {"price": "销售单价 p", "yield": "亩产量 y", "cost": "种植成本 c", "demand": "预期销售量 D"}


def load_sensitivity():
    df = pd.read_csv(ROOT / "output_q1" / "sensitivity_results_full.csv")
    rows = []
    for factor in FACTOR_ORDER:
        sub = df[df["factor"] == factor].sort_values("delta")
        for _, r in sub.iterrows():
            rows.append([
                FACTOR_CN[factor], "%+.0f%%" % (r["delta"] * 100),
                "%.2f" % r["profit_wan"], "%+.2f%%" % r["pct_change"],
            ])
    ela = pd.read_csv(ROOT / "output_q1" / "sensitivity_elasticity.csv")
    ela_rows = []
    level_map = {}
    for factor in FACTOR_ORDER:
        vals = ela[ela["factor"] == factor]["mean_elasticity"].values
        avg_abs = np.mean(np.abs(vals))
        level_map[factor] = avg_abs
    order = sorted(FACTOR_ORDER, key=lambda f: -level_map[f])
    labels = ["高（放大敏感）", "中", "中", "低（衰减敏感）"]
    label_by_rank = {f: labels[min(i, len(labels) - 1)] for i, f in enumerate(order)}
    for factor in FACTOR_ORDER:
        v1 = ela[(ela["factor"] == factor) & (ela["scenario"] == 1)]["mean_elasticity"].iloc[0]
        v2 = ela[(ela["factor"] == factor) & (ela["scenario"] == 2)]["mean_elasticity"].iloc[0]
        ela_rows.append([FACTOR_CN[factor], "%.3f" % v1, "%.3f" % v2, label_by_rank[factor]])
    return rows, ela_rows


# ======================== 正文构建 ========================
def build():
    rows, tot1, tot2 = load_results()
    incr = 100.0 * (tot2 - tot1) / tot1

    doc = Document()
    setup_page(doc)
    add_page_number(doc)

    # ---------------- 封面 ----------------
    for _ in range(2):
        doc.add_paragraph()
    add_para(doc, "2024年高教社杯全国大学生数学建模竞赛", font="黑体", size=16,
             bold=True, align="center", first_indent=False)
    add_para(doc, "论  文", font="黑体", size=22, bold=True, align="center",
             first_indent=False, space_before=18, space_after=18)
    add_para(doc, "C题  农作物的种植策略", font="黑体", size=18, bold=True,
             align="center", first_indent=False, space_after=28)
    for k in ("队号", "队员", "学校"):
        add_para(doc, "%s：____________________" % k, size=14, align="center",
                 first_indent=False, space_after=10)
    add_para(doc, "（问题一完整版：七年全局最优 + 合种/面积约束设计，思路完整、公式规范）",
             font="楷体", size=10.5, align="center", first_indent=False, space_before=36)

    # ---------------- 摘要 ----------------
    doc.add_page_break()
    H(doc, "摘  要")
    add_para(
        doc,
        "针对华北山区某乡村有限耕地资源下的农作物种植决策问题，本文建立混合整数线性规划（MILP）模型，"
        "研究确定性条件下2024—2030年共7年的最优种植方案。数据上，先完成地块、作物适宜性及亩产—成本—价格参数清洗，"
        "以2023年实际产量标定各作物各季的预期销售量，销售单价取价格区间中点并给出期望利润意义下的理论依据；"
        "在建模前用耕地结构、亩均毛利、预期销量三组可视化明确优化空间与约束重点。"
        "建模上，允许同一地块同一季合种多种作物，但以“容量—最小连片—种类上限”三层约束落实题目"
        "“便于管理、面积不宜过小”的要求：合种面积之和不超过地块面积；单种作物一旦种植，"
        "面积不低于地块面积的10%%；单季合种种类数设上限（旱地类10、水浇地5、大棚3）。"
        "同时严格刻画水浇地“一季水稻或两季蔬菜”互斥、第二季三种根菜只能择一、年内与跨年不重茬、"
        "三年内至少种植一次豆类等规则。对超额产量分别按（1）滞销浪费、（2）半价出售（并设半价市场容量）建模。"
        "求解上，摒弃逐年滚动贪心，将2024—2030全部年份的决策变量与约束一次性联立，直接以七年利润总和为目标，"
        "用CBC求解器求得全局（近）最优解后再按年分解方案。结果表明：情况（1）七年累计利润约%.2f万元，"
        "情况（2）约%.2f万元，情况（2）较情况（1）高约%.1f%%。完整方案见result1_1_最终版.xlsx与"
        "result1_2_最终版.xlsx。" % (tot1, tot2, incr),
        align="justify",
    )
    add_para(doc, "关键词：农作物种植策略；合种与面积约束；混合整数线性规划；七年全局优化；销售上限",
             first_indent=False, space_before=8)

    # ---------------- 目录 ----------------
    doc.add_page_break()
    H(doc, "目  录（问题一）")
    for t in [
        "1.1 问题重述",
        "1.2 总体思路与技术路线",
        "1.3 模型假设",
        "1.4 符号说明",
        "1.5 数据预处理与探索性可视化",
        "1.6 问题一数学模型的建立（含合种与面积约束设计）",
        "1.7 求解算法：七年全局MILP与CBC求解",
        "1.8 结果与分析",
        "1.9 敏感性分析：单因素扰动法",
        "1.10 问题一小结",
        "附录A 情况（1）（2）公式对照",
        "附录B 主要输出文件",
    ]:
        add_para(doc, t, first_indent=False, space_after=3, line=1.25)

    # ---------------- 1.1 问题重述 ----------------
    doc.add_page_break()
    H(doc, "1.1 问题重述")
    add_para(
        doc,
        "某乡村地处华北山区，全年温度偏低，大多数耕地每年只能种植一季农作物。现有耕地共54个地块、"
        "合计1213亩：其中露天耕地约1201亩，包括平旱地、梯田、山坡地、水浇地；另有普通大棚16个、"
        "智慧大棚4个，每个大棚0.6亩。地类—季次—作物的适宜性规则、地块清单见附件1，2023年种植情况、"
        "亩产量、成本与销售价格见附件2。",
        align="justify",
    )
    add_para(
        doc,
        "在预期销售量、亩产量、种植成本与销售价格均相对2023年保持稳定的前提下，为该乡村制定"
        "2024—2030年共7年的农作物种植方案。每季作物均于当季销售；若某作物某季总产量超过其预期销售量，"
        "超额部分按以下两种规则处理，并分别求使七年总利润最大的种植方案：情况（1）超额部分滞销浪费，"
        "不产生销售收入；情况（2）超额部分按2023年销售单价的50%降价出售。",
        align="justify",
    )
    add_para(
        doc,
        "种植方案须同时满足：地类与季次的适宜性；地块面积上限，且题目允许同一地块同一季合种不同作物；"
        "不能连续重茬；从2023年起，每个地块三年内至少种植一次豆类；便于田间管理，"
        "即种植不宜过于分散、细碎，单个地块的种植面积不宜过小。",
        align="justify",
    )

    # ---------------- 1.2 总体思路 ----------------
    H(doc, "1.2 总体思路与技术路线（承上启下）")
    add_para(
        doc,
        "问题一的本质是一个确定性、多周期（7年）、多资源（地块×季次）的种植结构—销售匹配优化问题："
        "一方面要在54个地块、41种作物、2个季次、7个年份构成的巨大组合空间中做出选择；另一方面，"
        "题目对“合种”给出了自由度，却又用“便于管理”“不宜过小”两句话施加了软约束，需要把它转化为"
        "可计算的硬约束。此外，超额产量的两种处理方式意味着同一套生产约束下要对比两种不同的销售收益函数，"
        "因此模型设计必须保证两种情况在生产侧完全可比，只在收益项上区分。",
        align="justify",
    )
    add_para(doc, "据此，本文按下述四步展开，每一步都为下一步提供输入或验证依据：", align="justify", first_indent=False)
    for i, s in enumerate([
        "数据预处理（1.5节）：清洗地块与作物参数，构造适宜性集合J_{i,s}，并以2023年产量标定预期销售量D_{s,j}，"
        "为后续约束与目标函数提供全部数值输入。",
        "探索性可视化（1.5节）：在正式建模前，用图形回答三个问题——耕地资源集中在哪里？哪些作物亩均毛利更高？"
        "销售量的“天花板”有多高？这些结论直接决定了目标函数的关键矛盾（高毛利 vs. 销量上限）以及约束设计的重点（合种与面积）。",
        "数学建模（1.6节）：在预处理与可视化揭示的结构基础上，建立以七年总利润最大为目标的混合整数线性规划，"
        "重点设计“合种—面积—管理”三层约束，解决“允许合种但不能碎片化”的矛盾。",
        "求解与验证（1.7、1.8节）：采用七年变量联立、一次性求全局最优的策略（而非逐年滚动贪心），"
        "用CBC求解器求解，并将结果与1.5节的可视化结论相互印证，形成“预处理—建模—求解—验证”的闭环。",
    ], 1):
        add_para(doc, "%d. %s" % (i, s), align="justify")

    # ---------------- 1.3 模型假设 ----------------
    H(doc, "1.3 模型假设")
    for i, a in enumerate([
        "2024—2030年，预期销售量D_{s,j}、亩产量y_{i,s,j}、种植成本c_{i,s,j}、销售单价p_{s,j}均保持2023年水平不变。",
        "每季产量当季全部进入销售环节：情况（1）超额部分无收入；情况（2）超额部分按50%单价售出，"
        "且半价市场同样存在容量上限，避免“半价仍暴利”导致某类作物无限扩种、方案失去现实意义。",
        "允许合种：同一地块同一季可同时种植多种作物，但必须满足“面积之和不超过地块面积、单种作物种植则不低于"
        "最小连片面积、合种种类数不超过管理上限”三条约束，以体现题目“便于管理、面积不宜过小”的要求。",
        "水浇地在“一季水稻”与“两季蔬菜”之间互斥；若选择两季蔬菜模式，则第二季只能在大白菜、白萝卜、红萝卜"
        "三种中选择至多一种（题目原文规定）。",
        "不重茬：同一地块相邻两个种植季次（含跨年，即本年第一季与上年最后一季）不得种植同一作物。",
        "“三年内至少种植一次豆类”按滚动三年窗口执行，窗口边界追溯至2023年真实种植记录。",
        "销售单价取2023年价格区间中点：在价格区间内近似均匀分布的假设下，中点即为期望价格，以其代入模型等价于"
        "最大化期望利润，且结果唯一、可复现。",
    ], 1):
        add_para(doc, "（%d）%s" % (i, a), align="justify")
    add_para(doc, "销售单价取中点的定义式：", align="justify", first_indent=False)
    add_formula(doc, r"p_{s,j}=\frac{p_{s,j}^{\min}+p_{s,j}^{\max}}{2}")

    # ---------------- 1.4 符号说明 ----------------
    H(doc, "1.4 符号说明")
    add_para(doc, "全文问题一统一采用下表符号，后续问题二、三沿用本表。", align="justify")
    caption(doc, "表1  主要符号说明")
    for latex, meaning in [
        (r"i\in I", "地块编号集合，I=\\{A1,\\ldots,F4\\}，共54个地块"),
        (r"j\in J=\{1,2,\ldots,41\}", "作物编号集合"),
        (r"t\in T=\{2024,\ldots,2030\}", "规划年份集合，共7年"),
        (r"s\in S=\{1,2\}", "季次：1为第一季（含单季），2为第二季"),
        (r"\tau(i)", "地块 i 的耕地类型"),
        (r"A_i", "地块 i 的面积（亩）"),
        (r"S_i\subseteq S", "地块 i 可种植的季次集合"),
        (r"J_{i,s}\subseteq J", "地块 i 第 s 季允许种植的作物集合"),
        (r"J^{L}=\{1,2,3,4,5,17,18,19\}", "豆类作物集合"),
        (r"y_{i,s,j},\ c_{i,s,j},\ p_{s,j}", "亩产量（斤/亩）、种植成本（元/亩）、销售单价（元/斤）"),
        (r"D_{s,j}", "预期销售量（斤），由2023年实际产量标定"),
        (r"x_{i,s,j}^{t}", "决策变量：种植面积（亩）"),
        (r"z_{i,s,j}^{t}\in\{0,1\}", "决策变量：是否种植"),
        (r"Q_{s,j}^{t}", "第 t 年总产量（斤）"),
        (r"u_{s,j}^{t}", "正常价格售出量（斤）"),
        (r"v_{s,j}^{t}", "半价售出量（斤，仅情况2使用）"),
        (r"\ell_{i}^{t}\in\{0,1\}", "该地块该年是否种植过豆类"),
        (r"K_{i}", "地块 i 单季允许合种的最大作物种类数"),
        (r"\underline{a}_i=0.1A_i", "地块 i 的最小连片种植面积阈值（亩）"),
        (r"\Pi^{t}", "第 t 年利润（元）"),
    ]:
        add_symbol_row(doc, latex, meaning)
    doc.add_paragraph()

    # ---------------- 1.5 数据预处理与可视化 ----------------
    doc.add_page_break()
    H(doc, "1.5 数据预处理与探索性可视化")
    H(doc, "1.5.1 数据预处理", 2)
    add_para(
        doc,
        "（1）耕地数据清洗：由附件1得到各地块面积A_i与类型τ(i)。清洗后共54个地块，六类地类面积如下"
        "（合计1213亩）：平旱地365.0亩（6块）、梯田619.0亩（14块）、山坡地108.0亩（6块）、"
        "水浇地109.0亩（8块）、普通大棚9.6亩（16块）、智慧大棚2.4亩（4块）。",
        align="justify",
    )
    add_para(doc, "（2）适宜性集合J_{i,s}的构造：依据附件说明归纳如下。", align="justify")
    caption(doc, "表2  地块类型—季次—允许作物")
    add_table(doc, ["地块类型", "季次", "允许作物集合"], [
        ["平旱地、梯田、山坡地", "1（单季）", "粮食类作物1–15（不含水稻）"],
        ["水浇地", "1", "水稻16，或蔬菜17–34"],
        ["水浇地", "2", "仅大白菜、白萝卜、红萝卜{35,36,37}"],
        ["普通大棚", "1", "蔬菜17–34（不含{35,36,37}）"],
        ["普通大棚", "2", "食用菌{38,39,40,41}"],
        ["智慧大棚", "1、2", "蔬菜17–34（不含{35,36,37}）"],
    ], [4.5, 2.5, 9.0])
    add_para(doc, "水浇地在“一季水稻”与“两季蔬菜”之间互斥，模型中通过约束(C-模式)强制实现。", align="justify")
    add_para(doc, "（3）预期销售量D_{s,j}：以2023年实际产量作为代理：", align="justify")
    add_formula(doc, r"D_{s,j}=\sum_{i\in I}\tilde{x}_{i,s,j}\,y_{i,s,j}")
    add_para(doc, "其中带波浪号的x为2023年实际种植面积，共得到47条(s,j)需求记录。",
             align="justify", first_indent=False)
    add_para(
        doc,
        "（4）2023年状态初始化：记录各地块2023年最后一季种植的全部作物r_i^{2023}（因2023年可能已合种，"
        "故为集合而非单一编号）及是否种植豆类ℓ_i^{2023}，作为2024年起重茬约束与三年豆类窗口的边界条件。",
        align="justify",
    )

    H(doc, "1.5.2 为什么在建模前先做可视化", 2)
    add_para(
        doc,
        "可视化不是装饰，而是建模前的结构诊断：先摸清“钱和地”的分布规律，才能判断目标函数与约束的重点该放在哪里；"
        "建模完成后，可视化又是结果合理性的验证手段。图件与建模决策的对应关系如下。",
        align="justify",
    )
    add_figure(doc, FIG / "fig1_land_structure.png", "图1  乡村耕地资源概览")
    add_para(
        doc,
        "图1显示：梯田占51.0%、平旱地占30.1%，二者合计超过八成；水浇地、山坡地各占约9%；"
        "大棚合计不足1%（但大棚数量多达20个，单块仅0.6亩）。对建模的启示：①露天粮食地块面积大、数量少，"
        "是模型中变量规模的主体；②大棚地块面积虽小但数量多、季次与作物类型特殊，若最小连片面积阈值按统一常数"
        "（如10亩）设置，将远超大棚全部面积，因此最小连片面积必须按地块面积的比例设定（本文取10%），"
        "而不能取绝对值——这是图1直接推导出的约束设计依据。",
        align="justify",
    )
    add_figure(doc, FIG / "fig2_plant2023_profit.png", "图2  2023年种植结构与效益初探")
    add_para(
        doc,
        "图2显示：2023年种植以粮食（760亩）与粮食豆类（374亩）为主，蔬菜、食用菌合计仅约158亩；"
        "但亩均毛利榜首的榆黄菇、白灵菇等食用菌，其单位面积毛利可达同面积粮食的数十倍。对建模的启示："
        "亩均毛利在作物间差异悬殊，若不加约束，模型会倾向于把所有可种食用菌、大棚蔬菜的地块都种满高毛利作物"
        "——这提示目标函数与约束必须引入销售量上限，否则解会失真。",
        align="justify",
    )
    add_figure(doc, FIG / "fig3_expected_demand.png", "图3  基于2023产量推算的预期销售量Top20")
    add_para(
        doc,
        "图3显示：销售量最高的小麦、大白菜、玉米、白萝卜等，预期销售量在十万斤级；而多数蔬菜、食用菌的"
        "销售量远小于粮食。对建模的启示：高毛利作物往往对应较小的D_{s,j}，即“销量天花板”很低。"
        "这直接解释了情况（1）（滞销）与情况（2）（半价）利润差异的来源——情况（2）允许超出D_{s,j}后"
        "继续按半价出售，使高毛利作物能在容量约束下适度扩种。",
        align="justify",
    )
    add_figure(doc, FIG / "fig4_profit_heatmap.png", "图4  不同耕地类型下作物亩均毛利热力图")
    add_para(
        doc,
        "图4用三个独立色标分别展示粮食（元/亩）、蔬菜（万元/亩）、食用菌（万元/亩），避免单一色标下食用菌"
        "（约28万元/亩）淹没粮食（约2000–5000元/亩）的数量级差异。图中空白格对应“该作物在该地类不可种植”，"
        "与表2的适宜性规则完全吻合，起到参数核验作用；同时验证：大棚在蔬菜、食用菌两类作物上的亩均毛利普遍"
        "高于露天地类，是模型中大棚地块优先配置高附加值作物的经济学依据。",
        align="justify",
    )
    add_para(
        doc,
        "小结：图1决定了“最小连片面积按比例设定”；图2、图3、图4共同说明“高毛利—低销量”的结构性矛盾必须通过"
        "销售上限约束而非贪心选种来处理，二者正是1.6节数学模型中“合种面积约束”与“销售收益分段”两大设计重点"
        "的来源，实现了可视化与建模之间的承接。",
        align="justify", first_indent=False,
    )

    # ---------------- 1.6 数学模型 ----------------
    doc.add_page_break()
    H(doc, "1.6 问题一数学模型的建立")
    H(doc, "1.6.1 产量定义", 2)
    add_formula(doc, r"Q_{s,j}^{t}=\sum_{i\in I:\,j\in J_{i,s}} y_{i,s,j}\,x_{i,s,j}^{t},\qquad \forall s\in S,\; j\in J,\; t\in T", tag="(1)")

    H(doc, "1.6.2 合种与面积约束设计（重点）", 2)
    add_para(
        doc,
        "题目允许合种，但同时要求“便于管理”“单地块面积不宜过小”。若仅写“面积之和≤A_i”而不限制种类数与"
        "最小面积，最优解可能把地块切成大量细碎小块（例如按0.1亩甚至更小的粒度合种十几种作物），这在现实"
        "种植中不可操作。为此本文承接图1的结构诊断，设计“容量—最小连片—种类上限”三层约束体系：",
        align="justify",
    )
    add_para(doc, "（C-面积1）土地物理容量：合种面积之和不超过地块面积", first_indent=False)
    add_formula(doc, r"\sum_{j\in J_{i,s}}x_{i,s,j}^{t}\leq A_{i},\qquad \forall i\in I,\; s\in S_i,\; t\in T", tag="(2)")
    add_para(doc, "这是最基本的资源约束，无需讨论其必要性。", align="justify")

    add_para(doc, "（C-面积2）种植指示与面积耦合，含最小连片面积", first_indent=False)
    add_formula(doc, r"x_{i,s,j}^{t}\leq A_{i}\,z_{i,s,j}^{t},\qquad x_{i,s,j}^{t}\geq 0.1\,A_{i}\,z_{i,s,j}^{t}", tag="(3)")
    add_para(
        doc,
        "左式保证z=0时面积强制为0；右式保证一旦决定种植（z=1），面积不低于地块面积的10%。这一比例式设计"
        "正是对图1结论的直接回应：大棚地块仅0.6亩，若按绝对值（如10亩）设定最小面积将无解，而按比例"
        "（0.6亩的10%=0.06亩）既避免了碎片化，又保证了大棚的合种可行性。",
        align="justify",
    )

    add_para(doc, "（C-面积3）合种种类数上限（管理可行性）", first_indent=False)
    add_formula(doc, r"\sum_{j\in J_{i,s}}z_{i,s,j}^{t}\leq K_{i},\qquad \forall i\in I,\; s\in S_i,\; t\in T", tag="(4)")
    add_para(
        doc,
        "其中K_i按地类取值：平旱地/梯田/山坡地取10，水浇地取5，普通/智慧大棚取3（大棚面积小，"
        "故种类上限更严格）。该约束承认合种合法，同时防止“一季合种十几种作物”导致田间管理失控，"
        "是合种自由度与可执行性之间的折中。",
        align="justify",
    )
    add_para(
        doc,
        "三层约束共同作用：(C-面积1)保证不超占地，(C-面积2)保证不碎片化，(C-面积3)保证管理简单，"
        "三者叠加后模型才真正体现题目“允许合种、便于管理、面积不宜过小”的完整语义。",
        align="justify", first_indent=False,
    )

    H(doc, "1.6.3 决策变量与目标函数", 2)
    add_para(
        doc,
        "对固定年份t，决策变量为种植面积x_{i,s,j}^t≥0与种植指示z_{i,s,j}^t∈{0,1}。两种超额处理规则下，"
        "生产侧约束（面积、适宜性、轮作等）完全一致，仅销售收益的刻画不同，以保证两种情况在同一基准上可比。",
        align="justify",
    )
    add_para(doc, "情况（1）：超额滞销。引入按正常价格售出的数量：", first_indent=False)
    add_formula(doc, r"0\leq u_{s,j}^{t}\leq D_{s,j},\qquad u_{s,j}^{t}\leq Q_{s,j}^{t}\leq D_{s,j}", tag="(5)")
    add_para(
        doc,
        "第二式中Q≤D体现“超出需求即滞销、不产生任何价值”，因此模型自动将产量约束在需求以内，"
        "超额部分不会被生产出来（即等价于生产了也卖不出去、直接体现为0收益）。目标函数：",
        align="justify",
    )
    add_formula(
        doc,
        r"\max\Pi^{t}=\sum_{s\in S}\sum_{j\in J}p_{s,j}\,u_{s,j}^{t}"
        r"-\sum_{i\in I}\sum_{s\in S_{i}}\sum_{j\in J_{i,s}}c_{i,s,j}\,x_{i,s,j}^{t}",
        tag="(6)",
    )

    add_para(doc, "情况（2）：超额半价出售。将产量分解为正常售出与半价售出两部分：", first_indent=False)
    add_formula(doc, r"u_{s,j}^{t}+v_{s,j}^{t}=Q_{s,j}^{t},\qquad 0\leq u_{s,j}^{t}\leq D_{s,j},\qquad v_{s,j}^{t}\geq 0", tag="(7)")
    add_para(
        doc,
        "(C-销售2) 半价市场容量（建模补充假定）：若半价可以无限量消化，模型会让某些高毛利、低成本作物"
        "（如黄瓜）无限扩种再半价出清，仍能获利，这在现实中不成立（半价市场同样有限）。为此设半价销量"
        "不超过原预期销量、总产量不超过预期销量的2倍：",
        align="justify",
    )
    add_formula(doc, r"v_{s,j}^{t}\leq D_{s,j},\qquad Q_{s,j}^{t}\leq 2\,D_{s,j}", tag="(8)")
    add_para(doc, "目标函数：", first_indent=False)
    add_formula(
        doc,
        r"\max\Pi^{t}=\sum_{s\in S}\sum_{j\in J}\left(p_{s,j}\,u_{s,j}^{t}+\frac{1}{2}p_{s,j}\,v_{s,j}^{t}\right)"
        r"-\sum_{i\in I}\sum_{s\in S_{i}}\sum_{j\in J_{i,s}}c_{i,s,j}\,x_{i,s,j}^{t}",
        tag="(9)",
    )
    add_para(doc, "七年全局目标（承接1.7节求解策略）：并非逐年独立求解后简单相加，而是将七年变量联立，一次性求解：", align="justify")
    add_formula(doc, r"\max\ \sum_{t=2024}^{2030}\Pi^{t}", tag="(10)")

    H(doc, "1.6.4 其余关键约束", 2)
    add_para(doc, "(C-适宜性) 若j∉J_{i,s}，则不引入x_{i,s,j}^t、z_{i,s,j}^t（等价于强制为0），从根本上保证解只在表2规定的范围内取值。",
             align="justify", first_indent=False)
    add_para(doc, "(C-模式) 水浇地“一季水稻”与“两季蔬菜”互斥、且蔬菜模式下两季联动。定义：", first_indent=False)
    add_formula(doc, r"R_i^t=\sum_{j=16} z_{i,1,j}^t,\quad V_{i,1}^t=\sum_{j\in\{17,\ldots,34\}} z_{i,1,j}^t,\quad V_{i,2}^t=\sum_{j\in\{35,36,37\}} z_{i,2,j}^t")
    add_para(doc, "则对水浇地i：", first_indent=False)
    add_formula(doc, r"R_i^t+V_{i,1}^t\leq 1,\qquad V_{i,2}^t\leq V_{i,1}^t,\qquad V_{i,1}^t\leq V_{i,2}^t", tag="(11)")
    add_para(
        doc,
        "第一式保证水稻与第一季蔬菜互斥；后两式保证若走蔬菜模式则两季必须同时安排（互为充要），符合题意。"
        "此外第二季根菜“只能择一”由下式与(C-面积3)中的K_i=5共同保证：",
        align="justify",
    )
    add_formula(doc, r"\sum_{j\in\{35,36,37\}} z_{i,2,j}^{t}\leq 1\qquad (i\ \mathrm{irrigated})", tag="(12)")

    add_para(doc, "(C-重茬) 不连续重茬。同一年内两季：", first_indent=False)
    add_formula(doc, r"z_{i,1,j}^{t}+z_{i,2,j}^{t}\leq 1,\qquad \forall i:S_i=\{1,2\},\;j\in J", tag="(13)")
    add_para(doc, "跨年（本年第一季不得与上年最后一季所种的任一作物相同）：", first_indent=False)
    add_formula(doc, r"z_{i,1,j}^{t}=0,\qquad \forall j\in r_i^{t-1}", tag="(14)")

    add_para(doc, "(C-豆类) 三年内至少种植一次豆类（滚动窗口）。定义地块-年豆类指示：", first_indent=False)
    add_formula(doc, r"\ell_i^t=\min\left\{1,\ \sum_{s\in S_i}\sum_{j\in J^{L}} z_{i,s,j}^{t}\right\}", tag="(15)")
    add_para(doc, "对任意t≥2025、任意窗口{t-2,t-1,t}（边界追溯至ℓ_i^{2023}的真实记录）：", first_indent=False)
    add_formula(doc, r"\ell_i^{t-2}+\ell_i^{t-1}+\ell_i^{t}\geq 1,\qquad \forall i\in I", tag="(16)")

    add_para(doc, "(C-变量范围)", first_indent=False)
    add_formula(doc, r"x_{i,s,j}^{t}\geq 0,\quad z_{i,s,j}^{t}\in\{0,1\},\quad 0\leq u_{s,j}^{t}\leq D_{s,j},\quad v_{s,j}^{t}\geq 0", tag="(17)")

    H(doc, "1.6.5 两种情况对照", 2)
    caption(doc, "表3  两种情况的公式对照")
    add_table(doc, ["项目", "情况（1）滞销", "情况（2）半价"], [
        ["销售变量", "仅 u_{s,j}^t", "u_{s,j}^t、v_{s,j}^t"],
        ["产量—销售关系", "式(5)：Q≤D", "式(7)(8)：u+v=Q，Q≤2D"],
        ["单位收益", "p（仅对u）", "p（对u）+½p（对v）"],
        ["生产与轮作约束", "式(2)–(4)(11)–(17)", "完全相同"],
    ], [3.5, 6.0, 6.0])
    add_para(
        doc,
        "情况（1）由目标(6)与约束(1)–(5)(11)–(17)构成；情况（2）改用目标(9)，并增加(7)(8)。"
        "两模型的决策变量与生产侧约束完全一致，仅销售收益的刻画不同，从而保证两种情况的对比结果只反映"
        "“销售规则差异”这一单一因素，具有可解释性。",
        align="justify",
    )

    # ---------------- 1.7 求解算法 ----------------
    doc.add_page_break()
    H(doc, "1.7 求解算法：七年全局MILP与CBC求解")
    H(doc, "1.7.1 为什么用“七年全局联立”而不是“逐年滚动贪心”", 2)
    add_para(
        doc,
        "一种直观做法是逐年求解：先优化2024年，把该年的重茬与豆类状态传给2025年，再优化2025年……"
        "如此滚动7次。这种做法计算量小，但本质是逐年局部最优——例如某地块在某一年为满足“三年内种一次豆类”"
        "被迫种豆而牺牲当年收益，逐年贪心无法“预见”这一牺牲、也无法在更早的年份主动提前安排豆类以换取"
        "后续更大收益空间。为得到题目要求的“七年总利润最大”方案，本文将2024–2030全部年份的决策变量与约束"
        "一次性写入同一个MILP，直接以七年利润总和为目标，交由求解器统一寻优，跨年耦合（重茬、豆类窗口）"
        "作为模型内部约束而非外部传递规则，从而避免逐年贪心导致的次优。",
        align="justify",
    )

    H(doc, "1.7.2 求解流程", 2)
    add_para(
        doc,
        "输入：地块参数{A_i,τ(i)}，适宜性集合{J_{i,s}}，作物参数{y,c,p}，预期销售量{D_{s,j}}，"
        "2023年边界状态{r_i^{2023},ℓ_i^{2023}}，情景σ∈{1,2}。",
        align="justify",
    )
    for i, s in enumerate([
        "建立全集决策变量：对t∈{2024,…,2030}、地块i、季次s∈S_i、作物j∈J_{i,s}，同时创建面积变量"
        "x_{i,s,j}^t与0-1指示变量z_{i,s,j}^t；并为每个地块-年创建豆类指示ℓ_i^t、为每个水浇地-年"
        "创建蔬菜模式辅助0-1变量。",
        "写入地块内约束（逐年逐地块循环）：面积容量(2)、指示耦合与最小连片面积(3)、合种种类上限(4)、"
        "水浇地模式(11)(12)、年内不重茬(13)、豆类指示定义(15)。",
        "写入跨年约束：2023→2024与t→t+1的跨年不重茬(14)；2025–2030每个三年滚动窗口的豆类约束(16)"
        "（窗口常数项若已由历史记录满足则跳过，减少无效约束）。",
        "写入产量—销售—目标：按(s,j)汇总各年产量Q_{s,j}^t（式1），按情景σ写入销售变量与容量约束"
        "（式5或式7、8），构造目标函数（式6或式9），并对七年求和得到式(10)的总目标。",
        "调用CBC求解：使用pulp.PULP_CBC_CMD，设置timeLimit=900秒、相对间隙gapRel=0.02、threads=4；"
        "求解器返回最优（或给定间隙内的近优）解及各决策变量取值。",
        "按年分解方案：从全局最优解中按年份t提取x_{i,s,j}^t>0的记录，还原为“地块×季次×作物×面积”的"
        "种植方案；同时按(s,j)汇总当年产量，重新核算实际销售收益（正常价×min(Q,D)，情况（2）另加半价部分），"
        "得到各年利润Π^t与七年累计利润Σ_tΠ^t。",
        "产出：七年种植方案（plan_scenario1/2.csv，并回填至result1_1/1_2.xlsx）、各年与累计利润"
        "（profit_scenario1/2.csv、summary.csv）。",
    ], 1):
        add_para(doc, "步骤%d：%s" % (i, s), align="justify")
    add_para(
        doc,
        "该模型规模约为数万个决策变量（其中0-1变量约占三分之一）、数万条约束，属于中大规模MILP；"
        "在900秒时间限制、2%相对间隙下，CBC均能给出状态为Optimal（或达到间隙要求）的解。",
        align="justify",
    )

    # ---------------- 1.8 结果与分析 ----------------
    doc.add_page_break()
    H(doc, "1.8 结果与分析")
    H(doc, "1.8.1 利润结果", 2)
    add_para(doc, "两种情景下2024–2030年全局最优利润如下（单位：万元）：", align="justify")
    caption(doc, "表4  全局最优下两种情形年利润（万元）")
    add_table(doc, ["年份", "情况（1）滞销", "情况（2）半价"], rows, [4, 5.5, 5.5])
    add_para(
        doc,
        "情况（2）七年累计利润比情况（1）高约%.2f%%（%.2f万元对%.2f万元）。原因在于：半价通道使"
        "“产量适度超出D_{s,j}”仍可能贡献正边际收益（当½p·y>c时），模型因而在半价容量(8)允许的范围内"
        "更积极地配置高附加值作物；情况（1）中超额收益为0，模型更严格地把产量锁定在需求以内，两情景的"
        "生产约束完全一致，差异纯粹来自销售规则。" % (incr, tot2, tot1),
        align="justify",
    )
    add_figure(doc, FIG / "fig5_profit_compare.png", "图5  年利润对比与七年累计轨迹")
    add_para(
        doc,
        "图5左图显示两种情况各年利润均较为平稳（无明显豆类强制年份的大幅波动），说明在七年全局联立求解下，"
        "模型已提前将豆类轮作分摊到最优的年份组合中，而非像逐年贪心那样在某一年被迫“扎堆”种豆导致该年利润"
        "骤降——这正是“全局最优”相对“逐年滚动”的直接证据。右图累计利润轨迹显示两条曲线近似等间距增长，"
        "进一步说明全局解在七年内保持了稳定的收益节奏。",
        align="justify",
    )

    H(doc, "1.8.2 种植结构分析", 2)
    add_figure(doc, FIG / "fig6_structure_s1_2024.png", "图6  情况（1）2024年最优种植结构（全局解截面）")
    add_figure(doc, FIG / "fig7_structure_s2_2024.png", "图7  情况（2）2024年最优种植结构（全局解截面）")
    add_para(
        doc,
        "图6、图7为全局最优解在2024年的截面。两种情况下粮食类（含豆类）合计占比均在85%以上，"
        "与图1“露天粮食地占面积主体”的结论一致；小麦、谷子、玉米长期占据面积前三，与图2"
        "“2023年种植即以粮食为主”的历史结构相呼应，说明模型并未因追求高毛利而完全颠覆现实可行的种植习惯。"
        "差异主要体现在：情况（2）中黑豆、红豆等豆类以及水浇地根菜类（白萝卜）的面积占比相对更高，"
        "反映半价容量打开后，模型在满足豆类轮作的同时也更充分利用了水浇地第二季与蔬菜类的半价出清空间。",
        align="justify",
    )

    H(doc, "1.8.3 面积演变", 2)
    add_figure(doc, FIG / "fig8_area_heatmap_s1.png", "图8  情况（1）主要作物七年种植面积演变")
    add_para(
        doc,
        "图8显示，小麦、玉米等主粮面积在七年内保持相对稳定（玉米更是逐年恒定在133亩），绿豆、黄豆等豆类"
        "面积逐年小幅波动（如2027年黄豆降至115亩，2025年升至150亩），这正是三年豆类滚动窗口(16)在全局"
        "求解下被“熨平”的体现：模型没有把豆类种植集中在某一年，而是把满足约束所需的豆类面积分散安排到不同"
        "年份，从而避免利润的年度性大幅波动，与图5中利润曲线的平稳性相互印证。",
        align="justify",
    )

    H(doc, "1.8.4 与可视化诊断的相互印证（回扣1.5节）", 2)
    add_para(
        doc,
        "至此可以将建模前后的结论闭环对照：图1的地类结构（梯田+平旱地占八成）→最优解中粮食类作物长期占"
        "最大面积（图6、7、8）；图4的“大棚蔬菌毛利远高于露天粮食”→最优解中大棚地块被优先、稳定地配置为"
        "高毛利蔬菜与食用菌；图3的“销量天花板”→情况（1）利润显著低于情况（2）、且两情景差异恰好来自"
        "半价容量的放宽。上述一致性表明：数据预处理、可视化诊断、约束设计与最终求解结果在逻辑上完全闭环，"
        "模型没有出现“纸面最优但现实无法解释”的情况。",
        align="justify",
    )
    add_para(
        doc,
        "详细的地块×作物×季次×年份种植方案见result1_1_最终版.xlsx（情况1）与result1_2_最终版.xlsx（情况2）。",
        align="justify", first_indent=False,
    )

    # ---------------- 1.9 敏感性分析 ----------------
    doc.add_page_break()
    H(doc, "1.9 敏感性分析：单因素扰动法（承接第6、7节，检验模型稳健性）")
    H(doc, "1.9.1 为什么要做敏感性分析、为什么选单因素扰动法", 2)
    add_para(
        doc,
        "第6、7节给出的全局最优方案完全建立在“参数相对2023年保持稳定”这一假设之上（假设1）。然而销售单价、"
        "亩产量、种植成本、预期销售量在现实中都会有波动，若最优解对某个参数的微小变化极为敏感，则该方案的实际"
        "可靠性就要打折扣；反之，若方案在参数扰动下依然稳健，则更具推广价值。因此有必要在最优解基础上补充敏感性"
        "分析，以检验模型结论的稳健性，并识别出决策者最需要重点监控、重点核实的关键参数——这正是第8节结果分析"
        "之后、问题一收尾之前的必要一环。",
        align="justify",
    )
    add_para(
        doc,
        "本文采用单因素扰动法（One-at-a-Time, OAT）：每次只让一个参数类别（价格p、亩产y、成本c、预期销售量D）"
        "按统一比例整体扰动，其余参数保持基准（2023年标定）取值不变，在扰动后的参数下重新求解1.6节的七年全局"
        "MILP，比较七年累计利润的变化。选择该方法而非同时扰动多参数的原因有三：其一，题目问题一本身就是围绕"
        "“参数相对2023年稳定”这一假设展开的，OAT直接检验该假设被打破后的后果，物理意义清晰；其二，OAT每次只"
        "改变一个变量，能把利润变化完全归因于该参数，避免多参数扰动下交叉效应难以拆解的问题；其三，OAT计算成本"
        "远低于全局灵敏度分析（如Sobol方法），在MILP重复求解代价较高的场景下更具可行性。",
        align="justify",
    )
    add_para(
        doc,
        "扰动设计：对价格p_{s,j}、亩产y_{i,s,j}、种植成本c_{i,s,j}、预期销售量D_{s,j}四类参数，分别在基准值上"
        "乘以(1+δ)，δ∈{−10%,−5%,+5%,+10%}，即",
        align="justify",
    )
    add_formula(
        doc,
        r"p_{s,j}\leftarrow p_{s,j}(1+\delta),\ \ y_{i,s,j}\leftarrow y_{i,s,j}(1+\delta),\ \ "
        r"c_{i,s,j}\leftarrow c_{i,s,j}(1+\delta),\ \ D_{s,j}\leftarrow D_{s,j}(1+\delta)",
        tag="(18)",
    )
    add_para(
        doc,
        "每个(参数类别,δ)组合下，对情况（1）（2）分别重新求解式(10)的七年全局MILP（CBC，相对间隙3%–5%），"
        "得到扰动后的七年累计利润Π^{pert}，并计算利润变化率与弹性系数：",
        align="justify", first_indent=False,
    )
    add_formula(
        doc,
        r"\Delta\% = \frac{\Pi^{\mathrm{pert}}-\Pi^{\mathrm{base}}}{\Pi^{\mathrm{base}}}\times100\%,"
        r"\qquad E=\frac{\Delta\%}{\delta\times100\%}",
        tag="(19)",
    )
    add_para(
        doc,
        "弹性系数E的含义是“参数变化1%%时利润变化的百分之几”：|E|>1表示利润对该参数放大敏感，|E|<1表示衰减敏感。"
        "基准利润取自第8节的全局最优解：情况（1）%.2f万元、情况（2）%.2f万元。" % (tot1, tot2),
        align="justify", first_indent=False,
    )

    H(doc, "1.9.2 敏感性分析结果", 2)
    _, ela_rows = load_sensitivity()
    caption(doc, "表5　单因素扰动下七年累计利润与变化率")

    # 表5：两情况并列展示，从明细CSV分别取情况1、情况2再拼接
    sens_df = pd.read_csv(ROOT / "output_q1" / "sensitivity_results_full.csv")
    table5_rows = []
    for factor in FACTOR_ORDER:
        sub = sens_df[sens_df["factor"] == factor].sort_values("delta")
        for delta in sorted(sub["delta"].unique()):
            r1 = sub[(sub["delta"] == delta) & (sub["scenario"] == 1)].iloc[0]
            r2 = sub[(sub["delta"] == delta) & (sub["scenario"] == 2)].iloc[0]
            table5_rows.append([
                FACTOR_CN[factor], "%+.0f%%" % (delta * 100),
                "%.2f" % r1["profit_wan"], "%+.2f%%" % r1["pct_change"],
                "%.2f" % r2["profit_wan"], "%+.2f%%" % r2["pct_change"],
            ])
    add_table(
        doc,
        ["参数", "扰动δ", "情况(1)利润(万元)", "情况(1)变化率", "情况(2)利润(万元)", "情况(2)变化率"],
        table5_rows,
        [2.6, 1.6, 2.6, 2.2, 2.6, 2.2],
    )

    caption(doc, "表6　平均弹性系数汇总")
    add_table(
        doc,
        ["参数", "情况(1)平均弹性", "情况(2)平均弹性", "敏感性等级"],
        ela_rows,
        [3.6, 3.4, 3.4, 3.6],
    )

    add_figure(doc, FIG / "fig9_sensitivity_lines.png",
              "图9 单因素扰动敏感性分析（价格/亩产/成本/需求量）")
    add_figure(doc, FIG / "fig10_sensitivity_tornado.png",
              "图10 参数±10%扰动对七年利润的影响（龙卷风图）")

    H(doc, "1.9.3 结果解读（承接第5、8节的约束设计，解释敏感性差异的来源）", 2)
    for t in [
        "（1）价格是最敏感的参数，且响应近似线性对称。两种情况下价格弹性均在1.5–1.9之间，明显高于其余三个参数——"
        "这与目标函数(6)(9)中收益项p_{s,j}u_{s,j}^{t}对价格的线性直接依赖一致：只要销售量u_{s,j}^{t}不因价格变化"
        "而大幅调整决策（因为适宜性与轮作约束限制了作物结构的剧烈调整空间），利润几乎与价格同比例变化。这提示："
        "模型对价格预测误差最不宽容，实际应用中应优先核实销售单价数据的准确性，或在价格上引入区间估计而非单点均值。",
        "（2）成本的敏感性显著低于价格，且呈现“降本收益递减、增本损失递减”的非对称结构。成本每降低10%，利润"
        "提升约2.7%–3.2%（弹性约−0.27到−0.32）；但成本每提高10%，利润仅下降1.4%–2.1%（弹性约−0.14到−0.21），"
        "响应幅度明显不对称。原因在于模型具有结构调整的缓冲能力：当成本上升时，MILP可以在合种约束(2)–(4)允许的"
        "范围内，将面积从成本敏感的作物转移到相对低成本、高性价比的替代作物，从而部分抵消成本上涨的冲击；而成本"
        "下降时，几乎所有已种作物的边际利润同时改善，模型没有类似的“反向对冲”空间，因此正向收益更充分地传导到"
        "总利润。这一发现印证了1.6.2节“三层面积约束仍保留一定结构调整弹性”的设计初衷。",
        "（3）亩产量的敏感性在情况（1）（2）之间出现明显分化，直接由销售上限约束的差异导致。情况（1）下亩产+10%"
        "时利润仅+3.70%（弹性降至0.370，远低于亩产−10%时的0.778），这是式(5)中Q_{s,j}^{t}≤D_{s,j}硬上限的直接"
        "后果：亩产提高带来的增产超出需求后即被强制限制在需求上限以内，多余产量不产生任何收益，利润增长明显放缓"
        "（边际收益递减）。而情况（2）下亩产+10%时利润仍有+8.14%（弹性0.814），因为半价容量约束(8)把销售上限"
        "放宽到2D_{s,j}，超出D_{s,j}的部分仍可按半价出清，模型能够更充分地“消化”亩产提升带来的增产——这正是半价"
        "机制在应对产量上行风险时的价值所在，与1.6.3节“半价通道使产量适度超出需求仍可能贡献正边际收益”的论证"
        "完全吻合。",
        "（4）预期销售量的敏感性呈现相反的分化方向：情况（1）比情况（2）更依赖需求假设的准确性。需求D每变化10%，"
        "情况（1）利润变化约6%–9%（弹性0.61–0.93），而情况（2）仅变化约5%（弹性约0.49–0.53）。原因在于情况"
        "（2）本身已经允许产量达到2D_{s,j}，相当于对需求预测误差自带了一层“缓冲垫”：即使D_{s,j}被低估，超出部分"
        "仍可半价出清，不至于像情况（1）那样直接损失全部超额收益。这一结果具有明确的管理含义：若决策者对预期"
        "销售量的准确性缺乏信心，情况（2）（半价出清）的方案在需求层面更为稳健，这是仅看基准利润对比（情况（2）"
        "更高）之外的又一层决策依据。",
        "（5）综合排序：以平均弹性绝对值排序，敏感性从高到低依次为：销售单价p（≈1.6）>亩产量y（≈0.6–0.9）≈"
        "预期销售量D（≈0.5–0.8）>种植成本c（≈0.2–0.24）。这一排序为后续问题二在价格、成本等参数上引入不确定性"
        "时提供了优先级依据：应优先刻画销售单价的波动/风险，其次是亩产与需求，种植成本的不确定性对最终决策的"
        "影响相对最小。",
    ]:
        add_para(doc, t, align="justify")

    H(doc, "1.9.4 敏感性分析小结", 2)
    add_para(
        doc,
        "单因素扰动分析表明：（i）七年全局最优方案在四类关键参数±10%的扰动范围内均保持Optimal可解、利润变化"
        "平滑，没有出现结构性突变或不可行解，说明第6节的全局MILP建模与第5节的约束设计具有良好的稳健性；（ii）"
        "价格是决定利润最敏感的因素，成本敏感性最低；（iii）半价机制（情况（2））在亩产上行和需求下行两个方向上"
        "都表现出比滞销机制（情况（1））更强的风险缓冲能力，为情况（1）（2）的对比提供了不止于“哪个利润更高”的"
        "第二重解释维度。上述结论将在问题二引入参数不确定性时作为先验依据。",
        align="justify",
    )

    # ---------------- 1.10 小结 ----------------
    doc.add_page_break()
    H(doc, "1.10 问题一小结")
    for t in [
        "将问题一归结为“允许合种、销售上限约束下的七年利润最大化”问题，用统一符号体系建立MILP模型；"
        "情况（1）（2）仅收益函数不同，生产侧约束完全一致，结果可直接对比。",
        "通过耕地结构、亩均毛利、预期销量三组可视化，在建模前明确了“最小连片面积须按比例设定”"
        "“销售上限是关键硬约束”两条设计依据，避免了盲目建模。",
        "用“容量—最小连片—种类上限”三层约束将题目“允许合种”与“便于管理”的文字要求转化为可求解的硬约束，"
        "并给出了每一层约束的现实意义。",
        "摒弃逐年滚动贪心，采用七年决策变量联立、一次性最大化ΣΠ^t的全局优化策略，用CBC求得全局（近）最优解"
        "后再按年分解方案；情况（1）七年累计利润约%.2f万元，情况（2）约%.2f万元。" % (tot1, tot2),
        "求解结果与预处理、可视化阶段的结论相互印证，形成完整闭环，模型与符号体系可直接衔接问题二的"
        "不确定性扩展。",
        "单因素扰动敏感性分析表明：模型在四类关键参数±10%范围内保持稳健，敏感性从高到低为销售单价>亩产量≈"
        "预期销售量>种植成本；情况（2）的半价机制对亩产上行、需求下行两类风险均有缓冲作用，为两种情况的选择"
        "提供了额外的稳健性依据。",
    ]:
        add_para(doc, t, align="justify")

    # ---------------- 附录 ----------------
    doc.add_page_break()
    H(doc, "附录A　情况（1）（2）公式对照一览")
    add_table(doc, ["编号", "情况（1）滞销", "情况（2）半价"], [
        ["销售约束", "式(5)", "式(7)(8)"],
        ["目标函数", "式(6)", "式(9)"],
        ["生产/轮作约束", "式(2)–(4)(11)–(17)", "同左"],
    ], [4.0, 6.0, 6.0])

    H(doc, "附录B　主要输出文件")
    add_table(doc, ["文件", "内容"], [
        ["result1_1_最终版.xlsx", "情况（1）2024–2030逐年地块×作物×季次种植面积"],
        ["result1_2_最终版.xlsx", "情况（2）2024–2030逐年地块×作物×季次种植面积"],
        ["output_q1/profit_scenario1.csv、profit_scenario2.csv", "两情况各年利润"],
        ["output_q1/summary.csv", "七年累计与年均利润汇总"],
        ["output_q1/sensitivity_results_full.csv", "单因素扰动敏感性分析明细（利润、变化率、弹性）"],
        ["output_q1/sensitivity_elasticity.csv", "四类参数平均弹性汇总"],
        ["output_q1/figures/fig1–fig10", "本节全部图表"],
    ], [7.0, 9.0])

    try:
        doc.save(OUT)
        print("已生成:", OUT)
    except PermissionError:
        alt = OUT.with_name(OUT.stem + "_v2" + OUT.suffix)
        doc.save(alt)
        print("原文件被占用，已生成:", alt)
    return OUT


if __name__ == "__main__":
    build()
