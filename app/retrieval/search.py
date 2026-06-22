from dataclasses import dataclass
import re

from app.agent.document_selector import strong_term_hits
from app.retrieval.embeddings import HashEmbeddingModel, cosine_similarity
from app.storage.database import ChunkRecord


@dataclass(frozen=True)
class SearchResult:
    chunk: ChunkRecord
    score: float
    vector_score: float
    keyword_score: float
    structure_score: float
    matched_terms: list[str]


def search_chunks(
    query: str,
    chunks: list[ChunkRecord],
    embedder: HashEmbeddingModel,
    top_k: int = 5,
    score_threshold: float = 0.12,
) -> list[SearchResult]:
    try:
        query_embedding = embedder.embed(query)
    except Exception:
        embedding_dimensions = next((len(chunk.embedding) for chunk in chunks if chunk.embedding), 0)
        query_embedding = [0.0] * embedding_dimensions
    results: list[SearchResult] = []
    for chunk in chunks:
        vector_score = cosine_similarity(query_embedding, chunk.embedding)
        keyword_score, matched_terms = _keyword_score(query, chunk.content)
        if not _passes_keyword_gate(query, chunk.content, matched_terms):
            continue
        if not _passes_required_evidence_gate(query, chunk.content):
            continue
        structure_score = _structure_score(query, chunk)
        final_score = round(
            ((vector_score * 0.45) + (keyword_score * 0.40) + (structure_score * 0.15))
            * _content_richness_factor(chunk)
            * _query_focus_factor(query, chunk),
            6,
        )
        results.append(
            SearchResult(
                chunk=chunk,
                score=final_score,
                vector_score=vector_score,
                keyword_score=keyword_score,
                structure_score=structure_score,
                matched_terms=matched_terms,
            )
        )
    ranked = sorted(results, key=lambda result: result.score, reverse=True)
    selected = _select_diverse_results([result for result in ranked if _is_relevant(result, score_threshold)], top_k)
    return _expand_heading_context(selected, chunks)


def _passes_keyword_gate(query: str, content: str, matched_terms: list[str] | None = None) -> bool:
    ascii_terms = [term for term in re.findall(r"[a-zA-Z][a-zA-Z0-9_+-]{1,}", query.lower())]
    if not ascii_terms:
        return True
    compact_query = "".join(query.split()).lower()
    if matched_terms is not None:
        if any(term in matched_terms for term in ascii_terms):
            return True
        if "区别" in compact_query or len(ascii_terms) >= 2:
            return False
        return any(not re.search(r"[a-zA-Z]", term) for term in matched_terms)
    lowered_content = content.lower()
    return any(term in lowered_content for term in ascii_terms)


def _passes_required_evidence_gate(query: str, content: str) -> bool:
    compact_query = "".join(query.split()).lower()
    compact_content = "".join(content.split()).lower()
    if "风险" in compact_query and "风险" not in compact_content:
        return False
    return True


def _keyword_score(query: str, content: str) -> tuple[float, list[str]]:
    query_terms = _extract_query_terms(query)
    if not query_terms:
        return 0.0, []
    lowered_content = content.lower()
    matched = [term for term in query_terms if term in lowered_content]
    strong_hits = strong_term_hits(query, content)
    matched.extend(strong_hits)
    matched.extend(_conceptual_matches(query, content))
    if not matched:
        return 0.0, []
    coverage = len(set(matched)) / len(set(query_terms))
    important_bonus = min(0.25, sum(0.05 for term in matched if _is_important_term(term)))
    strong_bonus = min(0.45, 0.22 * len(strong_hits))
    return min(1.0, coverage + important_bonus + strong_bonus), sorted(set(matched), key=len, reverse=True)


def _extract_query_terms(query: str) -> list[str]:
    lowered = query.lower()
    terms = re.findall(r"[a-zA-Z][a-zA-Z0-9_+-]{1,}", lowered)
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", lowered):
        if run in CHINESE_STOP_TERMS:
            continue
        for token in _meaningful_chinese_tokens(run):
            if token not in CHINESE_STOP_TERMS:
                terms.append(token)
    return sorted(set(terms), key=len, reverse=True)


def _meaningful_chinese_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    domain_terms = [
        "路由引入",
        "自动汇总",
        "水平分割",
        "网络测试",
        "配置优化",
        "防火墙",
        "实验目的",
        "实验背景",
    ]
    tokens.extend(term for term in domain_terms if term in text)
    tokens.extend(_split_chinese_by_stopwords(text))
    for size in (4, 3, 2):
        tokens.extend(text[index:index + size] for index in range(0, max(0, len(text) - size + 1)))
    return [token for token in tokens if len(token) >= 2 and token not in CHINESE_STOP_TERMS]


def _split_chinese_by_stopwords(text: str) -> list[str]:
    pattern = "|".join(re.escape(term) for term in sorted(CHINESE_STOP_TERMS, key=len, reverse=True))
    return [part for part in re.split(pattern, text) if len(part) >= 2]


def _is_important_term(term: str) -> bool:
    return bool(re.search(r"[a-zA-Z]", term)) or len(term) >= 4


