from dataclasses import dataclass
import re

from app.documents.parsers import DocumentElement


@dataclass(frozen=True)
class TextChunk:
    index: int
    content: str
    start: int
    end: int
    page: int | None = None
    slide: int | None = None
    section_title: str | None = None
    element_type: str = "paragraph"
    section_index: int | None = None
    block_index: int | None = None
    block_title: str | None = None
    block_type: str = "normal"
    parent_text: str | None = None
    focused_text: str | None = None
    paragraph_index: int | None = None
    table_index_in_section: int | None = None
    row_index: int | None = None
    column_headers: list[str] | None = None
    source_snippet: str | None = None
    retrieval_text: str | None = None
    url: str | None = None

    @property
    def metadata(self) -> dict:
        return {
            "page": self.page,
            "slide": self.slide,
            "section_title": self.section_title,
            "element_type": self.element_type,
            "section_index": self.section_index,
            "block_index": self.block_index,
            "block_title": self.block_title,
            "block_type": self.block_type,
            "parent_text": self.parent_text,
            "focused_text": self.focused_text,
            "paragraph_index": self.paragraph_index,
            "table_index_in_section": self.table_index_in_section,
            "row_index": self.row_index,
            "column_headers": self.column_headers,
            "source_snippet": self.source_snippet,
            "retrieval_text": self.retrieval_text,
            "url": self.url,
        }


@dataclass(frozen=True)
class KnowledgeBlock:
    index: int
    section_index: int
    section_title: str | None
    block_title: str | None
    block_type: str
    block_text: str
    parent_text: str
    element_type: str = "knowledge_block"
    page: int | None = None
    slide: int | None = None
    paragraph_index: int | None = None
    table_index_in_section: int | None = None
    row_index: int | None = None
    column_headers: list[str] | None = None
    source_snippet: str | None = None
    retrieval_text: str | None = None
    url: str | None = None


def normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    compact_lines = [line for line in lines if line]
    return "\n".join(compact_lines)


def split_text(text: str, chunk_size: int = 700, overlap: int = 120) -> list[TextChunk]:
    cleaned = normalize_text(text)
    if not cleaned:
        return []
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")

    chunks: list[TextChunk] = []
    start = 0
    index = 0
    while start < len(cleaned):
        target_end = min(start + chunk_size, len(cleaned))
        end = _move_end_to_boundary(cleaned, start, target_end)
        content = cleaned[start:end].strip()
        if content:
            chunks.append(TextChunk(index=index, content=content, start=start, end=end))
            index += 1
        if end >= len(cleaned):
            break
        start = max(0, end - overlap)
    return chunks


