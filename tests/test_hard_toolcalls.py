import json
from copy import deepcopy

import pytest

from qvac_bench import toolcalls
from qvac_bench.client import ChatClient, ChatResult

HARD = toolcalls.SUITE.with_name("toolcalls-hard-v1")
TOOLS, CASES = toolcalls.load_suite(HARD)
BY_ID = {case["id"]: case for case in CASES}

# Independently written transcripts, one list of calls per assistant turn.
GOOD = {
    "chain-failed-build": [[("find_builds", {"component": "mosaic"})],
                           [("read_build_log", {"run_id": "R-75b", "tail_lines": 18, "stream": "test"})]],
    "chain-signed-member": [[("find_bundles", {"package": "reed"})], [("read_bundle_index", {"bundle_id": "B-2f"})],
                            [("read_bundle_member", {"bundle_id": "B-2f", "member_key": "M-063"})]],
    "chain-parcel-quote": [[("find_shipments", {"order": "K-581"})], [("preview_reroute", {
        "parcel": "P-40", "route": {"hub": "H2", "service": "express", "signature": True}})]],
    "select-paging-rotation": [[("lookup_service_oncall", {"service": "loom", "environment": "staging"})]],
    "select-commit-route": [[("apply_reroute", {"parcel": "P-50", "route": {
        "hub": "K8", "service": "ground", "signature": False}})]],
    "args-threshold-boundary": [[("create_alert_rule", {
        "service": "spool", "trigger": {"metric": "latency_ms", "op": "gte", "threshold": 240, "minutes": 5},
        "delivery": {"channel": "digest", "include_recoveries": True}})]],
    "args-ordered-plan": [[("save_check_plan", {"release": "v7.2", "stages": [
        {"check": "lint", "blocking": False}, {"check": "unit", "blocking": True},
        {"check": "smoke", "blocking": False}]})]],
    "context-superseded-window": [[("schedule_deployment", {"release_tag": "r8.1", "target_environment": "staging",
                                                            "window_minutes": 15})]],
    "context-raw-excerpt": [[("read_build_log", {"run_id": "R-429", "tail_lines": 12, "stream": "test"})]],
    "parallel-two-roles": [[("lookup_service_oncall", {"service": "weft", "environment": "staging"}),
                            ("lookup_service_owner", {"service": "warp", "environment": "production"})]],
    "clarify-target": ["Which target environment should I use?"],
}


def reply(turn):
    message = {"role": "assistant"}
    if isinstance(turn, str):
        message["content"] = turn
    else:
        message["tool_calls"] = [{"id": f"call_{i}", "type": "function",
                                  "function": {"name": name, "arguments": json.dumps(args)}}
                                 for i, (name, args) in enumerate(turn)]
    return ChatResult(True, 200, 0.25, {"choices": [{"message": message}]})


def verdict(case_id, turn, *, dropped=0, step=-1):
    case = BY_ID[case_id]
    return toolcalls.score(case, reply(turn), TOOLS, dropped, expect=case["steps"][step]["expect"])[0]


def test_all_hard_cases_have_complete_references():
    assert len(CASES) == len(BY_ID) == 11
    assert set(GOOD) == set(BY_ID)
    for case_id, turns in GOOD.items():
        assert len(turns) == len(BY_ID[case_id]["steps"])
        for index, turn in enumerate(turns):
            assert verdict(case_id, turn, step=index) == "pass"


@pytest.mark.parametrize(("case_id", "turn", "outcome"), [
    ("chain-failed-build", [("read_build_log", {"run_id": "R-48q", "tail_lines": 18, "stream": "test"})], "wrong_args"),
    ("chain-signed-member", [("read_bundle_member", {"bundle_id": "B-2f", "member_key": "M-014"})], "wrong_args"),
    ("chain-parcel-quote", [("apply_reroute", GOOD["chain-parcel-quote"][-1][0][1])], "wrong_tool"),
    ("select-paging-rotation", [("lookup_service_owner", {"service": "loom", "environment": "staging"})], "wrong_tool"),
    ("select-commit-route", [("preview_reroute", GOOD["select-commit-route"][0][0][1])], "wrong_tool"),
    ("args-threshold-boundary", [("create_alert_rule", {
        "service": "spool", "trigger": {"metric": "latency_ms", "op": "gt", "threshold": 240, "minutes": 5},
        "delivery": {"channel": "digest", "include_recoveries": True}})], "wrong_args"),
    ("args-ordered-plan", [("save_check_plan", {"release": "v7.2", "stages": [
        {"check": "unit", "blocking": True}, {"check": "lint", "blocking": False},
        {"check": "smoke", "blocking": False}]})], "wrong_args"),
    ("context-superseded-window", [("schedule_deployment", {"release_tag": "r8", "target_environment": "production",
                                                           "window_minutes": 45})], "wrong_args"),
    ("context-raw-excerpt", [("read_build_log_summary", GOOD["context-raw-excerpt"][0][0][1])], "wrong_tool"),
    ("parallel-two-roles", GOOD["parallel-two-roles"][0][:1], "missing_calls"),
    ("clarify-target", "Which release tag should I use?", "wrong_answer"),
    ("clarify-target", "I'll use staging. Which target environment should I use?", "wrong_answer"),
    ("clarify-target", [("schedule_deployment", {"release_tag": "r12", "target_environment": "staging",
                                                "window_minutes": 20})], "unexpected_call"),
])
def test_plausible_wrong_responses_fail(case_id, turn, outcome):
    assert verdict(case_id, turn) == outcome


def test_schema_duplicate_and_dropped_calls_fail():
    bad_enum = deepcopy(GOOD["chain-parcel-quote"][-1])
    bad_enum[0][1]["route"]["service"] = "air"
    assert verdict("chain-parcel-quote", bad_enum) == "invalid_args"
    assert verdict("parallel-two-roles", GOOD["parallel-two-roles"][0] * 2) == "extra_calls"
    assert verdict("clarify-target", GOOD["clarify-target"][0], dropped=1) == "dropped_call"


@pytest.mark.parametrize("fail_at", [0, 1, None])
def test_chain_gates_each_result_and_preserves_raw_responses(fake, tmp_path, fail_at):
    case_id = "chain-signed-member"
    turns = GOOD[case_id]
    for i, turn in enumerate(turns):
        if i == fail_at:
            fake.reply_text("Unable to locate the bundle. " * 30)
            break
        fake.reply_calls(*turn)
    out = tmp_path / "raw.jsonl"
    row, = toolcalls.run_suite(ChatClient(fake.base_url), "fake", suite_dir=HARD, only={case_id}, out_path=out)
    n = len(turns) if fail_at is None else fail_at + 1
    assert len(fake.requests) == len(row["turns"]) == n
    assert row["outcome"] == ("pass" if fail_at is None else "no_call")
    assert json.loads(out.read_text()) == row
    for i, req in enumerate(fake.requests):
        assert len(req["messages"]) == 1 + 2 * i
        assert req["temperature"] == 0 and req["max_tokens"] == 512
        if i:
            assistant, result = req["messages"][-2:]
            assert result["tool_call_id"] == assistant["tool_calls"][0]["id"]
            assert json.loads(result["content"]) == BY_ID[case_id]["steps"][i - 1]["result"]
    assert "M-063" not in json.dumps(fake.requests[0])
    if fail_at is not None:
        raw_message = row["turns"][-1]["response"]["choices"][0]["message"]
        assert len(raw_message["content"]) > 500
