#!/usr/bin/env python3
"""Assemble the complete software design report through Chapter 7.

The modified Chapters 1–4 document is used as the master so its cover,
revision record, table of contents, headers, footers, page setup and styles are
preserved.  The approved Chapter 5 document is appended, followed by the
requirements/design traceability chapter and the acceptance/delivery chapter.
Chapter 8 is intentionally omitted.

Requires: python-docx, docxcompose
"""

from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docxcompose.composer import Composer


ROOT = Path(__file__).resolve().parents[2]
DELIVERABLES = ROOT / "docs" / "deliverables"
DEFAULT_FRONT = Path(
    "/zssd/baorunhui/.codex/attachments/"
    "d00e339b-6626-4ae2-9479-9c4f0a3f04d1/软件设计报告_第1-4章修改版.docx"
)
DEFAULT_CHAPTER5 = DELIVERABLES / "软件设计报告_第5章详细设计_界面截图更新版.docx"
DEFAULT_REFERENCE = Path(
    "/zssd/baorunhui/.codex/attachments/"
    "acbb92a9-d7e1-45bc-bbef-b34787f7a99d/火星高分辨率光照建模软件设计报告.docx"
)
DEFAULT_OUTPUT = DELIVERABLES / "面向空间机器人高效遥控的智能辅助系统软件设计报告_第1至7章完整稿.docx"


FUNCTION_TRACE = [
    ("SRS-SRIA-F-000", "5.1.3.1", "SSD-SRIA-F-000", "5.2"),
    ("SRS-SRIA-F-001", "5.1.3.2", "SSD-SRIA-F-001", "5.3"),
    ("SRS-SRIA-F-002", "5.1.3.3", "SSD-SRIA-F-002", "5.4"),
    ("SRS-SRIA-F-003", "5.1.3.4", "SSD-SRIA-F-003", "5.5"),
    ("SRS-SRIA-F-004", "5.1.3.5", "SSD-SRIA-F-004", "5.6"),
    ("SRS-SRIA-F-005", "5.1.3.6", "SSD-SRIA-F-005", "5.7"),
    ("SRS-SRIA-F-006", "5.1.3.7", "SSD-SRIA-F-006", "5.8"),
    ("SRS-SRIA-F-007", "5.1.3.8", "SSD-SRIA-F-007", "5.9"),
]

PERFORMANCE_TRACE = [
    ("SRS-SRIA-P-000", "5.3", "SSD-SRIA-P-000", "4.3"),
    ("SRS-SRIA-P-001", "5.3", "SSD-SRIA-P-001", "4.3"),
    ("SRS-SRIA-P-002", "5.3", "SSD-SRIA-P-002", "4.3"),
    ("SRS-SRIA-P-003", "5.3", "SSD-SRIA-P-003", "4.3"),
    ("SRS-SRIA-P-004", "5.3", "SSD-SRIA-P-004", "4.3"),
]

DELIVERY_ROWS = [
    ["交付物类型", "具体内容", "交付形式"],
    ["源代码", "完整可运行的软件源代码，包括内部模型服务、知识库、约束引擎、业务逻辑和人机交互集成代码。", "软件源代码压缩包，含版本管理记录"],
    ["环境配置文件", "软件部署、运行环境和内部模型服务所需的配置文件及依赖说明。", "配置文件及环境说明，支持一键部署"],
    ["测试用例", "规划文档纠错、知识检索、指令生成、约束调度和月面任务场景测试数据及测试脚本。", "测试数据集、测试脚本及测试说明文档"],
    ["文档资料", "软件需求规格说明、软件设计报告、部署说明和用户使用说明。", "DOCX/PDF文档"],
    ["演示程序", "可部署运行的软件程序，支持任务输入、知识检索、任务解析、约束调度、指令生成和结果展示的完整流程。", "容器编排文件及启动脚本，兼容Ubuntu系统"],
]

ACCEPTANCE_ROWS = [
    ["功能项", "功能描述", "验收方法", "合格标准"],
    [
        "人工规划文档纠错与修正",
        "识别人工规划文档中的时间缺失、符号不规范、指令格式错误等问题，并输出修正结果。",
        "给定地面飞控人员初步规划的指令文档，人工统计文档错误总数；将文档和修改要求输入软件，统计正确修改项数。修正准确率=正确修改项数/文档错误总数。",
        "规划文档纠错与修正准确率不低于90%。",
    ],
    [
        "知识向量库检索",
        "根据检索需求返回相关任务指令案例及知识来源。",
        "在软件界面输入检索需求，人工核查返回结果。检索精度=返回结果正确的检索次数/总检索次数。",
        "知识向量库检索精度不低于70%。",
    ],
    [
        "控制指令快速生成",
        "将任务级文本描述分解为原子事件，并生成带执行时间和参数的实际指令序列。",
        "输入任务级文本描述和注意事项，统计任务指令解析总耗时与输出指令总数。指令生成时延=任务指令解析总耗时/输出指令总数。",
        "相邻指令输出时间间隔低于1秒。",
    ],
    [
        "多类型约束控制指令生成",
        "在任务规划过程中校核时间、位置、安全等约束并生成控制指令。",
        "对给定指令解析任务分别加入时间、位置、安全等约束，检查指令解析结果与约束校核记录。",
        "支持时间、位置、安全等不少于3种约束条件下的控制指令生成。",
    ],
    [
        "月面仿真环境任务执行",
        "在月面仿真环境中完成移动、操作等典型任务的指令解析与执行。",
        "在能够模拟月面光照、地形等条件的仿真环境中，多次输入高级任务描述，由软件生成并发送实际指令，统计成功任务数。执行成功率=成功任务数/测试任务总数。",
        "自主指令解析任务执行成功率不低于85%。",
    ],
]


