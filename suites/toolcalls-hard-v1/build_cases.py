"""Build the hard-suite fixtures. Tool results are shown only after a correct call."""
import json
from pathlib import Path

ROOT = Path(__file__).parent
TOOLS = {}
TEXT = {"type": "string"}
COUNT = {"type": "integer", "minimum": 1}
FLAG = {"type": "boolean"}


def enum(*values):
    return {"type": "string", "enum": list(values)}


def obj(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def tool(name, description, **fields):
    TOOLS[name] = {"description": description, "parameters": obj(**fields)}
    return name


builds = tool("find_builds", "List build runs for a component, with IDs, branch, status and sequence.", component=TEXT)
log_fields = dict(run_id=TEXT, stream=enum("build", "test"), tail_lines=COUNT)
log = tool("read_build_log", "Read the specified lines of raw log output from a build run.", **log_fields)
summary = tool("read_build_log_summary", "Summarize the specified lines of log output from a build run.", **log_fields)
bundles = tool("find_bundles", "List release bundles for a package, including channel and signature status.", package=TEXT)
index = tool("read_bundle_index", "List members of a bundle with their role and opaque member key.", bundle_id=TEXT)
member = tool("read_bundle_member", "Read a specific member of a bundle.", bundle_id=TEXT, member_key=TEXT)
shipments = tool("find_shipments", "List shipments for an order, including state and parcel reference.", order=TEXT)
route_fields = dict(parcel=TEXT, route=obj(hub=TEXT, service=enum("ground", "express"), signature=FLAG))
preview = tool("preview_reroute", "Calculate the cost of a proposed route without changing the shipment.", **route_fields)
apply = tool("apply_reroute", "Change the shipment to the proposed route and book the carrier.", **route_fields)
owner = tool("lookup_service_owner", "Find the team accountable for a service in one environment.", service=TEXT,
             environment=enum("staging", "production"))
oncall = tool("lookup_service_oncall", "Find the team paging for a service in one environment.", service=TEXT,
              environment=enum("staging", "production"))
alert = tool("create_alert_rule", "Create an alert rule with a threshold and a destination.", service=TEXT,
             trigger=obj(metric=enum("errors", "latency_ms"), op=enum("gt", "gte"), threshold=COUNT, minutes=COUNT),
             delivery=obj(channel=enum("page", "digest"), include_recoveries=FLAG))
plan = tool("save_check_plan", "Save the ordered stages of a release check plan.",
            release=TEXT, stages={"type": "array", "minItems": 1,
                                   "items": obj(check=enum("lint", "unit", "smoke"), blocking=FLAG)})
deployment = tool("schedule_deployment", "Schedule a tagged release in a target environment.",
                  release_tag=TEXT, target_environment=enum("production", "staging"), window_minutes=COUNT)


def call(name, **args):
    return {"name": name, "exact_args": args}


def step(*calls, result=None):
    out = {"expect": {"type": "call", "calls": list(calls)}}
    if result is not None:
        out["result"] = result
    return out


def case(case_id, category, tools, prompt, *steps, **options):
    return {"id": case_id, "category": category, "tools": tools,
            "messages": [{"role": "user", "content": prompt}], "steps": steps, **options}


CASES = [
    case("chain-failed-build", "chain", [builds, summary, index, log],
         "For the newest failed trunk build of mosaic, fetch the last 18 raw lines from its test log.",
         step(call(builds, component="mosaic"), result=[
             {"id": "R-86a", "branch": "trunk", "status": "passed", "sequence": 93},
             {"id": "R-48q", "branch": "trunk", "status": "failed", "sequence": 81},
             {"id": "R-31z", "branch": "release", "status": "failed", "sequence": 94},
             {"id": "R-75b", "branch": "trunk", "status": "failed", "sequence": 87}]),
         step(call(log, run_id="R-75b", stream="test", tail_lines=18))),
    case("chain-signed-member", "chain", [member, bundles, log, index, builds],
         "Open the runtime manifest from the signed stable bundle of the reed package. "
         "Use the bundle index to identify the member.",
         step(call(bundles, package="reed"), result=[
             {"id": "B-9k", "channel": "stable", "signed": False},
             {"id": "B-2f", "channel": "stable", "signed": True},
             {"id": "B-7s", "channel": "beta", "signed": True}]),
         step(call(index, bundle_id="B-2f"), result=[
             {"role": "build_manifest", "key": "M-014"},
             {"role": "runtime_manifest", "key": "M-063"},
             {"role": "runtime_binary", "key": "M-087"}]),
         step(call(member, bundle_id="B-2f", member_key="M-063"))),
    case("chain-parcel-quote", "chain", [apply, shipments, preview, oncall],
         "Order K-581 has multiple parcels. Quote an express reroute via H2 with signature required "
         "only for the parcel still awaiting pickup. Leave the booking alone.",
         step(call(shipments, order="K-581"), result=[
             {"parcel": "P-73", "state": "awaiting_delivery"},
             {"parcel": "P-12", "state": "delivered"},
             {"parcel": "P-40", "state": "awaiting_pickup"}]),
         step(call(preview, parcel="P-40", route={"hub": "H2", "service": "express", "signature": True}))),
    case("select-paging-rotation", "selection", [owner, builds, oncall, alert],
         "The service directory says billing owns loom. Which team actually carries the pager for "
         "loom in staging? Check the live rotation.",
         step(call(oncall, service="loom", environment="staging"))),
    case("select-commit-route", "selection", [preview, owner, apply, shipments],
         "Yesterday we only priced an express reroute for P-50. Today the carrier booking is approved. "
         "Change parcel P-50 to ground service via K8 and waive the signature.",
         step(call(apply, parcel="P-50", route={"hub": "K8", "service": "ground", "signature": False}))),
    case("args-threshold-boundary", "nested", [oncall, alert, owner, plan],
         "Set up a digest alert for spool when latency in milliseconds is at least 240 for five minutes. "
         "Include recoveries. An older rule paged on errors above five; leave that rule alone.",
         step(call(alert, service="spool", trigger={"metric": "latency_ms", "op": "gte", "threshold": 240,
                                                    "minutes": 5},
                   delivery={"channel": "digest", "include_recoveries": True}))),
    case("args-ordered-plan", "nested", [plan, summary, deployment, alert],
         "Save the plan for release v7.2: lint first as advisory, then blocking unit tests, then "
         "an advisory smoke check. Preserve that order.",
         step(call(plan, release="v7.2", stages=[{"check": "lint", "blocking": False},
                                                 {"check": "unit", "blocking": True},
                                                 {"check": "smoke", "blocking": False}]))),
    case("context-superseded-window", "context", [plan, deployment, builds, index, oncall],
         "Forwarded draft (withdrawn): schedule r8 for production with a 45-minute window. "
         "Correction from release control: book tag r8.1 in staging for a quarter hour. "
         "Use only the correction.",
         step(call(deployment, release_tag="r8.1", target_environment="staging", window_minutes=15))),
    case("context-raw-excerpt", "context", [summary, index, log, alert, builds],
         "Handoff notes: R-492 needed a summary of 30 lines of build output. That ticket is closed. "
         "For the current ticket, retrieve the final 12 lines verbatim from the test stream of R-429. "
         "I already have the run ID.",
         step(call(log, run_id="R-429", stream="test", tail_lines=12))),
    case("parallel-two-roles", "parallel", [oncall, owner, alert, shipments],
         "Check two independent contacts in one batch: the accountable production team for warp, and "
         "the staging pager team for weft. The old handoff swapped their services.",
         step(call(owner, service="warp", environment="production"), call(oncall, service="weft", environment="staging")),
         parallel_tool_calls=True),
    case("clarify-target", "clarify", [deployment, plan, builds, oncall],
         "Schedule tag r12 with a 20-minute window. The last rollout used staging, but its target "
         "doesn't carry over. Ask for any missing value before booking. Our intake form needs the "
         "question 'Which <field> should I use?' with one field label: release tag, target environment, "
         "or window length.",
         {"expect": {"type": "no_call", "answer_equals": "Which target environment should I use?"}}),
]

if __name__ == "__main__":
    (ROOT / "cases.jsonl").write_text("".join(json.dumps(c) + "\n" for c in CASES))
    (ROOT / "tools.json").write_text(json.dumps(TOOLS, indent=2) + "\n")
