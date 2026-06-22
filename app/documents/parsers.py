from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile
from dataclasses import dataclass
import xml.etree.ElementTree as ET


SUPPORTED_SUFFIXES = {".txt", ".docx"}


@dataclass(frozen=True)
class DocumentElement:
    content: str
    element_type: str = "paragraph"
    page: int | None = None
    slide: int | None = None
    section_title: str | None = None
    paragraph_index: int | None = None
    table_index_in_section: int | None = None
    row_index: int | None = None
    column_headers: list[str] | None = None
    source_snippet: str | None = None
    retrieval_text: str | None = None
    url: str | None = None


def extract_text_from_document(filename: str, content: bytes) -> str:
    return "\n\n".join(element.content for element in extract_document_elements(filename, content))


def extract_document_elements(filename: str, content: bytes) -> list[DocumentElement]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        return _extract_plain_text_elements(content.decode("utf-8"))
    if suffix == ".docx":
        return _extract_docx_elements(content)
    raise ValueError("只支持 .txt 和 .docx 文件")


def _extract_docx_text(content: bytes) -> str:
    return "\n\n".join(element.content for element in _extract_docx_elements(content))


def _extract_docx_elements(content: bytes) -> list[DocumentElement]:
    with _open_zip_bytes(content) as archive:
        xml_text = archive.read("word/document.xml")
        relationships = _read_docx_relationships(archive)
    return _extract_docx_xml_elements(xml_text, relationships)


def _extract_plain_text_elements(text: str) -> list[DocumentElement]:
    elements: list[DocumentElement] = []
    section_title: str | None = None
    paragraph_index = 0
    raw_lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    list_buffer: list[str] = []

    def flush_list() -> None:
        nonlocal paragraph_index, list_buffer
        if not list_buffer:
            return
        paragraph_index += 1
        snippet = "\n".join(list_buffer)
        elements.append(_make_text_element("list_block", snippet, section_title, paragraph_index))
        list_buffer = []

    for index, line in enumerate(raw_lines):
        if not line:
            if _list_continues_across_blank(raw_lines, index, list_buffer):
                continue
            flush_list()
            continue
        if list_buffer and _is_list_item(line):
            list_buffer.append(line)
            continue
        if _is_list_line_at(raw_lines, index):
            list_buffer.append(line)
            continue
        if _is_list_continuation_line(raw_lines, index, list_buffer):
            list_buffer.append(line)
            continue
        flush_list()
        if _is_list_intro_line(raw_lines, index):
            list_buffer.append(line)
            continue
        if _looks_like_title(line):
            section_title = line
            paragraph_index = 0
            elements.append(DocumentElement(content=line, element_type="title", section_title=section_title))
            continue
        paragraph_index += 1
        element_type = "link_text" if _find_url(line) else "paragraph"
        elements.append(_make_text_element(element_type, line, section_title, paragraph_index, url=_find_url(line)))
    flush_list()
    return elements


def _open_zip_bytes(content: bytes) -> ZipFile:
    from io import BytesIO

    try:
        return ZipFile(BytesIO(content))
    except BadZipFile as exc:
        raise ValueError("Invalid Office file format; cannot parse.") from exc


def _extract_xml_text(xml_bytes: bytes) -> str:
    return "\n".join(_extract_xml_texts(xml_bytes))


def _extract_xml_texts(xml_bytes: bytes) -> list[str]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError("Invalid Office XML content; cannot parse.") from exc
    texts: list[str] = []
    for node in root.iter():
        if node.tag.endswith("}t") and node.text:
            texts.append(node.text.strip())
    return [text for text in texts if text]


