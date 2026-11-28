# qvac-agent-bench

[![tests](https://github.com/latewatt/qvac-agent-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/latewatt/qvac-agent-bench/actions/workflows/ci.yml)
[![sdk-smoke](https://github.com/latewatt/qvac-agent-bench/actions/workflows/sdk-smoke.yml/badge.svg)](https://github.com/latewatt/qvac-agent-bench/actions/workflows/sdk-smoke.yml)
![license](https://img.shields.io/badge/license-Apache--2.0-blue)

**Agent-readiness checks for [QVAC](https://qvac.tether.io), Tether's local AI stack.** Which local models can a coding agent actually rely on for tool calls, and does the SDK still install cleanly for a new user?

QVAC's own docs say reliable local tool use "generally needs >= 14B parameters", recommend `qwen3.5-9b` as the default agent model, and call `qwen3.5-0.8b` a connectivity check. This bench tests that guidance against a real `qvac serve` and checks fresh installs across SDK releases.

## Results at a glance

Four Qwen3.5 models ran on a 16 GB Apple Silicon Mac with QVAC CLI 0.18.0 and SDK 0.23.0. Each model attempted each case once with greedy sampling, thinking off, an 8,192-token context and a 512-token output limit per request. Medians are seconds per case, including all attempted turns.

<!-- toolcall-matrix -->

| Model | v1 passed | Hard passed | v1 median (s) | Hard median (s) | Dropped calls (v1 / hard) |
|---|---:|---:|---:|---:|---:|
| `qwen3.5-0.8b` | 18/22 | 1/11 | 1.015 | 1.572 | 0 / 0 |
| `qwen3.5-2b` | 20/22 | 5/11 | 1.601 | 2.305 | 0 / 0 |
| `qwen3.5-4b` | 22/22 | 10/11 | 4.082 | 4.694 | 0 / 0 |
| `qwen3.5-9b` | 22/22 | 10/11 | 6.409 | 7.843 | 0 / 0 |

<!-- /toolcall-matrix -->

4B and 9B passed the same ten hard cases. Both asked for the missing target environment. 4B rephrased the required question and 9B added an explanation before it. The form required the question alone. The server logged zero dropped calls across 60 hard-suite requests and 88 baseline requests.

The 22-case baseline ran on 20 and 27 November 2026. The 11-case hard suite ran on 28 November with catalog-verified Q4_K_M weights. [Full results](RESULTS.md) · [Baseline outputs](results/toolcalls/) · [Hard-suite responses](results/toolcalls-hard-v1/)

## What it checks

| Check | What it does | Status |
|---|---|---|
| **SDK fresh-install smoke** | Installs `@qvac/sdk` from npm and `tetherto-qvac-sdk` from PyPI into empty environments, starts the real worker, and round-trips a heartbeat from both clients. No model needed. | Working, results below |
| **Tool-call conformance** | 22 baseline cases and 11 hard cases sent to `qvac serve --openai`. The scorer checks the tool, argument schema and values, and the server log for dropped calls. | Four models measured on macOS arm64 |
| **Coding tasks** | Runs the [small-model-harness](https://github.com/latewatt/small-model-harness) `mini-v1` suite (10 sandboxed tasks with hidden verifiers) through `qvac serve`. | Wired up via `make coding` |

## Python SDK fresh-install results

The first five SDK releases had the same heartbeat outcomes on Linux x86_64 on 8 November 2026 and macOS arm64 on 20 November 2026 UTC. The two right-hand columns show which Python `bare-rpc` release pip installed on each date.

| SDK version | JS heartbeat | Python heartbeat | `bare-rpc` on Linux | `bare-rpc` on macOS |
|---|---|---|---|---|
| 0.20.1 | PASS | FAIL | 0.2.0 | 0.3.0 |
| 0.21.0 | PASS | FAIL | 0.2.0 | 0.3.0 |
| 0.21.1 | PASS | FAIL | 0.2.0 | 0.3.0 |
| 0.22.0 | PASS | FAIL | 0.2.0 | 0.3.0 |
| 0.23.0 | PASS | PASS | 0.0.1 | 0.0.1 |

All four older Python SDKs installed successfully, then failed on connect with `TypeError: RPC.__init__() got an unexpected keyword argument 'send'`. The 0.3.0 dependency shipped on 10 November, between the two runs. SDK 0.23.0 pins `bare-rpc<0.1`, which upstream also documents as a workaround for pinned 0.22.0 installs. [SDK release notes](https://github.com/tetherto/qvac/releases/tag/sdk-v0.23.0) · [PyPI release](https://pypi.org/project/bare-rpc/0.3.0/)

The first macOS 0.21.1 npm install ran out of disk space before either heartbeat. The row uses a fresh retry. The macOS JSON includes both attempts, and the weekly workflow repeats the fresh-install check. [Raw smoke results](results/sdk-smoke/) · [Smoke workflow](.github/workflows/sdk-smoke.yml)

On 27 November 2026 UTC, npm tagged 0.25.0 as `latest`. Four releases had shipped since 0.23.0. Each was checked on macOS arm64.

| SDK version | JS heartbeat | Python heartbeat | Fresh-install detail |
|---|---|---|---|
| 0.24.0 | PASS | PASS | Python resolved `bare-rpc` 0.3.0 |
| 0.24.1 | No worker | Skipped | npm installed the package, but it lacked the worker entry |
| 0.24.2 | PASS | PASS | Python resolved `bare-rpc` 0.3.0 |
| 0.25.0 | PASS | Install failed | pip found no matching Python release on the test date |

The initial harness checked for the legacy Bare runtime and stopped before either heartbeat. The table uses fresh installs with support for the new `bare-sidecar` runtime. The JSON preserves both attempts. Upstream confirmed the missing build files in 0.24.1. [Raw macOS results](results/sdk-smoke/2026-11-27-darwin-arm64.json) · [0.24.2 release notes](https://github.com/tetherto/qvac/releases/tag/sdk-v0.24.2)

## Quickstart

Needs Python 3.11+ and Node 22+.

```sh
make setup          # Python venv with the bench installed
make test           # offline tests: scorer, suite, config, server lifecycle, report

make smoke          # SDK fresh-install checks for 0.20.1 … 0.23.0 (~3 GB of npm installs per version, cleaned up after)
make smoke VERSIONS=0.24.0,0.24.1,0.24.2,0.25.0

make install-qvac   # pinned @qvac/cli 0.18.0 + @qvac/sdk 0.23.0 into qvac/node_modules
make toolcalls MODELS=qwen3.5-0.8b,qwen3.5-4b,qwen3.5-9b
make toolcalls SUITE=toolcalls-hard-v1  # all four models
make report         # regenerate RESULTS.md and the README comparison table
```

`make toolcalls` writes a `qvac.config.json` (tools on, greedy sampling, thinking off), starts `qvac serve --openai` on port 11460, runs the suite once per model, and stops the server. The first request to each model downloads and loads it. To test a server you started yourself, pass `--base-url`:

```sh
.venv/bin/python -m qvac_bench.cli toolcalls --base-url http://127.0.0.1:11434/v1 --models qwen3.5-9b
```

Model aliases map to QVAC catalog constants in [`models.json`](models.json). All six resolve in QVAC 0.23.0's catalog:

| Alias | Catalog constant | Download |
|---|---|---:|
| `qwen3.5-0.8b` | `QWEN3_5_0_8B_MULTIMODAL_Q4_K_M` | 0.53 GB |
| `qwen3.5-2b` | `QWEN3_5_2B_MULTIMODAL_Q4_K_M` | 1.28 GB |
| `qwen3.5-4b` | `QWEN3_5_4B_MULTIMODAL_Q4_K_M` | 2.74 GB |
| `qwen3.5-9b` | `QWEN3_5_9B_MULTIMODAL_Q4_K_M` | 5.68 GB |
| `qwen3-8b` | `QWEN3_8B_INST_Q4_K_M` | 5.03 GB |
| `gpt-oss-20b` | `GPT_OSS_20B_INST_Q4_K_M` | 11.62 GB |

## The tool-call suite

Tools look like a coding agent's (`read_file`, `edit_file`, `run_command`, `search_code`, `git_commit`, …) plus a few general ones. Each baseline case is one request, and [`build_cases.py`](suites/toolcalls-v1/build_cases.py) is the source of truth.

| Category | Cases | Tests |
|---|---:|---|
| `single` | 4 | One obvious tool, simple arguments |
| `selection` | 3 | Several plausible tools, one right one |
| `args` | 5 | Integers, enums, arrays and exact values the schema constrains |
| `no_tool` | 3 | Tools are offered but the right move is to answer |
| `parallel` | 2 | Two independent calls in one response |
| `forced` | 2 | `tool_choice: "required"` and a named tool |
| `multi_turn` | 2 | Answering, or chaining the next call, after a tool result |
| `deferred` | 1 | `defer_loading` tools reached through QVAC's built-in `tool_search` |

### Hard suite

`toolcalls-hard-v1` has three dependent chains, two near-duplicate tool selections, two nested argument cases, two prompts with superseded instructions, one parallel call pair and one missing-information question. The longest chain requires the model to find the signed bundle, read its index and open the matching member. Each correct intermediate call unlocks a fixed tool result. An error ends that case, and a chain earns one pass only if every step succeeds.

All hard calls must match the complete argument object after schema validation. Identifiers and array order matter. Parallel calls can arrive in either order. A server-reported drop fails the case even if another call arrives intact. The clarification case specifies a question template and three field labels. It requires the question for the missing field, allowing differences in case and whitespace. Each JSONL case record includes the complete server response for every attempted turn. [Hard cases and tool definitions](suites/toolcalls-hard-v1/build_cases.py)

Every response gets exactly one outcome: `pass`, `invalid_args` (not JSON, or fails the schema), `wrong_tool`, `wrong_args`, `missing_calls`, `extra_calls`, `no_call`, `unexpected_call`, `wrong_answer`, `unknown_tool`, `error`, or **`dropped_call`**. That last one matters for QVAC specifically: when a model emits a tool call the server can't parse, `qvac serve` drops it and returns a plain `finish_reason: "stop"`. A client sees "the model chose not to call a tool". The bench reads the server log (`toolerrors=N`) for each request so those cases are counted as what they are.

Every case's own expectation is replayed through the scorer in the test suite, so no case is unpassable by construction.

## Caveats

- QVAC ignores request-level `seed`, so runs use greedy sampling but are not guaranteed bit-identical.
- Thinking is turned off with `reasoning_budget: 0` to compare models on equal terms. Agents that allow thinking may score differently.
- One attempt per case on one machine. A small score difference describes this run and does not establish a general model ranking.
- `dropped_call` detection needs the bench to own the server log; with `--base-url` it can't distinguish a dropped call from a plain answer.

## Roadmap

See [docs/roadmap.md](docs/roadmap.md): 50+ tool-call cases, 40 coding tasks through `qvac serve` and the OpenCode plugin, Apple Silicon and Linux results for 6+ models, ablations (context size, `tool_search`, speculative decoding), a release-regression workflow, and a "choosing a local model for agents" docs page.

## License

Apache-2.0, matching QVAC.
