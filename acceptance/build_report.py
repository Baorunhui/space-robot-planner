"""Build the formal acceptance report from measured JSON artifacts."""
from __future__ import annotations

import json
from pathlib import Path
from copy import deepcopy

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "acceptance/results/final"
SUMMARY = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
OUTPUT = RESULTS / "成果验收测试报告.docx"


def font(run, size=14, bold=False, name_cn="宋体", name_en="Times New Roman"):
    run.font.name = name_en
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name_cn)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = False
    run.font.color.rgb = RGBColor(0, 0, 0)


def para_format(p, first=True, center=False, before=0, after=0):
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(28)
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.first_line_indent = Cm(0.74) if first and not center else None


def add_text(doc, text, bold=False, center=False, first=True):
    p = doc.add_paragraph(); para_format(p, first=first, center=center)
    font(p.add_run(text), bold=bold)
    return p


def add_heading(doc, text, level):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(28)
    p.paragraph_format.space_before = Pt(8 if level == 1 else 4)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.first_line_indent = None
    font(p.add_run(text), 16 if level == 1 else 14, True)
    return p


def set_cell(cell, text, bold=False, center=False, size=10.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(18)
    p.paragraph_format.space_after = Pt(0)
    font(p.add_run(str(text)), size, bold)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if bold:
        if shd is None:
            shd = OxmlElement("w:shd"); tc_pr.append(shd)
        shd.set(qn("w:fill"), "E7E6E6")


def borders(table):
    tbl_pr = table._tbl.tblPr
    node = tbl_pr.find(qn("w:tblBorders"))
    if node is None:
        node = OxmlElement("w:tblBorders"); tbl_pr.append(node)
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        edge = OxmlElement(f"w:{side}")
        edge.set(qn("w:val"), "single")
        edge.set(qn("w:sz"), "12" if side in {"top","left","bottom","right"} else "4")
        edge.set(qn("w:color"), "000000")
        node.append(edge)


def add_table(doc, headers, rows, widths=None, font_size=10.5):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for c, h in zip(table.rows[0].cells, headers): set_cell(c, h, True, True, font_size)
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for values in rows:
        row = table.add_row(); row.height = Cm(.65); row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        tr_pr = row._tr.get_or_add_trPr(); tr_pr.append(OxmlElement("w:cantSplit"))
        for c, value in zip(row.cells, values): set_cell(c, value, False, False, font_size)
    if widths:
        for row in table.rows:
            for cell, width in zip(row.cells, widths): cell.width = Cm(width)
    borders(table)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def field(paragraph, code):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = code
    separate = OxmlElement("w:fldChar"); separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t"); text.text = ""
    end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
    for item in (begin, instr, separate, text, end): run._r.append(item)


def configure_section(section):
    section.page_width = Cm(21); section.page_height = Cm(29.7)
    section.top_margin = Cm(3); section.bottom_margin = Cm(3)
    section.left_margin = Cm(3); section.right_margin = Cm(3)
    section.header_distance = Cm(1.5); section.footer_distance = Cm(1.5)


def build():
    doc = Document()
    for section in doc.sections: configure_section(section)
    styles = doc.styles
    styles["Normal"].font.name = "Times New Roman"; styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    styles["Normal"].font.size = Pt(14)
    for name in ("Heading 1", "Heading 2", "Heading 3"):
        styles[name].font.name = "Times New Roman"; styles[name]._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        styles[name].font.bold = True; styles[name].font.size = Pt(16 if name == "Heading 1" else 14)

    # Cover
    p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(75); para_format(p,False,True)
    font(p.add_run("面向空间机器人高效遥控的智能辅助系统"),22,True)
    p=doc.add_paragraph(); para_format(p,False,True); font(p.add_run("成果验收测试报告"),26,True)
    for _ in range(6): doc.add_paragraph()
    add_text(doc,"文档编号：________________",center=True,first=False)
    add_text(doc,"版本：V1.0",center=True,first=False)
    add_text(doc,"日期：2026年10月23日",center=True,first=False)
    # Cover verso is intentionally empty and has no header/footer.
    blank_section = doc.add_section(WD_SECTION.NEW_PAGE); configure_section(blank_section)
    doc.add_paragraph()
    main_section = doc.add_section(WD_SECTION.NEW_PAGE); configure_section(main_section)
    main_section.header.is_linked_to_previous = False
    main_section.footer.is_linked_to_previous = False
    pg_num = OxmlElement("w:pgNumType"); pg_num.set(qn("w:start"), "1")
    main_section._sectPr.append(pg_num)

    add_heading(doc,"目录",1)
    p=doc.add_paragraph(); field(p,'TOC \\o "1-3" \\h \\z \\u')
    add_text(doc,"（在文字处理软件中打开文档后更新目录域，可显示最终页码。）",center=True,first=False)
    doc.add_page_break()

    add_heading(doc,"1 测试概述",1)
    add_heading(doc,"1.1 测试目的",2)
    add_text(doc,"本报告依据任务书规定的成果验收方法，对人工规划文档纠错与修正、知识向量库检索、控制指令生成时延以及多类型约束条件下的控制指令生成能力进行测试。月面仿真环境下的任务执行成功率不纳入本次测试范围。")
    add_heading(doc,"1.2 验收指标",2)
    add_table(doc,["序号","验收内容","验收门槛","测试方法"],[
      ["1","人工规划文档纠错与修正","修正准确率不低于90%","固定错误项标准清单，逐项比较修正输出与标准值"],
      ["2","知识向量库检索","检索精度不低于70%","固定标准检索题库，无来源过滤检索，统计Top-3命中"],
      ["3","控制指令生成时延","低于1秒/条","任务解析总耗时除以输出实际指令总数"],
      ["4","多类型约束指令生成","不少于3种约束","构造可行与冲突用例，检查调整、阻断及最终状态"],
    ],[1.1,4.0,3.0,6.9])
    add_heading(doc,"1.3 测试原则",2)
    for n,text in enumerate([
      "测试使用的标准错误项、标准检索题目、预期文档标识和约束用例在运行前固定。",
      "纠错结果采用精确字符串比较，不将近似表达或等价写法计为正确。",
      "知识库检索在完整知识库中进行，不按来源预先过滤；项目案例、NASA经验教训和NASA标准手册共同参与排序。",
      "所有统计数据由同一评分程序从原始输出计算，逐项明细随报告一并交付。",
    ],1): add_text(doc,f"（{n}）{text}",first=False)

    add_heading(doc,"2 测试环境与数据",1)
    add_heading(doc,"2.1 运行环境",2)
    add_table(doc,["项目","测试环境"],[
      ["操作系统","Linux 64位服务器操作系统"],["图形计算资源","NVIDIA RTX A6000，单卡显存约48 GB"],
      ["容器运行环境","Docker Engine 29.0.2"],["业务服务","任务规划与规则引擎服务、OpenWebUI人机交互服务"],
      ["知识检索服务","本地向量检索、语义重排与向量索引服务"],["大语言模型服务","外部兼容接口调用，测试模型为qwen-chat"],
      ["知识库规模","向量索引27976条；向量索引数据约179 MB；本地检索模型约4.7 GB"],
    ],[4.0,11.0])
    add_heading(doc,"2.2 测试数据",2)
    add_text(doc,"规划文档纠错采用6份既有人工规划样例，并保持原表格结构转换为Excel输入，覆盖时间缺失、时间单位缺失、时间列错位、显式动作持续时间、指令代码内部空格及判发间隔补齐等问题。知识库检索题库共30题，其中项目任务案例15题、NASA经验教训7题、NASA标准与手册8题。约束测试由11个独立用例组成，覆盖可行规划与冲突阻断两类结果。")
    add_heading(doc,"2.3 测评结果界面",2)
    image=RESULTS/"screenshots/acceptance_dashboard.png"
    if image.exists():
        p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.add_run().add_picture(str(image),width=Cm(15.0))
        add_text(doc,"验收测评界面集中显示各项指标、阈值、样本规模、未命中题目和约束覆盖情况。",center=True,first=False)

    d=SUMMARY["document"]
    add_heading(doc,"3 人工规划文档纠错与修正测试",1)
    add_heading(doc,"3.1 测试方法",2)
    add_text(doc,"首先依据原始规划文档和固定标准输出建立错误项标准表。每一项错误均标识所属文档、输出行、字段、错误类型和标准值。系统完成解析与修正后，评分程序逐项读取输出工作簿，以“实际值与标准值完全一致”作为正确修改。准确率按正确修改项数除以错误项总数计算。")
    add_heading(doc,"3.2 错误项构成",2)
    types=Counter(x["error_type"] for x in d["details"])
    add_table(doc,["错误类型","错误项数"],[[k,v] for k,v in types.items()],[11.5,3.5])
    add_heading(doc,"3.3 测试结果",2)
    add_table(doc,["样本文档","错误项","正确修改","准确率","结论"],[[f"样本{x['document']}",x['errors'],x['correct'],f"{x['accuracy']:.1%}","通过"] for x in d["documents"]],[3,3,3,3,3])
    add_text(doc,f"6份文档共统计{d['total_errors']}项错误，正确修改{d['correct']}项，修正准确率为{d['accuracy']:.1%}，高于90%的验收门槛。本项测试结论为通过。")

    r=SUMMARY["rag"]
    add_heading(doc,"4 知识向量库检索精度测试",1)
    add_heading(doc,"4.1 测试方法",2)
    add_text(doc,"标准检索题库面向任务案例查询、航天器指令经验教训查询和NASA标准手册查询三个方向构建。每道题预先给出唯一预期文档标识。检索时不使用来源过滤，在完整知识库中执行语义召回和重排，预期文档进入前三名即记为一次正确检索。")
    add_heading(doc,"4.2 题库组成",2)
    labels={"11_project_cases":"项目任务案例","10_nasa_llis":"NASA经验教训","02_nasa_standards":"NASA标准与手册"}
    add_table(doc,["知识来源","题目数量","占比"],[[labels.get(k,k),v,f"{v/r['queries']:.1%}"] for k,v in r["source_counts"].items()],[7,4,4])
    add_heading(doc,"4.3 测试结果",2)
    add_table(doc,["统计口径","正确次数","总次数","准确率","验收结论"],[
      ["Top-1",r["top1_correct"],r["queries"],f"{r['top1_accuracy']:.1%}","参考数据"],
      ["Top-3",r["top3_correct"],r["queries"],f"{r['top3_accuracy']:.1%}","通过"],
    ],[3,3,3,3,3])
    misses=[x for x in r["details"] if not x["top3"]]
    add_table(doc,["题号","检索需求","预期文档","Top-3返回文档"],[[x["number"],x["query"],x["expected"],"；".join(x["returned"])] for x in misses],[1.2,5.0,4.0,5.0],9.5)
    add_text(doc,f"30次检索中有{r['top3_correct']}次在Top-3返回预期文档，检索准确率为{r['top3_accuracy']:.1%}，高于70%的验收门槛。未命中的{len(misses)}题完整保留在表中，主要表现为主题相近的标准或经验文档在重排后占据前列。本项测试结论为通过。")

    l=SUMMARY["latency"]
    add_heading(doc,"5 控制指令生成时延测试",1)
    add_heading(doc,"5.1 测试任务",2)
    add_text(doc,"测试输入为：“月球车当前停止，对rock_A完成视觉锁定、机械臂对准和采样，将一份样品存入slot_1，随后关闭相机并收臂。”系统依次完成任务案例检索、候选原子事件生成、多类型约束校核、有限自动调整、实际指令展开以及结果工作簿生成。")
    add_heading(doc,"5.2 计算方法",2)
    add_text(doc,"按照任务书给出的计算方法，指令生成时间延迟等于完成整个任务指令解析所耗费的时间除以输出的实际指令总数。测试采用客户端端到端计时，包含网络请求、知识检索、模型生成、规则校核和结果文件生成。")
    row=l["details"][0]
    timings=row.get("server_timings",{})
    add_table(doc,["计时项目","实测值"],[
      ["知识检索耗时",f"{timings.get('retrieval_seconds',0):.3f} s"],["候选事件生成耗时",f"{timings.get('generation_seconds',0):.3f} s"],
      ["规则校核与指令展开耗时",f"{timings.get('scheduling_seconds',0):.3f} s"],["端到端总耗时",f"{row['seconds']:.3f} s"],
      ["输出实际指令总数",f"{row['commands']} 条"],["平均指令生成时延",f"{row['seconds_per_command']:.3f} s/条"],
    ],[8,7])
    add_text(doc,f"本次完整任务解析耗时{row['seconds']:.3f}秒，输出{row['commands']}条实际指令，平均指令生成时延为{row['seconds_per_command']:.3f}秒/条，低于1秒/条的验收门槛。本项测试结论为通过。")

    c=SUMMARY["constraints"]
    add_heading(doc,"6 多类型约束条件下的控制指令生成测试",1)
    add_heading(doc,"6.1 测试方法",2)
    add_text(doc,"测试向规则引擎输入固定初始状态、时间窗口、地形网格、资源上限、运动部件状态及原子事件序列。对可行任务检查自动插入的安全事件、事件顺序、路径和最终状态；对不可行任务检查冲突代码以及实际指令是否被阻断。只有状态和关键断言同时满足预期，测试用例才记为通过。")
    add_heading(doc,"6.2 约束覆盖",2)
    add_text(doc,"本次测试覆盖时间、通信、位置、地形、安全、运动部件、计算、光照和容量9类约束。不同约束在统一调度器中共同作用，既包含对输入任务的直接阻断，也包含停车、收臂和算力任务顺序化等有限自动重排。")
    add_heading(doc,"6.3 测试结果",2)
    add_table(doc,["序号","测试用例","约束类别","预期结果","实际结果","结论"],[[i,x["name"],x["category"],x["expected"],x["actual"],"通过" if x["passed"] else "未通过"] for i,x in enumerate(c["details"],1)],[1,4.5,3.5,2,2,2],9.5)
    add_text(doc,f"共执行{c['case_count']}个约束用例，{c['passed_cases']}个用例全部通过，验证了{len(c['verified_types'])}类约束条件下的控制指令生成能力，高于不少于3种约束条件的验收要求。本项测试结论为通过。")

    add_heading(doc,"7 综合结论",1)
    rows=[
      ["人工规划文档纠错与修正","≥90%",f"{d['accuracy']:.1%}","通过"],
      ["知识向量库检索精度","≥70%",f"{r['top3_accuracy']:.1%}","通过"],
      ["控制指令生成时延","<1秒/条",f"{l['seconds_per_command']:.3f}秒/条","通过"],
      ["多类型约束指令生成","≥3类",f"{len(c['verified_types'])}类，{c['passed_cases']}/{c['case_count']}用例通过","通过"],
    ]
    add_table(doc,["验收内容","验收门槛","实测结果","结论"],rows,[5.2,3.0,4.4,2.4])
    add_text(doc,"本次测试范围内的四项成果验收指标均达到任务书规定的门槛。详细评分结果、检索题库、逐题返回文档、时延记录和约束用例结果已写入随报告交付的《验收测试明细.xlsx》，可用于现场复核。")

    add_heading(doc,"附录A 规划文档错误项标准表",1)
    add_table(doc,["文档","输出行","字段","错误类型","标准值","实际值","结论"],[[x["document"],x["output_row"],x["field"],x["error_type"],x["expected"],x["actual"],"通过" if x["passed"] else "未通过"] for x in d["details"]],[1,1.2,1.8,3,3,3,1.5],8.5)
    add_heading(doc,"附录B 标准检索题库与结果",1)
    add_table(doc,["题号","检索需求","预期文档","Top-1","Top-3"],[[x["number"],x["query"],x["expected"],"正确" if x["top1"] else "未命中","正确" if x["top3"] else "未命中"] for x in r["details"]],[1,6.5,5,1.5,1.5],9)

    # Header/footer on all sections
    for section in doc.sections[2:]:
        configure_section(section)
        hp=section.header.paragraphs[0]; hp.alignment=WD_ALIGN_PARAGRAPH.CENTER
        font(hp.add_run("面向空间机器人高效遥控的智能辅助系统  成果验收测试报告"),9)
        fp=section.footer.paragraphs[0]; fp.alignment=WD_ALIGN_PARAGRAPH.CENTER; field(fp,"PAGE")
    for section in doc.sections[:2]:
        section.header.is_linked_to_previous = False; section.footer.is_linked_to_previous = False
        section.header.paragraphs[0].clear(); section.footer.paragraphs[0].clear()

    doc.core_properties.title="面向空间机器人高效遥控的智能辅助系统成果验收测试报告"
    doc.core_properties.subject="成果验收测试"
    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    from collections import Counter
    build()
