import httpx
from datetime import datetime
import json
import re
from time import perf_counter

from app.agent.router import route_question
from app.storage.database import ChunkRecord


def classify_question(question: str) -> tuple[str, str]:
    decision = route_question(question)
    return decision.intent_type, decision.reason


def build_system_answer(*, model: str | None, has_api_key: bool, answer_mode: str) -> str:
    model_text = model or "未配置"
    connection_text = "已提供 API Key，本次请求可以调用大模型。" if has_api_key else "当前没有可用 API Key，会退回本地检索式回答。"
    mode_text = {
        "learning_assistant": "学习助手模式：学习资料问题走 RAG，系统问题由系统直接回答。",
        "strict_knowledge": "严格知识库模式：回答尽量只基于知识库。",
        "open_chat": "普通聊天模式：有资料时优先使用资料，没有资料时可调用大模型通用能力。",
    }.get(answer_mode, "学习助手模式")
    return (
        "我是个人学习助手 RAG 系统，不是某一个固定的大模型。\n\n"
        f"当前模型设置：{model_text}\n"
        f"连接状态：{connection_text}\n"
        f"回答模式：{mode_text}\n\n"
        "我的主要作用是基于你导入的学习资料回答问题，并保留引用来源和检索过程。"
    )


def build_utility_answer(question: str) -> str:
    now = datetime.now()
    if any(term in question for term in ("今天几号", "今天日期")):
        return f"今天是 {now:%Y-%m-%d}。"
    return f"现在是 {now:%Y-%m-%d %H:%M:%S}。"


def build_fallback_answer(question: str, sources: list[ChunkRecord]) -> str:
    if not sources:
        return "我没有在知识库里找到足够相关的内容。你可以换个问法，或先导入更多学习资料。"
    source_lines = []
    for source in sources:
        excerpt = source.content.strip().replace("\n", " ")
        location = _format_source_location(source)
        source_lines.append(f"- {location}：{excerpt}")
    joined_sources = "\n".join(source_lines)
    return (
        f"你问的是：{question}\n\n"
        "当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：\n"
        f"{joined_sources}\n\n"
        "配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。"
    )


def build_policy_fallback_answer(
    question: str,
    sources: list[ChunkRecord],
    *,
    prompt_style: str = "direct",
    notice: str | None = None,
) -> str:
    base = build_fallback_answer(question, sources)
    if not sources:
        return base
    if prompt_style == "inferred":
        return f"{notice or '资料中没有直接写明，以下是基于资料概念的推导。'}\n\n{base}"
    if prompt_style.startswith("weak"):
        return f"{notice or '资料只提供弱相关线索，不能支撑完整答案。'}\n\n{base}"
    return base


async def generate_answer_with_openai_compatible_api(
    question: str,
    sources: list[ChunkRecord],
    *,
    base_url: str | None,
    api_key: str | None,
    model: str | None,
    prompt_style: str = "direct",
    notice: str | None = None,
) -> tuple[str, bool]:
    if not sources:
        return build_fallback_answer(question, sources), False, "no_sources"
    if not base_url or not api_key or not model:
        return build_policy_fallback_answer(question, sources, prompt_style=prompt_style, notice=notice), False, "llm_not_configured"
    context = "\n\n".join(
        f"[{_format_source_location(source)}]\n{source.content}"
        for source in sources
    )
    messages = [
        {
            "role": "system",
            "content": _build_rag_system_prompt(prompt_style, notice),
        },
        {
            "role": "user",
            "content": f"资料：\n{context}\n\n问题：{question}",
        },
    ]
    endpoint = base_url.rstrip("/") + "/chat/completions"
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            response = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages, "temperature": 0.2},
            )
            response.raise_for_status()
            payload = response.json()
            return _normalize_plain_text_answer(payload["choices"][0]["message"]["content"]), True, None
        except (httpx.HTTPError, KeyError, IndexError, TypeError):
            fallback = build_policy_fallback_answer(question, sources, prompt_style=prompt_style, notice=notice)
            return f"大模型调用失败，已退回本地检索回答。\n\n{fallback}", False, "llm_connection_failed"


