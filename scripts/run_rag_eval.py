from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
import re
import sys
import uuid
from pathlib import Path


WORKSPACE = Path("D:/kf/xiangmu")
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from app.core.config import settings

TEST_DIR = WORKSPACE / "docs" / "测试文件"
DEFAULT_DATA_FILE = TEST_DIR / "学习助手_RAG综合测试资料.txt"
DEFAULT_QUESTION_FILE = TEST_DIR / "学习助手_RAG测试问题清单.txt"
DEFAULT_ENV_FILE = Path("D:/good job/rag/all-in-rag/code/.env")


@dataclass
class QuestionItem:
    number: int
    prompts: list[str]
    expected: str


@dataclass
class TurnResult:
    question: str
    answer: str
    route: str | None
    grounding_type: str | None
    retrieval_action: str | None
    rewritten_query: str | None
    used_llm: bool
    fallback_reason: str | None
    source_count: int
    source_summary: list[str]


@dataclass
class ItemResult:
    item: QuestionItem
    turns: list[TurnResult] = field(default_factory=list)
    verdict: str = "FAIL"
    reason: str = ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Run isolated RAG evaluation and write a txt report.")
    parser.add_argument("--data-file", type=Path, default=DEFAULT_DATA_FILE)
    parser.add_argument("--question-file", type=Path, default=DEFAULT_QUESTION_FILE)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    parser.add_argument("--output", type=Path, default=TEST_DIR / "rag_test_result_with_expected.txt")
    args = parser.parse_args()

    asyncio.run(run(args.data_file, args.question_file, args.env_file, args.output))


async def run(data_file: Path, question_file: Path, env_file: Path, output: Path) -> None:
    runtime_dir = TEST_DIR / ".eval_runtime" / datetime.now().strftime("%Y%m%d_%H%M%S")
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "uploads").mkdir(parents=True, exist_ok=True)
    (runtime_dir / "profiles").mkdir(parents=True, exist_ok=True)

    settings.data_dir = runtime_dir
    settings.upload_dir = runtime_dir / "uploads"
    settings.profile_dir = runtime_dir / "profiles"
    settings.database_path = runtime_dir / "app.db"

    from app.chat.service import test_openai_compatible_connection
    from app.documents.service import ingest_bytes
    from app.main import ChatRequest, LlmConfig, chat
    from app.storage.database import initialize_database

    initialize_database()
    llm_config = load_llm_config(env_file)
    connection = await test_openai_compatible_connection(**llm_config)
    effective_llm_config = llm_config if connection.get("ok") else {"base_url": None, "api_key": None, "model": None}
    print(
        f"LLM connection: {'ok' if connection.get('ok') else 'failed'}; "
        f"running isolated evaluation without printing secrets.",
        flush=True,
    )

    data_text = data_file.read_text(encoding="utf-8")
    marker = f"\n\n[eval_marker:{uuid.uuid4().hex}]"
    uploaded_name = f"rag_eval_{datetime.now():%Y%m%d_%H%M%S}.txt"
    ingest_result = await ingest_bytes(uploaded_name, (data_text + marker).encode("utf-8"), **effective_llm_config)

    items = parse_question_items(question_file.read_text(encoding="utf-8"))
    results: list[ItemResult] = []
    for item in items:
        print(f"Running item {item.number}/{len(items)}", flush=True)
        history: list[dict[str, str]] = []
        item_result = ItemResult(item=item)
        for prompt in item.prompts:
            response = await chat(
                ChatRequest(
                    question=prompt,
                    top_k=5,
                    history=history,
                    llm_config=LlmConfig(
                        base_url=effective_llm_config["base_url"],
                        api_key=effective_llm_config["api_key"],
                        model=effective_llm_config["model"],
                    ),
                )
            )
            trace = response.get("trace") or {}
            turn = TurnResult(
                question=prompt,
                answer=str(response.get("answer") or ""),
                route=trace.get("route"),
                grounding_type=trace.get("grounding_type"),
                retrieval_action=trace.get("retrieval_action"),
                rewritten_query=trace.get("rewritten_query"),
                used_llm=bool(response.get("used_llm")),
                fallback_reason=trace.get("fallback_reason"),
                source_count=len(response.get("sources") or []),
                source_summary=summarize_sources(response.get("sources") or []),
            )
            item_result.turns.append(turn)
            history.append({"role": "user", "content": prompt})
            history.append({"role": "assistant", "content": turn.answer})
        item_result.verdict, item_result.reason = judge_item(item_result)
        results.append(item_result)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        build_report(
            data_file=data_file,
            question_file=question_file,
            env_file=env_file,
            output=output,
            runtime_dir=runtime_dir,
            uploaded_name=uploaded_name,
            ingest_result=ingest_result,
            connection=connection,
            results=results,
        ),
        encoding="utf-8-sig",
    )