def truncate_before_chapter5(doc: Document) -> None:
    """Remove the reference document's old Chapters 5–8."""
    start = None
    for paragraph in doc.paragraphs:
        text = "".join(paragraph.text.split())
        if text == "5详细设计":
            start = paragraph._p
            break
    if start is None:
        raise RuntimeError("Cannot locate the start of Chapter 5 in the master document")

    body = doc._body._element
    children = list(body)
    start_index = children.index(start)
    for child in children[start_index:]:
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def add_update_fields_setting(doc: Document) -> None:
    settings = doc.settings._element
    current = settings.find(qn("w:updateFields"))
    if current is None:
        current = OxmlElement("w:updateFields")
        settings.append(current)
    current.set(qn("w:val"), "true")


def update_cover(doc: Document, page_count: int) -> None:
    """Correct the master cover title and replace its stale page count."""
    if not doc.tables:
        raise RuntimeError("The master document does not contain a cover table")
    cover = doc.tables[0]._tbl
    for node in cover.iter(qn("w:t")):
        if node.text and "智能辅助系统软件需求规格说明" in node.text:
            node.text = node.text.replace("智能辅助系统软件需求规格说明", "智能辅助系统软件设计报告")

    rows = cover.findall(qn("w:tr"))
    if len(rows) <= 4:
        raise RuntimeError("The cover table does not contain the expected page-count row")
    page_row_texts = rows[4].findall(".//" + qn("w:t"))
    replaced = False
    for node in page_row_texts:
        if node.text and node.text.strip().isdigit():
            leading = node.text[: len(node.text) - len(node.text.lstrip())]
            node.text = f"{leading}{page_count}"
            replaced = True
            break
    if not replaced:
        raise RuntimeError("Cannot locate the stale page count on the cover")


def copy_run_format(source_paragraph, target_run) -> None:
    if source_paragraph.runs and source_paragraph.runs[0]._r.rPr is not None:
        target_run._r.insert(0, deepcopy(source_paragraph.runs[0]._r.rPr))


def add_paragraph_like(doc: Document, source_paragraph, text: str, *, page_break_before: bool = False):
    paragraph = doc.add_paragraph(style=source_paragraph.style)
    if source_paragraph._p.pPr is not None:
        paragraph._p.insert(0, deepcopy(source_paragraph._p.pPr))
    if page_break_before:
        paragraph.paragraph_format.page_break_before = True
    run = paragraph.add_run(text)
    copy_run_format(source_paragraph, run)
    return paragraph


def table_rows(table_xml):
    return table_xml.findall(qn("w:tr"))


def clone_trace_table(template_table, values: list[list[str]]):
    """Create a trace table using the reference table's merged-row layout."""
    template_xml = template_table._tbl
    source_rows = table_rows(template_xml)
    result = deepcopy(template_xml)
    for row in table_rows(result):
        result.remove(row)

    row_kinds = [0, 1, 2] + [3] * len(FUNCTION_TRACE) + [2] + [3] * len(PERFORMANCE_TRACE)
    for source_index in row_kinds:
        result.append(deepcopy(source_rows[source_index]))
    fill_table_xml(result, values)
    return result


def fill_table_xml(table_xml, values: list[list[str]]) -> None:
    rows = table_rows(table_xml)
    if len(rows) != len(values):
        raise ValueError(f"Table row mismatch: {len(rows)} != {len(values)}")
    for row, row_values in zip(rows, values):
        cells = row.findall(qn("w:tc"))
        if len(cells) != len(row_values):
            raise ValueError(f"Table column mismatch: {len(cells)} != {len(row_values)}")
        for cell, value in zip(cells, row_values):
            paragraphs = cell.findall(qn("w:p"))
            if not paragraphs:
                paragraph = OxmlElement("w:p")
                cell.append(paragraph)
                paragraphs = [paragraph]
            paragraph = paragraphs[0]
            for extra in paragraphs[1:]:
                cell.remove(extra)
            paragraph_properties = paragraph.find(qn("w:pPr"))
            if paragraph_properties is not None:
                numbering = paragraph_properties.find(qn("w:numPr"))
                if numbering is not None:
                    paragraph_properties.remove(numbering)
            texts = cell.findall(".//" + qn("w:t"))
            if not texts:
                run = OxmlElement("w:r")
                node = OxmlElement("w:t")
                run.append(node)
                paragraph.append(run)
                texts = [node]
            texts[0].text = str(value)
            for node in texts[1:]:
                node.text = ""