def _build_rag_system_prompt(prompt_style: str, notice: str | None) -> str:
    common = (
        "你是个人学习助手。优先参考给定资料回答。"
        "不要编造引用，引用只能来自给定资料。"
    )
    if prompt_style == "why_explain":
        return (
            common
            +
            "遇到“为什么/原因”类问题时，不要逐字摘抄资料。"
            "请用自然段解释清楚原因和影响，先直接回答问题，再把表格或段落证据转成自然解释。"
            "不要强制使用固定标题，不要写成僵硬的模板。"
            "可以结合资料中的工程场景说明，但不要脱离资料编造。"
            "如果资料不足，直接说资料不足。"
        )
    if prompt_style == "inferred":
        return (
            common
            +
            "如果资料没有直接答案，但包含可支持推导的概念、公式、规则或定义，可以合理推导。"
            +
            f"回答时必须明确说明：{notice or '资料中没有直接写明，以下是基于资料概念的推导。'}"
        )
    if prompt_style.startswith("weak"):
        return (
            common
            +
            "如果资料只弱相关，必须先说明资料不足。"
            +
            "可以给出谨慎的补充解释，但必须标注补充部分不是资料结论。"
        )
    return common + "如果资料不足，直接说资料不足。回答后用简短文字提示引用来源。"


async def generate_general_answer_with_openai_compatible_api(
    question: str,
    *,
    base_url: str | None,
    api_key: str | None,
    model: str | None,
) -> tuple[str, bool, str | None]:
    if not base_url or not api_key or not model:
        return (
            _append_general_notice(
                "知识库没有检索到相关内容，并且当前没有配置可用的大模型 API。你可以导入相关资料，或在设置里配置模型后使用普通聊天模式。"
            ),
            False,
            "llm_not_configured",
        )
    messages = [
        {
            "role": "system",
            "content": (
                "你是个人学习助手。当前问题没有命中知识库资料，"
                "请用通用能力简洁回答。不要声称答案来自知识库。"
            ),
        },
        {"role": "user", "content": question},
    ]
    endpoint = base_url.rstrip("/") + "/chat/completions"
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            response = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages, "temperature": 0.3},
            )
            response.raise_for_status()
            payload = response.json()
            answer = payload["choices"][0]["message"]["content"]
            return _append_general_notice(_normalize_plain_text_answer(answer)), True, None
        except (httpx.HTTPError, KeyError, IndexError, TypeError):
            return (
                _append_general_notice("知识库没有检索到相关内容，且普通聊天模型调用失败。请检查模型设置，或导入相关资料后再问。"),
                False,
                "llm_connection_failed",
            )


async def generate_profile_answer_with_openai_compatible_api(
    question: str,
    profile: dict,
    *,
    base_url: str | None,
    api_key: str | None,
    model: str | None,
) -> tuple[str | None, bool, str | None]:
    if not base_url or not api_key or not model:
        return None, False, "llm_not_configured"
    messages = [
        {
            "role": "system",
            "content": (
                "你是个人学习助手。请只基于给定 document_profile 生成学习计划或复习建议。"
                "必须根据用户的具体时间、目标和需求调整安排。"
                "不要输出完整资料概览，不要泛泛建议看目录或看错题。"
                "如果使用 possible_exam_points，必须标注这些是系统根据资料推测的关注点。"
                "回答要可执行，优先安排资料里的核心知识点、学习重点和可能考试点。"
            ),
        },
        {
            "role": "user",
            "content": (
                "document_profile:\n"
                f"{json.dumps(profile, ensure_ascii=False, indent=2)}\n\n"
                f"用户问题：{question}"
            ),
        },
    ]
    endpoint = base_url.rstrip("/") + "/chat/completions"
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            response = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages, "temperature": 0.25},
            )
            response.raise_for_status()
            payload = response.json()
            return _normalize_plain_text_answer(payload["choices"][0]["message"]["content"]), True, None
        except (httpx.HTTPError, KeyError, IndexError, TypeError):
            return None, False, "llm_connection_failed"