def _conceptual_matches(query: str, content: str) -> list[str]:
    compact_query = "".join(query.split()).lower()
    compact_content = "".join(content.split()).lower()
    matches: list[str] = []
    if any(term in compact_query for term in ("文档导入", "导入任务", "文件导入")) and any(
        term in compact_content for term in ("pdf解析", "分块", "向量化", "job_id", "进度")
    ):
        matches.append("文档导入")
    if any(term in compact_query for term in ("异步处理", "适合异步", "异步")) and any(
        term in compact_content for term in ("适合异步", "是否适合异步", "耗时长", "可能失败", "需要进度")
    ):
        matches.append("异步处理")
    return matches


def _is_relevant(result: SearchResult, score_threshold: float) -> bool:
    if any(re.search(r"[a-zA-Z]", term) for term in result.matched_terms) and result.keyword_score >= 0.15 and result.score >= 0.04:
        return True
    if any(term in result.matched_terms for term in STRONG_RELEVANCE_TERMS) and result.keyword_score >= 0.3:
        return True
    if result.keyword_score >= 0.12 and result.score >= 0.08:
        return True
    if result.structure_score >= 0.45 and result.score >= 0.08:
        return True
    return result.score >= score_threshold and result.vector_score >= 0.16


def _content_richness_factor(chunk: ChunkRecord) -> float:
    metadata = chunk.metadata or {}
    content_length = len(chunk.content.strip())
    if metadata.get("element_type") == "title" and content_length < 60:
        return 0.65
    if content_length < 24:
        return 0.7
    return 1.0


def _select_diverse_results(results: list[SearchResult], top_k: int) -> list[SearchResult]:
    selected: list[SearchResult] = []
    seen_keys: set[tuple] = set()
    for result in results:
        metadata = result.chunk.metadata or {}
        block_index = metadata.get("block_index")
        key = (
            result.chunk.document_id,
            block_index if block_index is not None else f"chunk:{result.chunk.chunk_index}",
        )
        if key in seen_keys:
            continue
        selected.append(_apply_focused_text(result))
        seen_keys.add(key)
        if len(selected) >= top_k:
            break
    return selected


def _apply_focused_text(result: SearchResult) -> SearchResult:
    metadata = dict(result.chunk.metadata or {})
    focused_text = str(metadata.get("focused_text") or "").strip()
    if not focused_text or len(focused_text) <= len(result.chunk.content.strip()):
        return result
    metadata["focused_text_used"] = True
    focused_chunk = ChunkRecord(
        id=result.chunk.id,
        document_id=result.chunk.document_id,
        document_name=result.chunk.document_name,
        chunk_index=result.chunk.chunk_index,
        content=focused_text,
        embedding=result.chunk.embedding,
        metadata=metadata,
    )
    return SearchResult(
        chunk=focused_chunk,
        score=result.score,
        vector_score=result.vector_score,
        keyword_score=result.keyword_score,
        structure_score=result.structure_score,
        matched_terms=result.matched_terms,
    )


def _expand_heading_context(results: list[SearchResult], chunks: list[ChunkRecord]) -> list[SearchResult]:
    chunks_by_location = {
        (chunk.document_id, chunk.chunk_index): chunk
        for chunk in chunks
    }
    expanded_results: list[SearchResult] = []
    covered_locations: set[tuple[int, int]] = set()
    for result in results:
        location = (result.chunk.document_id, result.chunk.chunk_index)
        if location in covered_locations:
            continue
        expanded = _expand_single_result(result, chunks_by_location)
        expanded_results.append(expanded)
        metadata = expanded.chunk.metadata or {}
        expanded_indexes = metadata.get("expanded_chunk_indexes") or [expanded.chunk.chunk_index]
        for chunk_index in expanded_indexes:
            covered_locations.add((expanded.chunk.document_id, int(chunk_index)))
    return expanded_results


def _expand_single_result(
    result: SearchResult,
    chunks_by_location: dict[tuple[int, int], ChunkRecord],
    *,
    max_chars: int = 900,
    max_neighbors: int = 5,
) -> SearchResult:
    if not _needs_context_expansion(result.chunk):
        return result

    pieces = [result.chunk.content.strip()]
    expanded_indexes = [result.chunk.chunk_index]
    for offset in range(1, max_neighbors + 1):
        neighbor = chunks_by_location.get((result.chunk.document_id, result.chunk.chunk_index + offset))
        if not neighbor:
            break
        if offset > 1 and _looks_like_next_section_boundary(neighbor):
            break
        next_piece = neighbor.content.strip()
        if not next_piece:
            continue
        if len("\n".join([*pieces, next_piece])) > max_chars:
            break
        pieces.append(next_piece)
        expanded_indexes.append(neighbor.chunk_index)
        if _looks_like_next_section_boundary(neighbor):
            break

    if len(expanded_indexes) == 1:
        return result

    metadata = dict(result.chunk.metadata or {})
    metadata["context_expanded"] = True
    metadata["expanded_chunk_indexes"] = expanded_indexes
    expanded_chunk = ChunkRecord(
        id=result.chunk.id,
        document_id=result.chunk.document_id,
        document_name=result.chunk.document_name,
        chunk_index=result.chunk.chunk_index,
        content="\n".join(pieces),
        embedding=result.chunk.embedding,
        metadata=metadata,
    )
    return SearchResult(
        chunk=expanded_chunk,
        score=result.score,
        vector_score=result.vector_score,
        keyword_score=result.keyword_score,
        structure_score=result.structure_score,
        matched_terms=result.matched_terms,
    )