def clone_and_fill_table(template_table, values: list[list[str]]):
    table_xml = deepcopy(template_table._tbl)
    rows = table_rows(table_xml)
    if len(rows) != len(values):
        raise ValueError(f"Template table row mismatch: {len(rows)} != {len(values)}")
    fill_table_xml(table_xml, values)
    return table_xml


def append_table(doc: Document, table_xml) -> None:
    body = doc._body._element
    section_properties = body.find(qn("w:sectPr"))
    body.insert(body.index(section_properties), table_xml)


def forward_trace_values() -> list[list[str]]:
    return (
        [["软件需求项", "软件设计项"], ["标识/名称", "章节号", "标识/名称", "章节号"], ["配置项功能需求"]]
        + [list(row) for row in FUNCTION_TRACE]
        + [["配置项性能需求"]]
        + [list(row) for row in PERFORMANCE_TRACE]
    )


def reverse_trace_values() -> list[list[str]]:
    function_rows = [[design_id, design_sec, req_id, req_sec] for req_id, req_sec, design_id, design_sec in FUNCTION_TRACE]
    performance_rows = [[design_id, design_sec, req_id, req_sec] for req_id, req_sec, design_id, design_sec in PERFORMANCE_TRACE]
    return (
        [["软件设计项", "软件需求项"], ["标识/名称", "章节号", "标识/名称", "章节号"], ["配置项功能需求"]]
        + function_rows
        + [["配置项性能需求"]]
        + performance_rows
    )


def append_chapters6_and7(doc: Document, reference: Document) -> None:
    h1 = reference.paragraphs[466]
    h3 = reference.paragraphs[473]
    body_text = reference.paragraphs[467]
    caption = reference.paragraphs[468]

    add_paragraph_like(doc, h1, "6追踪关系", page_break_before=True)
    add_paragraph_like(
        doc,
        body_text,
        "本章提供软件需求到软件设计的可追踪性，以及软件设计到软件需求规格说明的可追踪性。需求可追踪性见表78和表79。表中的“软件需求项”是《软件需求规格说明》中的功能需求或性能需求；表中的“软件设计项”是本文档中的软件部件或性能设计项，它们共同完成相应软件需求提出的要求。",
    )
    add_paragraph_like(doc, caption, "表 78 软件需求到软件设计追踪表")
    append_table(doc, clone_trace_table(reference.tables[-4], forward_trace_values()))
    add_paragraph_like(doc, caption, "表 79 软件设计到软件需求追踪表")
    append_table(doc, clone_trace_table(reference.tables[-3], reverse_trace_values()))

    add_paragraph_like(doc, h1, "7验收与交付标准", page_break_before=True)
    add_paragraph_like(doc, h3, "7.1交付方式")
    add_paragraph_like(doc, caption, "表 80 面向空间机器人高效遥控的智能辅助系统软件交付清单")
    append_table(doc, clone_and_fill_table(reference.tables[-2], DELIVERY_ROWS))
    add_paragraph_like(doc, h3, "7.2验收流程")
    add_paragraph_like(doc, caption, "表 81 面向空间机器人高效遥控的智能辅助系统软件功能验收标准")
    append_table(doc, clone_and_fill_table(reference.tables[-1], ACCEPTANCE_ROWS))


def build(front: Path, chapter5: Path, reference: Path, output: Path, page_count: int) -> Path:
    for path in (front, chapter5, reference):
        if not path.exists():
            raise FileNotFoundError(path)
    output.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix="design-report-") as temp_dir:
        temp_dir = Path(temp_dir)
        front_only_path = temp_dir / "front_only.docx"
        merged_path = temp_dir / "merged.docx"

        front_doc = Document(front)
        truncate_before_chapter5(front_doc)
        update_cover(front_doc, page_count)
        add_update_fields_setting(front_doc)
        front_doc.save(front_only_path)

        master = Document(front_only_path)
        composer = Composer(master)
        composer.append(Document(chapter5))
        composer.save(merged_path)

        complete = Document(merged_path)
        append_chapters6_and7(complete, Document(reference))
        add_update_fields_setting(complete)
        complete.core_properties.title = "面向空间机器人高效遥控的智能辅助系统软件设计报告"
        complete.core_properties.subject = "软件设计报告"
        complete.core_properties.keywords = "空间机器人,知识库,任务规划,原子事件,约束引擎,指令生成"
        complete.save(output)

    return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--front", type=Path, default=DEFAULT_FRONT)
    parser.add_argument("--chapter5", type=Path, default=DEFAULT_CHAPTER5)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--page-count", type=int, default=109)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(build(args.front, args.chapter5, args.reference, args.output, args.page_count))


if __name__ == "__main__":
    main()