def _append_general_notice(answer: str) -> str:
    cleaned = _strip_general_notice(answer).strip()
    return f"{cleaned}\n\n（本回答未基于知识库引用。）"


def _build_rag_system_prompt(prompt_style: str, notice: str | None) -> str:
    common = (
        "你是一个学习助手。请根据【资料片段】回答【用户问题】。"
        "直接回答用户的问题，用通俗、容易理解的方式解释。"
        "不要逐字照抄资料，要用自己的话整理和说明。"
        "资料中的关键术语、表名、字段名、命令、接口路径要尽量保留原样。"
        "不要编造资料中没有的事实；如果资料不足，请明确说明资料不足。"
        "引用来源由系统自动追加，你不要自己写引用、来源、参考或参考资料。"
    )
    if prompt_style == "why_explain":
        return (
            common
            + "遇到“为什么/原因”类问题时，不要逐字摘抄资料。"
            + "请先给出结论，再把资料证据转成自然解释，说明原因、影响和工程场景。"
            + "用自然段说明原因和影响，不要强制使用固定标题，不要逐字摘抄。"
            + "不要强制使用固定标题，不要写成僵硬模板。"
        )
    if prompt_style == "inferred":
        return (
            common
            + "如果资料没有直接答案，但包含可支持推导的概念、规则或定义，可以合理推导。"
            + f"回答时必须明确说明：{notice or '资料中没有直接写明，以下是基于资料概念的推导。'}"
        )
    if prompt_style.startswith("weak"):
        return (
            common
            + "如果资料只弱相关，必须先说明资料不足。"
            + "可以给出谨慎补充解释，但必须标注补充部分不是资料结论。"
        )
    return common


def strip_model_citations(answer: str) -> str:
    lines = answer.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cut_index = len(lines)
    citation_heading = re.compile(r"^\s*(引用来源|来源|参考|引用|References?)\s*[:：]?\s*$", re.IGNORECASE)
    for index, line in enumerate(lines):
        if citation_heading.match(line.strip()):
            cut_index = index
            break
    cleaned_lines = lines[:cut_index]
    while cleaned_lines and _looks_like_citation_line(cleaned_lines[-1]):
        cleaned_lines.pop()
    cleaned = "\n".join(cleaned_lines).strip()
    return cleaned or answer.strip()


def _looks_like_citation_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if re.search(r"\.(txt|docx)\s*[·・-]", stripped, flags=re.IGNORECASE):
        return True
    if re.match(r"^\[\d+\]\s+.*\.(txt|docx)", stripped, flags=re.IGNORECASE):
        return True
    return False


def _normalize_plain_text_answer(answer: str) -> str:
    lines = []
    for raw_line in answer.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line:
            lines.append("")
            continue
        if re.fullmatch(r"[-*_]{3,}", line):
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^\s*[-*+]\s+", "", line)
        line = re.sub(r"^\s*>\s*", "", line)
        line = re.sub(r"\*\*(.*?)\*\*", r"\1", line)
        line = re.sub(r"__(.*?)__", r"\1", line)
        line = re.sub(r"(?<!\*)\*(?!\*)([^*]+)(?<!\*)\*(?!\*)", r"\1", line)
        line = re.sub(r"`([^`]+)`", r"\1", line)
        lines.append(line)
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def _strip_general_notice(answer: str) -> str:
    patterns = [
        r"[>【（(]?\s*本回答未基于知识库引用[。.!！】）)]?\s*",
        r"[>【（(]?\s*本回答未基于知识库[。.!！】）)]?\s*",
        r"[>【（(]?\s*未基于知识库引用[。.!！】）)]?\s*",
        r"[>【（(]?\s*非知识库引用[。.!！】）)]?\s*",
    ]
    cleaned = answer
    for pattern in patterns:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    return cleaned