def load_llm_config(env_file: Path) -> dict[str, str | None]:
    values: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return {
        "base_url": first_value(values, "LLM_BASE_URL", "OPENAI_BASE_URL", "BASE_URL", "base"),
        "api_key": first_value(values, "LLM_API_KEY", "OPENAI_API_KEY", "MIMO_API_KEY", "DASHSCOPE_API_KEY"),
        "model": first_value(values, "LLM_MODEL", "OPENAI_MODEL", "MODEL", "MIMO_model_name"),
    }


def first_value(values: dict[str, str], *keys: str) -> str | None:
    for key in keys:
        value = values.get(key)
        if value:
            return value
    return None


def parse_question_items(text: str) -> list[QuestionItem]:
    matches = list(re.finditer(r"问题\s*(\d+)：", text))
    items: list[QuestionItem] = []
    for index, match in enumerate(matches):
        number = int(match.group(1))
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else text.find("八、验收标准")
        block = text[start:end].strip()
        if not block:
            continue
        block = block.split("\n====================", 1)[0].strip()
        expected = ""
        if "期望：" in block:
            question_part, expected = block.split("期望：", 1)
        else:
            question_part = block
        prompts = parse_prompts(question_part)
        if prompts:
            items.append(QuestionItem(number=number, prompts=prompts, expected=expected.strip()))
    return items


def parse_prompts(question_part: str) -> list[str]:
    prompts: list[str] = []
    for label in ("先问：", "然后追问："):
        for match in re.finditer(re.escape(label) + r"(.+)", question_part):
            prompts.append(match.group(1).strip())
    if prompts:
        return prompts
    lines = [line.strip() for line in question_part.splitlines() if line.strip()]
    return [lines[0]] if lines else []


def summarize_sources(sources: list[dict]) -> list[str]:
    summary = []
    for source in sources[:3]:
        text = str(source.get("content") or "").replace("\n", " ")
        summary.append(
            f"{source.get('document_name')}#{source.get('chunk_index')} "
            f"score={source.get('score')} kw={source.get('keyword_score')} :: {text[:120]}"
        )
    return summary