def _extract_docx_xml_elements(xml_bytes: bytes, relationships: dict[str, str] | None = None) -> list[DocumentElement]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError("Invalid Office XML content; cannot parse.") from exc

    elements: list[DocumentElement] = []
    section_title: str | None = None
    paragraph_index = 0
    table_index_in_section = 0
    body = next((node for node in root.iter() if _local_name(node.tag) == "body"), root)
    children = list(body)
    paragraph_lines = [_paragraph_text(child) if _local_name(child.tag) == "p" else "" for child in children]
    list_buffer: list[str] = []

    def flush_list() -> None:
        nonlocal paragraph_index, list_buffer
        if not list_buffer:
            return
        paragraph_index += 1
        snippet = "\n".join(list_buffer)
        elements.append(_make_text_element("list_block", snippet, section_title, paragraph_index))
        list_buffer = []

    for index, child in enumerate(children):
        child_type = _local_name(child.tag)
        if child_type == "p":
            line = _paragraph_text(child)
            if not line:
                continue
            if _is_docx_list_paragraph(children, index):
                list_buffer.append(line)
                continue
            if _is_list_continuation_line(paragraph_lines, index, list_buffer):
                list_buffer.append(line)
                continue
            flush_list()
            if _is_docx_list_intro_paragraph(children, index, line):
                list_buffer.append(line)
                continue
            if _is_docx_title_paragraph(child, line):
                section_title = line
                table_index_in_section = 0
                paragraph_index = 0
                elements.append(DocumentElement(content=line, element_type="title", section_title=section_title))
                continue
            hyperlink = _paragraph_hyperlink(child, relationships or {})
            paragraph_index += 1
            if hyperlink:
                text, url = hyperlink
                elements.append(_make_text_element("link_text", text, section_title, paragraph_index, url=url))
            else:
                elements.append(_make_text_element("paragraph", line, section_title, paragraph_index))
            continue
        if child_type == "tbl":
            flush_list()
            table_index_in_section += 1
            elements.extend(_extract_docx_table_elements(child, section_title, table_index_in_section))
    flush_list()
    return elements


def _extract_docx_table_elements(table_node: ET.Element, section_title: str | None, table_index_in_section: int) -> list[DocumentElement]:
    rows = [_extract_docx_table_row(row) for row in table_node if _local_name(row.tag) == "tr"]
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        return []
    header = rows[0]
    data_rows = rows[1:] if len(rows) > 1 else rows
    has_header = len(rows) > 1 and any(cell.strip() for cell in header)
    elements: list[DocumentElement] = []
    for row_number, row in enumerate(data_rows, start=1):
        cells = [cell.strip() for cell in row]
        reference_text = "｜".join(cells)
        if has_header and len(header) == len(cells):
            pairs = [f"{name.strip()}：{value}" for name, value in zip(header, cells) if name.strip() or value.strip()]
            content = f"在“{section_title or '当前章节'}”中，表格说明：" + "，".join(pairs) + "。"
        else:
            content = f"在“{section_title or '当前章节'}”中，表格第 {row_number} 行：" + "，".join(cells) + "。"
        elements.append(
            DocumentElement(
                content=content,
                element_type="table_row",
                section_title=section_title,
                table_index_in_section=table_index_in_section,
                row_index=row_number,
                column_headers=header if has_header else None,
                source_snippet=reference_text,
                retrieval_text=content,
            )
        )
    return elements


def _extract_docx_table_row(row_node: ET.Element) -> list[str]:
    cells: list[str] = []
    for cell in row_node:
        if _local_name(cell.tag) != "tc":
            continue
        text = " ".join(_paragraph_text(paragraph) for paragraph in cell.iter() if _local_name(paragraph.tag) == "p")
        cells.append(re.sub(r"\s+", " ", text).strip())
    return cells


def _make_text_element(
    element_type: str,
    source_snippet: str,
    section_title: str | None,
    paragraph_index: int,
    *,
    url: str | None = None,
) -> DocumentElement:
    retrieval_text = _build_text_retrieval_text(element_type, source_snippet, section_title)
    return DocumentElement(
        content=retrieval_text,
        element_type=element_type,
        section_title=section_title,
        paragraph_index=paragraph_index,
        source_snippet=source_snippet,
        retrieval_text=retrieval_text,
        url=url,
    )


