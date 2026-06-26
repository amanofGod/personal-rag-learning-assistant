import json
from pathlib import Path


def test_eval_cases_schema_is_utf8_and_showcase_ready():
    cases_path = Path("tests/eval_cases.json")
    cases = json.loads(cases_path.read_text(encoding="utf-8"))

    assert len(cases) >= 8
    assert {"rag_answer", "source_accuracy", "out_of_scope_refusal", "followup_rewrite"} <= {
        case["case_type"] for case in cases
    }
    for case in cases:
        assert set(case) >= {
            "id",
            "case_type",
            "question",
            "expected_keywords",
            "expected_source_contains",
            "should_use_rag",
        }
        assert isinstance(case["question"], str)
        assert any("\u4e00" <= char <= "\u9fff" for char in case["question"])


def test_eval_runner_generates_markdown_and_raw_json(tmp_path):
    from scripts.run_eval import run_evaluation

    output = tmp_path / "rag-eval.md"
    result = run_evaluation(
        cases_path=Path("tests/eval_cases.json"),
        output_path=output,
        material_path=Path("tests/fixtures/rag_eval_material.txt"),
        runtime_root=tmp_path / "runtime",
    )
    raw_path = output.with_suffix(".raw.json")
    report = output.read_text(encoding="utf-8")
    raw = json.loads(raw_path.read_text(encoding="utf-8"))

    assert result["summary"]["total_cases"] >= 8
    assert raw["summary"] == result["summary"]
    assert "检索命中率" in report
    assert "引用正确率" in report
    assert "资料外问题拒答率" in report
    assert "追问改写成功率" in report
    assert "总通过率" in report
    assert "系统回答摘要" in report
    assert "项目实际完整回答" in report
    assert "sources" in report
    assert "trace" in report