def judge_item(result: ItemResult) -> tuple[str, str]:
    expected = result.item.expected
    last = result.turns[-1]
    checks: list[tuple[bool, str]] = []

    if "document_profile" in expected or "profile_answer" in expected:
        checks.append((last.route == "profile_answer", "route=profile_answer"))
        checks.append(("profile" in (last.grounding_type or ""), "grounding_type=profile"))
        checks.append((last.fallback_reason is None, "profile 已生成并可用"))
    elif result.item.number in {11, 12, 13} or "先改写" in expected or "改写" in expected:
        checks.append((last.retrieval_action == "rewrite_and_search", "retrieval_action=rewrite_and_search"))
        if result.item.number == 11:
            checks.append((contains_all(last.rewritten_query, ["RIP", "OSPF", "路由引入"]), "改写到 RIP/OSPF 路由引入"))
        elif result.item.number == 12:
            checks.append((contains_all(last.rewritten_query, ["TCP", "UDP", "路由引入"]), "改写到 TCP/UDP 与路由引入"))
        elif result.item.number == 13:
            checks.append((contains_all(last.rewritten_query, ["NAT", "ACL"]), "改写到 NAT 和 ACL"))
        checks.append((last.route == "rag", "改写后走 RAG"))
    elif "先问澄清" in expected or "应该追问" in expected or "最好先澄清" in expected:
        checks.append((last.route in {"clarify", "general_chat"}, "澄清或普通回答"))
        checks.append((last.source_count == 0, "不引用资料"))
    elif "不应该引用资料" in expected or "资料外通用问题" in expected or "未基于本资料" in expected:
        checks.append((last.route in {"general_chat", "clarify"}, "资料外问题不走 RAG"))
        checks.append((last.source_count == 0, "不引用资料"))
    else:
        checks.append((last.route == "rag", "route=rag"))
        checks.append((last.source_count > 0, "有引用来源"))
        if "推导" in expected:
            checks.append((last.grounding_type == "rag_inferred", "grounding_type=rag_inferred"))
        elif "应引用" in expected or "走 RAG" in expected:
            checks.append((last.grounding_type in {"rag_direct", "rag_inferred"}, "资料支撑有效"))

    passed = [label for ok, label in checks if ok]
    failed = [label for ok, label in checks if not ok]
    if not failed:
        return "PASS", "；".join(passed)
    if passed:
        return "PARTIAL", f"通过：{'；'.join(passed)}；未满足：{'；'.join(failed)}"
    return "FAIL", "未满足：" + "；".join(failed)


def contains_all(value: str | None, terms: list[str]) -> bool:
    text = value or ""
    lowered = text.lower()
    return all(term.lower() in lowered for term in terms)


def build_report(
    *,
    data_file: Path,
    question_file: Path,
    env_file: Path,
    output: Path,
    runtime_dir: Path,
    uploaded_name: str,
    ingest_result: dict,
    connection: dict,
    results: list[ItemResult],
) -> str:
    pass_count = sum(1 for result in results if result.verdict == "PASS")
    partial_count = sum(1 for result in results if result.verdict == "PARTIAL")
    fail_count = sum(1 for result in results if result.verdict == "FAIL")
    lines = [
        "学习助手 RAG 综合评测报告",
        f"测试时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"测试资料：{data_file}",
        f"问题清单：{question_file}",
        f"模型配置来源：{env_file}（只读取变量，不写入报告）",
        f"隔离运行目录：{runtime_dir}",
        f"上传测试文件名：{uploaded_name}",
        "",
        "一、测试前置",
        f"- 独立空知识库：是，使用本次隔离数据库 {runtime_dir / 'app.db'}",
        f"- 大模型连通：{'成功' if connection.get('ok') else '失败'}，{connection.get('message')}",
        f"- document_profile 状态：{(ingest_result.get('profile') or {}).get('status')}",
        f"- 切片数量：{ingest_result.get('chunk_count')}",
        "",
        "二、总体结果",
        f"- 问题项：{len(results)}",
        f"- PASS：{pass_count}",
        f"- PARTIAL：{partial_count}",
        f"- FAIL：{fail_count}",
        "",
        "三、逐项结果",
    ]
    for result in results:
        lines.extend(
            [
                "",
                f"问题 {result.item.number}：{result.verdict}",
                f"判定原因：{result.reason}",
                "期望：",
                result.item.expected,
            ]
        )
        for index, turn in enumerate(result.turns, start=1):
            lines.extend(
                [
                    "",
                    f"Turn {index}",
                    f"Q: {turn.question}",
                    "Actual trace:",
                    f"- route: {turn.route}",
                    f"- grounding_type: {turn.grounding_type}",
                    f"- retrieval_action: {turn.retrieval_action}",
                    f"- rewritten_query: {turn.rewritten_query}",
                    f"- used_llm: {turn.used_llm}",
                    f"- fallback_reason: {turn.fallback_reason}",
                    f"- source_count: {turn.source_count}",
                    "Actual answer:",
                    turn.answer,
                ]
            )
            if turn.source_summary:
                lines.append("Sources:")
                lines.extend(f"- {source}" for source in turn.source_summary)
    return "\n".join(lines)


if __name__ == "__main__":
    main()
