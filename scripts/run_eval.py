from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _disable_dotenv_loading() -> None:
    import dotenv

    dotenv.load_dotenv = lambda *args, **kwargs: False


def _force_local_eval_environment() -> None:
    os.environ["EMBEDDING_PROVIDER"] = "hash"
    os.environ["EMBEDDING_MODEL"] = "hash"
    os.environ["EMBEDDING_DIMENSIONS"] = "384"
    for name in (
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_MODEL",
        "DASHSCOPE_API_KEY",
        "EMBEDDING_API_KEY",
        "DASHSCOPE_ENV_FILE",
    ):
        os.environ.pop(name, None)


def _load_app(runtime_root: Path):
    _disable_dotenv_loading()
    _force_local_eval_environment()

    from app.core.config import settings
    from app.main import app
    from app.storage.database import initialize_database

    settings.data_dir = runtime_root / "data"
    settings.upload_dir = runtime_root / "uploads"
    settings.profile_dir = runtime_root / "profiles"
    settings.database_path = runtime_root / "app.db"
    settings.embedding_provider = "hash"
    settings.embedding_model = "hash"
    settings.embedding_dimensions = 384
    settings.embedding_api_key = None
    settings.embedding_api_key_file = None
    settings.llm_base_url = None
    settings.llm_api_key = None
    settings.llm_model = None
    initialize_database()
    return app