def split_elements(elements: list[DocumentElement], chunk_size: int = 700, overlap: int = 120) -> list[TextChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")

    blocks = build_knowledge_blocks(elements)
    if not blocks:
        return []

    chunks: list[TextChunk] = []
    index = 0
    cursor = 0

    for block in blocks:
        content = normalize_text(block.block_text)
        if not content:
            continue
        metadata = {
            "page": block.page,
            "slide": block.slide,
            "section_title": block.section_title,
            "element_type": block.element_type,
            "section_index": block.section_index,
            "block_index": block.index,
            "block_title": block.block_title,
            "block_type": block.block_type,
            "parent_text": block.parent_text,
            "focused_text": block.block_text,
            "paragraph_index": block.paragraph_index,
            "table_index_in_section": block.table_index_in_section,
            "row_index": block.row_index,
            "column_headers": block.column_headers,
            "source_snippet": block.source_snippet,
            "retrieval_text": block.retrieval_text,
            "url": block.url,
        }
        if len(content) <= chunk_size:
            start = cursor
            end = cursor + len(content)
            chunks.append(_chunk_from_metadata(index, content, start, end, metadata))
            index += 1
            cursor = end
        else:
            for part in split_text(content, chunk_size=chunk_size, overlap=overlap):
                chunks.append(_chunk_from_metadata(index, part.content, cursor + part.start, cursor + part.end, metadata))
                index += 1
            cursor += len(content)
    return chunks


def build_knowledge_blocks(elements: list[DocumentElement]) -> list[KnowledgeBlock]:
    sections = _group_elements_by_section(elements)
    blocks: list[KnowledgeBlock] = []
    block_index = 0
    for section_index, section in enumerate(sections):
        section_title = section["title"]
        section_elements = section["elements"]
        parent_text = normalize_text("\n".join(element.content for element in section_elements if not _is_separator(element.content)))
        current_lines: list[str] = []
        current_title: str | None = None
        current_type = "normal"
        current_page: int | None = None
        current_slide: int | None = None

        def flush() -> None:
            nonlocal block_index, current_lines, current_title, current_type, current_page, current_slide
            block_text = normalize_text("\n".join(current_lines))
            if not block_text:
                current_lines = []
                return
            blocks.append(
                KnowledgeBlock(
                    index=block_index,
                    section_index=section_index,
                    section_title=section_title,
                    block_title=current_title,
                    block_type=current_type,
                    block_text=block_text,
                    parent_text=parent_text,
                    page=current_page,
                    slide=current_slide,
                )
            )
            block_index += 1
            current_lines = []
            current_title = None
            current_type = "normal"
            current_page = None
            current_slide = None

        for element in section_elements:
            content = normalize_text(element.content)
            if not content or _is_separator(content):
                continue
            if element.element_type == "title":
                flush()
                continue
            block_heading = _detect_block_heading(content)
            if block_heading:
                flush()
                current_title, current_type = block_heading
                current_page = element.page
                current_slide = element.slide
                current_lines = [content]
                continue

            if current_lines and current_type != "normal" and element.element_type == "paragraph":
                current_lines.append(content)
                continue

            if element.element_type in {"paragraph", "list_block", "table_row", "link_text"}:
                flush()
                blocks.append(
                    KnowledgeBlock(
                        index=block_index,
                        section_index=section_index,
                        section_title=section_title,
                        block_title=section_title,
                        block_type=element.element_type,
                        block_text=content,
                        parent_text=parent_text,
                        element_type=element.element_type,
                        page=element.page,
                        slide=element.slide,
                        paragraph_index=element.paragraph_index,
                        table_index_in_section=element.table_index_in_section,
                        row_index=element.row_index,
                        column_headers=element.column_headers,
                        source_snippet=element.source_snippet,
                        retrieval_text=element.retrieval_text,
                        url=element.url,
                    )
                )
                block_index += 1
                continue

            if not current_lines:
                current_title = section_title
                current_type = "normal"
                current_page = element.page
                current_slide = element.slide
            current_lines.append(content)
        flush()
    return blocks


def _group_elements_by_section(elements: list[DocumentElement]) -> list[dict]:
    sections: list[dict] = []
    current = {"title": None, "elements": []}
    for element in elements:
        if element.element_type == "title":
            if current["elements"]:
                sections.append(current)
            current = {"title": element.content, "elements": [element]}
            continue
        if not current["title"] and element.section_title:
            current["title"] = element.section_title
        current["elements"].append(element)
    if current["elements"]:
        sections.append(current)
    return sections


def _detect_block_heading(content: str) -> tuple[str, str] | None:
    stripped = content.strip()
    if not stripped:
        return None
    if _is_numbered_line(stripped):
        return None

    patterns = [
        (r"(.{1,40}?的作用)[：:]?$", "purpose"),
        (r"(.{1,40}?的特点)[：:]?$", "feature"),
        (r"(.{1,40}?的目的)[：:]?$", "purpose"),
        (r"(.{1,40}?的风险)[：:]?$", "risk"),
        (r"(.{1,40}?的类型)[：:]?$", "type"),
        (r"(.{1,40}?类型)[：:]?$", "type"),
        (r"(.{1,40}?的组成)[：:]?$", "component"),
        (r"(.{1,40}?核心组成)[：:]?$", "component"),
        (r"(.{1,40}?的区别如下)[：:]?$", "difference"),
        (r"(.{1,40}?的区别)[：:]?$", "difference"),
        (r"(.{1,40}?应用场景)[：:]?$", "scenario"),
        (r"(.{1,40}?注意事项)[：:]?$", "warning"),
        (r"(学习重点)[：:].*$", "review_advice"),
        (r"(如果时间有限，可以按以下顺序复习)[：:]?$", "review_advice"),
    ]
    for pattern, block_type in patterns:
        match = re.search(pattern, stripped)
        if match:
            return _clean_block_title(match.group(1)), block_type
    return None


def _clean_block_title(title: str) -> str:
    return title.strip().rstrip("：:。.")


def _is_numbered_line(content: str) -> bool:
    return bool(re.match(r"^[0-9]+[.．、]\s*", content.strip()))


def _is_separator(content: str) -> bool:
    stripped = content.strip()
    return bool(stripped) and set(stripped) <= {"=", "-", "—", "_"}


def _move_end_to_boundary(text: str, start: int, target_end: int) -> int:
    if target_end >= len(text):
        return len(text)
    boundary_chars = "\n。！？.!?；;"
    window_start = max(start + 1, target_end - 120)
    for pos in range(target_end, window_start, -1):
        if text[pos - 1] in boundary_chars:
            return pos
    return target_end


def _should_flush(buffer: list[str], buffer_meta: dict, current_meta: dict, next_content: str, chunk_size: int) -> bool:
    if not buffer:
        return False
    if buffer_meta.get("slide") != current_meta.get("slide"):
        return True
    if buffer_meta.get("page") != current_meta.get("page"):
        return True
    if current_meta.get("element_type") == "title":
        return True
    projected_length = len("\n".join([*buffer, next_content]))
    return projected_length > chunk_size


def _chunk_from_metadata(index: int, content: str, start: int, end: int, metadata: dict) -> TextChunk:
    return TextChunk(
        index=index,
        content=content,
        start=start,
        end=end,
        page=metadata.get("page"),
        slide=metadata.get("slide"),
        section_title=metadata.get("section_title"),
        element_type=metadata.get("element_type") or "paragraph",
        section_index=metadata.get("section_index"),
        block_index=metadata.get("block_index"),
        block_title=metadata.get("block_title"),
        block_type=metadata.get("block_type") or "normal",
        parent_text=metadata.get("parent_text"),
        focused_text=metadata.get("focused_text"),
        paragraph_index=metadata.get("paragraph_index"),
        table_index_in_section=metadata.get("table_index_in_section"),
        row_index=metadata.get("row_index"),
        column_headers=metadata.get("column_headers"),
        source_snippet=metadata.get("source_snippet"),
        retrieval_text=metadata.get("retrieval_text"),
        url=metadata.get("url"),
    )