def _format_source_location(source: ChunkRecord) -> str:
    metadata = source.metadata or {}
    parts = [source.document_name]
    if metadata.get("page"):
        parts.append(f"第 {metadata['page']} 页")
    if metadata.get("slide"):
        parts.append(f"第 {metadata['slide']} 张幻灯片")
    if metadata.get("section_title"):
        parts.append(str(metadata["section_title"]))
    element_type = metadata.get("element_type")
    if element_type == "table_row":
        table_index = _chinese_ordinal(int(metadata.get("table_index_in_section") or 1))
        parts.append(f"表格{table_index}")
        if metadata.get("row_index"):
            parts.append(f"第 {metadata['row_index']} 行")
    elif element_type == "list_block":
        parts.append("列表")
    elif element_type == "link_text":
        parts.append("链接")
    else:
        parts.append("正文")
    return " · ".join(parts)


def _chinese_ordinal(number: int) -> str:
    numerals = {
        1: "一",
        2: "二",
        3: "三",
        4: "四",
        5: "五",
        6: "六",
        7: "七",
        8: "八",
        9: "九",
        10: "十",
    }
    return numerals.get(number, str(number))


async def test_openai_compatible_connection(
    *,
    base_url: str | None,
    api_key: str | None,
    model: str | None,
) -> dict:
    if not base_url or not api_key or not model:
        return {
            "ok": False,
            "message": "请先填写 Base URL、Model 和 API Key。",
            "elapsed_ms": 0,
        }

    endpoint = base_url.rstrip("/") + "/chat/completions"
    started_at = perf_counter()
    async with httpx.AsyncClient(timeout=20) as client:
        try:
            response = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "请只回复 OK，用于测试连接。"}],
                    "temperature": 0,
                    "max_tokens": 8,
                },
            )
            elapsed_ms = int((perf_counter() - started_at) * 1000)
            if response.status_code >= 400:
                return {
                    "ok": False,
                    "message": _format_llm_http_error(response.status_code, response.text),
                    "status_code": response.status_code,
                    "elapsed_ms": elapsed_ms,
                }
            payload = response.json()
            content = payload["choices"][0]["message"]["content"].strip()
            return {
                "ok": True,
                "message": "连接成功，大模型已返回响应。",
                "model": model,
                "reply_preview": content[:80],
                "elapsed_ms": elapsed_ms,
            }
        except httpx.TimeoutException:
            return {
                "ok": False,
                "message": "连接超时。请检查网络、Base URL，或稍后再试。",
                "elapsed_ms": int((perf_counter() - started_at) * 1000),
            }
        except httpx.RequestError:
            return {
                "ok": False,
                "message": "无法连接到模型服务。请检查 Base URL 是否正确。",
                "elapsed_ms": int((perf_counter() - started_at) * 1000),
            }
        except (KeyError, IndexError, TypeError, ValueError):
            return {
                "ok": False,
                "message": "模型服务有响应，但返回格式不是 OpenAI-compatible chat/completions。",
                "elapsed_ms": int((perf_counter() - started_at) * 1000),
            }


def _format_llm_http_error(status_code: int, response_text: str) -> str:
    if status_code in {401, 403}:
        return "认证失败。通常是 API Key 错误、没有权限，或账号额度不可用。"
    if status_code == 404:
        return "接口或模型不存在。请检查 Base URL 是否应该带 /v1，以及 Model 名称是否正确。"
    if status_code == 429:
        return "请求被限流或额度不足。请检查账号额度，稍后再试。"
    if status_code >= 500:
        return "模型服务端异常。可能是服务商临时故障。"
    excerpt = response_text[:160].replace("\n", " ")
    return f"模型服务返回 HTTP {status_code}：{excerpt}"