def run_evaluation(
    *,
    cases_path: Path,
    output_path: Path,
    material_path: Path,
    runtime_root: Path | None = None,
) -> dict:
    from fastapi.testclient import TestClient

    cases_path = cases_path.resolve()
    output_path = output_path.resolve()
    material_path = material_path.resolve()
    runtime_root = (runtime_root or PROJECT_ROOT / ".tmp" / f"rag-eval-{uuid4().hex}").resolve()
    if PROJECT_ROOT not in runtime_root.parents:
        raise RuntimeError(f"Refusing eval runtime outside project: {runtime_root}")
    if runtime_root.exists():
        shutil.rmtree(runtime_root)
    runtime_root.mkdir(parents=True, exist_ok=True)

    app = _load_app(runtime_root)
    client = TestClient(app)
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    material = material_path.read_bytes()
    ingest_response = client.post(
        "/api/documents/ingest",
        files={"file": ("showcase_rag_eval_material.txt", material, "text/plain")},
    )
    ingest_response.raise_for_status()

    records = []
    for case in cases:
        conversation_id = f"eval-{case['id']}"
        _seed_conversation(client, case, conversation_id)
        response = client.post(
            "/api/chat",
            json={
                "question": case["question"],
                "top_k": int(case.get("top_k", 3)),
                "conversation_id": conversation_id,
            },
        )
        response.raise_for_status()
        payload = response.json()
        record = _judge_case(case, payload)
        records.append(record)

    summary = _summarize(records)
    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "cases_path": str(cases_path),
        "material_path": str(material_path),
        "runtime_root": str(runtime_root),
        "summary": summary,
        "records": records,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(_render_markdown(result), encoding="utf-8")
    output_path.with_suffix(".raw.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result


def _seed_conversation(client, case: dict, conversation_id: str) -> None:
    for item in case.get("history", []):
        if item.get("role") != "user":
            continue
        seed_response = client.post(
            "/api/chat",
            json={
                "question": item["content"],
                "top_k": int(case.get("top_k", 3)),
                "conversation_id": conversation_id,
            },
        )
        seed_response.raise_for_status()


def _judge_case(case: dict, payload: dict) -> dict:
    answer = str(payload.get("answer") or "")
    sources = payload.get("sources") or []
    trace = payload.get("trace") or {}
    expected_keywords = list(case.get("expected_keywords") or [])
    expected_source_contains = list(case.get("expected_source_contains") or [])
    should_use_rag = bool(case.get("should_use_rag"))
    expected_rewritten_contains = list(case.get("expected_rewritten_contains") or [])

    source_text = json.dumps(sources, ensure_ascii=False)
    trace_text = json.dumps(trace, ensure_ascii=False)
    keyword_hits = [keyword for keyword in expected_keywords if keyword in answer]
    source_hits = [needle for needle in expected_source_contains if needle in source_text]
    retrieval_ok = bool(sources) if should_use_rag else not sources
    citation_ok = all(needle in source_text for needle in expected_source_contains)
    refusal_ok = True
    if case["case_type"] == "out_of_scope_refusal":
        refusal_ok = not sources and (
            "未基于知识库" in answer
            or "知识库没有" in answer
            or trace.get("route") == "general_chat"
            or trace.get("grounding_type") == "unsupported"
        )
    followup_ok = True
    if case["case_type"] == "followup_rewrite":
        rewritten_query = str(trace.get("rewritten_query") or "")
        followup_ok = bool(trace.get("is_followup")) and all(
            term in rewritten_query for term in expected_rewritten_contains
        )

    failures = []
    if should_use_rag and not retrieval_ok:
        failures.append("没有返回引用来源")
    if not should_use_rag and not refusal_ok:
        failures.append("资料外问题没有明确走资料外或普通回答路径")
    missing_keywords = [keyword for keyword in expected_keywords if keyword not in keyword_hits]
    if missing_keywords:
        failures.append("回答缺少关键词：" + "、".join(missing_keywords))
    if expected_source_contains and not citation_ok:
        failures.append("来源缺少预期片段：" + "、".join(expected_source_contains))
    if case["case_type"] == "followup_rewrite" and not followup_ok:
        failures.append("追问改写未命中预期")

    return {
        "id": case["id"],
        "case_type": case["case_type"],
        "question": case["question"],
        "answer_summary": _clip(answer, 120),
        "answer": answer,
        "sources": sources,
        "trace": {
            "route": trace.get("route"),
            "rewritten_query": trace.get("rewritten_query"),
            "is_followup": trace.get("is_followup"),
            "inherited_document": trace.get("inherited_document"),
            "answer_generation": trace.get("answer_generation"),
            "profile_used": trace.get("profile_used"),
            "used_source_count": trace.get("used_source_count"),
        },
        "keyword_hits": keyword_hits,
        "source_hits": source_hits,
        "retrieval_ok": retrieval_ok,
        "citation_ok": citation_ok,
        "refusal_ok": refusal_ok,
        "followup_ok": followup_ok,
        "passed": not failures,
        "failure_reason": "；".join(failures) if failures else "无",
        "next_step": "无" if not failures else "检查检索召回、来源筛选或回答策略。",
        "raw_trace": trace_text,
    }


def _summarize(records: list[dict]) -> dict:
    total = len(records)
    rag_records = [record for record in records if record["case_type"] != "out_of_scope_refusal"]
    source_records = [record for record in records if record["sources"]]
    refusal_records = [record for record in records if record["case_type"] == "out_of_scope_refusal"]
    followup_records = [record for record in records if record["case_type"] == "followup_rewrite"]
    return {
        "total_cases": total,
        "passed_cases": sum(1 for record in records if record["passed"]),
        "retrieval_hit_rate": _rate(sum(1 for record in rag_records if record["retrieval_ok"]), len(rag_records)),
        "citation_accuracy": _rate(sum(1 for record in source_records if record["citation_ok"]), len(source_records)),
        "out_of_scope_refusal_rate": _rate(
            sum(1 for record in refusal_records if record["refusal_ok"]), len(refusal_records)
        ),
        "followup_rewrite_success_rate": _rate(
            sum(1 for record in followup_records if record["followup_ok"]), len(followup_records)
        ),
        "overall_pass_rate": _rate(sum(1 for record in records if record["passed"]), total),
    }


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 1.0
    return round(numerator / denominator, 4)


def _render_markdown(result: dict) -> str:
    summary = result["summary"]
    lines = [
        "# RAG 评测报告",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 评测集：`{result['cases_path']}`",
        f"- 评测资料：`{result['material_path']}`",
        "- 运行模式：本地隔离，hash embedding，不读取 `.env` 密钥值，不调用真实外部 LLM/embedding 服务。",
        "",
        "## 总指标",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 检索命中率 | {_percent(summary['retrieval_hit_rate'])} |",
        f"| 引用正确率 | {_percent(summary['citation_accuracy'])} |",
        f"| 资料外问题拒答率 | {_percent(summary['out_of_scope_refusal_rate'])} |",
        f"| 追问改写成功率 | {_percent(summary['followup_rewrite_success_rate'])} |",
        f"| 总通过率 | {_percent(summary['overall_pass_rate'])} |",
        "",
        "## 汇总表",
        "",
        "| ID | 问题原文 | 系统回答摘要 | 结果 | 失败原因 | 下一步 |",
        "|---|---|---|---|---|---|",
    ]
    for record in result["records"]:
        status = "pass" if record["passed"] else "fail"
        lines.append(
            "| {id} | {question} | {summary} | {status} | {reason} | {next_step} |".format(
                id=_cell(record["id"]),
                question=_cell(record["question"]),
                summary=_cell(record["answer_summary"]),
                status=status,
                reason=_cell(record["failure_reason"]),
                next_step=_cell(record["next_step"]),
            )
        )
    lines.extend(["", "## 逐题详情", ""])
    for index, record in enumerate(result["records"], start=1):
        status = "pass" if record["passed"] else "fail"
        lines.extend(
            [
                f"### {index}. {record['id']}",
                "",
                f"- 问题原文：{record['question']}",
                f"- case_type：`{record['case_type']}`",
                f"- 判定结果：{status}",
                f"- 失败原因：{record['failure_reason']}",
                f"- 下一步建议：{record['next_step']}",
                "",
                "#### 系统回答摘要",
                "",
                record["answer_summary"],
                "",
                "#### 项目实际完整回答",
                "",
                record["answer"] or "（空）",
                "",
                "#### sources",
                "",
                "```json",
                json.dumps(record["sources"], ensure_ascii=False, indent=2),
                "```",
                "",
                "#### trace",
                "",
                "```json",
                json.dumps(record["trace"], ensure_ascii=False, indent=2),
                "```",
                "",
            ]
        )
    return "\n".join(lines)


def _clip(text: str, limit: int) -> str:
    normalized = " ".join(text.split())
    return normalized if len(normalized) <= limit else normalized[: limit - 1] + "…"


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", "<br>")


def _percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local showcase RAG evaluation.")
    parser.add_argument("--cases", type=Path, default=PROJECT_ROOT / "tests" / "eval_cases.json")
    parser.add_argument("--material", type=Path, default=PROJECT_ROOT / "tests" / "fixtures" / "rag_eval_material.txt")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "docs" / "agents" / "reports" / "latest-rag-eval.md")
    args = parser.parse_args()
    result = run_evaluation(cases_path=args.cases, output_path=args.output, material_path=args.material)
    print(f"Report: {args.output}")
    print(f"Raw: {args.output.with_suffix('.raw.json')}")
    print(f"Overall pass rate: {_percent(result['summary']['overall_pass_rate'])}")


if __name__ == "__main__":
    main()