def _build_text_retrieval_text(element_type: str, source_snippet: str, section_title: str | None) -> str:
    title = section_title or "当前章节"
    if element_type == "list_block":
        compact = "；".join(line.strip() for line in source_snippet.splitlines() if line.strip())
        return f"在“{title}”中，列表说明：{compact}"
    if element_type == "link_text":
        return f"在“{title}”中出现链接文本：{source_snippet}"
    return f"在“{title}”中：{source_snippet}"


def _is_docx_list_paragraph(children: list[ET.Element], index: int) -> bool:
    paragraph = children[index]
    if _local_name(paragraph.tag) != "p":
        return False
    text = _paragraph_text(paragraph)
    if _is_docx_title_paragraph(paragraph, text):
        return False
    if _has_numbering_properties(paragraph):
        return True
    lines = [_paragraph_text(child) if _local_name(child.tag) == "p" else "" for child in children]
    return _is_list_line_at(lines, index)


def _has_numbering_properties(paragraph: ET.Element) -> bool:
    return any(_local_name(node.tag) == "numPr" for node in paragraph.iter())


def _is_list_line_at(lines: list[str], index: int) -> bool:
    line = lines[index].strip()
    if not _is_list_item(line):
        return False
    if _is_bullet_item(line):
        return True
    previous_line = _previous_non_empty_line(lines, index)
    next_line = _next_non_empty_line(lines, index)
    previous_is_list = bool(previous_line and _is_list_item(previous_line))
    next_is_list = bool(next_line and _is_list_item(next_line))
    previous_is_intro = bool(previous_line and _line_ends_with_colon(previous_line) and not _is_list_item(previous_line))
    nearby_list = _has_previous_list_item_before_blank(lines, index) or _has_next_list_item_before_blank(lines, index)
    return previous_is_list or next_is_list or previous_is_intro or nearby_list


def _is_list_intro_line(lines: list[str], index: int) -> bool:
    line = lines[index].strip()
    if not _line_ends_with_colon(line):
        return False
    return index + 1 < len(lines) and _is_list_item(lines[index + 1].strip())


def _is_list_continuation_line(lines: list[str], index: int, list_buffer: list[str]) -> bool:
    line = lines[index].strip()
    if not line or not list_buffer or _is_list_item(line):
        return False
    previous_list_item = next((item for item in reversed(list_buffer) if _is_list_item(item.strip())), None)
    if previous_list_item and _line_ends_with_colon(previous_list_item):
        return True
    return _has_next_list_item_before_blank(lines, index)


def _list_continues_across_blank(lines: list[str], index: int, list_buffer: list[str]) -> bool:
    if not list_buffer:
        return False
    previous_line = _previous_non_empty_line(lines, index)
    next_line = _next_non_empty_line(lines, index)
    if not next_line:
        return False
    if _is_list_item(next_line):
        return True
    return bool(previous_line and _is_list_item(previous_line) and _line_ends_with_colon(previous_line))


def _line_ends_with_colon(line: str) -> bool:
    stripped = line.strip()
    return stripped.endswith(":" ) or stripped.endswith(chr(0xFF1A))

def _previous_non_empty_line(lines: list[str], index: int) -> str | None:
    for cursor in range(index - 1, -1, -1):
        line = lines[cursor].strip()
        if line:
            return line
    return None


def _next_non_empty_line(lines: list[str], index: int) -> str | None:
    for cursor in range(index + 1, len(lines)):
        line = lines[cursor].strip()
        if line:
            return line
    return None


def _has_previous_list_item_before_blank(lines: list[str], index: int) -> bool:
    for cursor in range(index - 1, -1, -1):
        line = lines[cursor].strip()
        if not line:
            return False
        if _is_list_item(line):
            return True
    return False


def _has_next_list_item_before_blank(lines: list[str], index: int) -> bool:
    for cursor in range(index + 1, len(lines)):
        line = lines[cursor].strip()
        if not line:
            return False
        if _is_list_item(line):
            return True
    return False


