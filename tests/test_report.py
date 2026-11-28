import json

from qvac_bench import report


def test_report_renders_saved_results(tmp_path):
    run = tmp_path / "toolcalls" / "2026-11-09T0000Z-darwin-arm64"
    run.mkdir(parents=True)
    summary = {"meta": {"host": "darwin-arm64", "suite": "toolcalls-v1", "cases": 2, "qvac_cli": "0.18.0"},
               "models": {"qwen3.5-4b": {"cases": 2, "passed": 1, "by_category": {"single": {"pass": 1, "total": 2}},
                                         "outcomes": {"pass": 1, "no_call": 1}, "median_latency_s": 1.2,
                                         "completion_tokens": 40, "dropped_tool_calls": 0}}}
    (run / "summary.json").write_text(json.dumps(summary))
    smoke = tmp_path / "sdk-smoke"
    smoke.mkdir()
    (smoke / "2026-11-09-linux-x86_64.json").write_text(json.dumps({
        "node": "v22", "python": "3.12", "results": [
            {"version": "0.22.0", "js": {"ok": True}, "python": {"ok": False, "bare_rpc": "0.2.0",
                                                                "error": "TypeError: RPC.__init__() got an unexpected keyword argument 'send'"}}]}))
    text = report.render(tmp_path)
    assert "| `qwen3.5-4b` | **1/2** | 1/2 |" in text
    assert "no_call ×1" in text
    assert "| 0.22.0 | PASS | FAIL | 0.2.0 |" in text


def test_report_distinguishes_install_failure_from_heartbeat(tmp_path):
    smoke = tmp_path / "sdk-smoke"
    smoke.mkdir()
    (smoke / "run.json").write_text(json.dumps({
        "node": "v25", "python": "3.12", "results": [{
            "version": "0.25.0", "js": {"ok": True},
            "python": {"ok": False, "stage": "install", "error": "Available versions ...\nNo matching distribution"},
        }, {
            "version": "0.24.1", "js": {"ok": False, "install_s": 1.0, "error": "worker missing"},
            "python": {"ok": False, "error": "skipped: JS worker install failed"},
        }],
    }))
    text = report.render(tmp_path)
    assert "| 0.25.0 | PASS | INSTALL FAIL | – | No matching distribution |" in text
    assert "| 0.24.1 | SETUP FAIL | SKIPPED | – | worker missing<br>skipped: JS worker install failed |" in text


def test_readme_compares_complete_runs_and_report_keeps_hard_categories(tmp_path):
    def save(suite, dirname, run_id, categories, count, ctx_size=8192, latency=2.5):
        path = tmp_path / dirname / run_id
        path.mkdir(parents=True)
        stats = {"cases": count, "passed": count - 1, "by_category": categories,
                 "median_latency_s": latency, "dropped_tool_calls": 1, "outcomes": {"wrong_args": 1}}
        (path / "summary.json").write_text(json.dumps({
            "meta": {"suite": suite, "host": "darwin-arm64", "qvac_cli": "0.18.0", "base_url": "managed",
                     "max_tokens": 512, "cases": 2, "model_configs": {"qwen3.5-4b": {
                         "ctx_size": ctx_size, "tools": True, "temp": 0, "predict": 1024, "reasoning_budget": 0}}},
            "models": {"qwen3.5-4b": stats}}))

    save("toolcalls-v1", "toolcalls", "a", {"single": {"pass": 1, "total": 2}}, 2)
    cats = {"chain": {"pass": 0, "total": 1}, "clarify": {"pass": 1, "total": 1}}
    save("toolcalls-hard-v1", "toolcalls-hard-v1", "b", cats, 2)
    save("toolcalls-hard-v1", "toolcalls-hard-v1", "c", {"chain": {"pass": 0, "total": 1}}, 1)
    save("toolcalls-hard-v1", "toolcalls-hard-v1", "d", cats, 2, ctx_size=4096, latency=15)
    assert "| chain | clarify |" in report.render(tmp_path)
    readme = tmp_path / "README.md"
    readme.write_text("Intro\n<!-- toolcall-matrix -->\nstale\n<!-- /toolcall-matrix -->\nEnd\n")
    report.write_readme(tmp_path, readme)
    first = readme.read_text()
    assert "| `qwen3.5-4b` | 1/2 | 1/2 | 2.5 | 2.5 | 1 / 1 |" in first
    assert first.startswith("Intro\n") and first.endswith("\nEnd\n")
    report.write_readme(tmp_path, readme)
    assert first == readme.read_text()