def _needs_context_expansion(chunk: ChunkRecord) -> bool:
    content = chunk.content.strip()
    metadata = chunk.metadata or {}
    if len(content) > 260:
        return False
    if metadata.get("element_type") == "title":
        return True
    if content.endswith(("：", ":")):
        return True
    if "如下" in content:
        return True
    return bool(re.match(r"^[0-9]+[.．、]\s*", content))


def _looks_like_next_section_boundary(chunk: ChunkRecord) -> bool:
    content = chunk.content.strip()
    if re.match(r"^[一二三四五六七八九十]+[、.．]", content):
        return True
    if re.match(r"^第[一二三四五六七八九十\d]+[章节讲]", content):
        return True
    return False


def _query_focus_factor(query: str, chunk: ChunkRecord) -> float:
    content = chunk.content.strip()
    compact_query = "".join(query.split()).lower()
    compact_content = "".join(content.split()).lower()
    factor = 1.0

    if any(marker in content for marker in ("本资料主要包含", "本资料的学习重点包括", "可能考试点", "资料外边界")):
        factor *= 0.72
    if _is_short_outline_item(content):
        factor *= 0.62

    if "风险" in compact_query and "风险" not in compact_content:
        factor *= 0.55
    if "区别" in compact_query and "区别" not in compact_content:
        factor *= 0.65
    if "作用" in compact_query and "作用" not in compact_content:
        factor *= 0.7

    if "区别" in compact_query and ("区别如下" in compact_content or "不同：" in compact_content):
        factor *= 1.35
    if "风险" in compact_query and "风险：" in compact_content:
        factor *= 1.35
    if "作用" in compact_query and "作用：" in compact_content:
        factor *= 1.25
    if "组成" in compact_query and any(marker in compact_content for marker in ("组成：", "包含三个核心组成")):
        factor *= 1.25
    metadata = chunk.metadata or {}
    if metadata.get("element_type") == "table_row" and "适合异步" in compact_query:
        if "适合" in compact_content and "不一定" not in compact_content:
            factor *= 1.35
        if "不一定" in compact_content:
            factor *= 0.65
    return factor


def _structure_score(query: str, chunk: ChunkRecord) -> float:
    metadata = chunk.metadata or {}
    block_type = metadata.get("block_type")
    compact_query = "".join(query.split()).lower()
    score = 0.0
    intent_to_type = {
        "作用": "purpose",
        "类型": "type",
        "组成": "component",
        "部分": "component",
        "区别": "difference",
        "风险": "risk",
        "特点": "feature",
        "场景": "scenario",
        "复习": "review_advice",
    }
    for marker, expected_type in intent_to_type.items():
        if marker in compact_query and block_type == expected_type:
            score += 0.45
    block_title = str(metadata.get("block_title") or "")
    if block_title and any(marker in block_title for marker in ("作用", "类型", "组成", "区别", "风险", "特点", "场景")):
        for marker in ("作用", "类型", "组成", "区别", "风险", "特点", "场景"):
            if marker in compact_query and marker in block_title:
                score += 0.25
    if metadata.get("focused_text"):
        score += 0.1
    if metadata.get("element_type") == "table_row":
        score += 0.18
        if any(marker in compact_query for marker in ("为什么", "为何", "原因", "是否", "适合", "异步")):
            score += 0.22
    if metadata.get("element_type") == "list_block":
        score += 0.18
        if any(marker in compact_query for marker in ("作用", "类型", "组成", "步骤", "有哪些", "什么")):
            score += 0.18
    if metadata.get("element_type") == "link_text":
        score += 0.15
    return min(1.0, score)


def _is_short_outline_item(content: str) -> bool:
    if len(content) > 90:
        return False
    if not re.match(r"^[0-9]+[.．、]\s*", content):
        return False
    return not any(marker in content for marker in ("：", ":", "如下"))


CHINESE_STOP_TERMS = {
    "什么",
    "怎么",
    "为什么",
    "一下",
    "一个",
    "这个",
    "那个",
    "哪些",
    "具体",
    "能做",
    "作用",
    "有关",
    "资料",
    "内容",
    "如何",
    "是否",
    "需要",
    "就是",
    "是什么",
}


STRONG_RELEVANCE_TERMS = {
    "import_jobs",
    "document_chunks",
    "cancel_requested",
    "job_id",
    "nova",
    "glance",
    "neutron",
    "keystone",
    "docker",
    "embedding",
    "retriever",
    "systemctl",
    "journalctl",
}