def _is_docx_list_intro_paragraph(children: list[ET.Element], index: int, line: str) -> bool:
    if not _line_ends_with_colon(line):
        return False
    for next_child in children[index + 1 :]:
        if _local_name(next_child.tag) != "p":
            continue
        next_line = _paragraph_text(next_child)
        if not next_line:
            continue
        return _has_numbering_properties(next_child) or _is_list_item(next_line)
    return False


def _is_list_item(line: str) -> bool:
    return bool(re.match(r"^(?:[-•*+]\s+|\d+[.．、]\s+|[（(]\d+[）)]\s*)", line.strip()))


def _is_bullet_item(line: str) -> bool:
    return bool(re.match(r"^[-•*+]\s+", line.strip()))


def _paragraph_hyperlink(paragraph: ET.Element, relationships: dict[str, str]) -> tuple[str, str | None] | None:
    for hyperlink in paragraph.iter():
        if _local_name(hyperlink.tag) != "hyperlink":
            continue
        text = _paragraph_text(hyperlink)
        relationship_id = _relationship_id(hyperlink)
        if text:
            return text, relationships.get(relationship_id or "")
    return None


def _relationship_id(node: ET.Element) -> str | None:
    for key, value in node.attrib.items():
        if _local_name(key) == "id":
            return value
    return None


def _read_docx_relationships(archive: ZipFile) -> dict[str, str]:
    try:
        xml_bytes = archive.read("word/_rels/document.xml.rels")
    except KeyError:
        return {}
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return {}
    relationships: dict[str, str] = {}
    for node in root.iter():
        if _local_name(node.tag) != "Relationship":
            continue
        relationship_id = node.attrib.get("Id")
        target = node.attrib.get("Target")
        if relationship_id and target:
            relationships[relationship_id] = target
    return relationships


def _find_url(text: str) -> str | None:
    match = re.search(r"https?://[^\s)）]+", text)
    return match.group(0) if match else None


def _paragraph_text(paragraph: ET.Element) -> str:
    return "".join(
        text_node.text or ""
        for text_node in paragraph.iter()
        if _local_name(text_node.tag) == "t"
    ).strip()


def _is_docx_title_paragraph(paragraph: ET.Element, text: str) -> bool:
    style = _paragraph_style(paragraph)
    if style:
        normalized_style = style.lower()
        if normalized_style.startswith("heading") or normalized_style.startswith("title") or style.startswith("鏍囬"):
            return True
    return _looks_like_title(text)


def _paragraph_style(paragraph: ET.Element) -> str | None:
    for node in paragraph.iter():
        if _local_name(node.tag) == "pStyle":
            for key, value in node.attrib.items():
                if _local_name(key) == "val":
                    return value
    return None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _looks_like_title(text: str) -> bool:
    if len(text) > 48:
        return False
    if re.match(r"^第[一二三四五六七八九十\d]+[章节讲]", text):
        return True
    if re.match(r"^[一二三四五六七八九十]+[、.．]", text):
        return True
    if text.endswith(("。", "；", ";")):
        return False
    numbered_match = re.match(r"^[0-9]+[.．、]\s*(.+)$", text)
    if numbered_match:
        title = numbered_match.group(1).strip()
        if title.endswith(("：", ":", "。", ".", "；", ";")):
            return False
        title_keywords = ("实验", "目的", "背景", "步骤", "复习", "配置", "总结", "异步", "日志", "异常", "接口")
        return any(keyword in title for keyword in title_keywords) and len(title) <= 24
    title_keywords = ("实验", "目的", "背景", "步骤", "复习", "配置", "总结", "异步", "日志", "异常", "接口")
    return any(keyword in text for keyword in title_keywords) and len(text) <= 24


def _slide_number(slide_name: str) -> int | None:
    match = re.search(r"slide(\d+)\.xml$", slide_name)
    return int(match.group(1)) if match else None


def _slide_sort_key(slide_name: str) -> int:
    return _slide_number(slide_name) or 0


def _first_non_empty(lines: list[str]) -> str | None:
    return next((line for line in lines if line.strip()), None)
