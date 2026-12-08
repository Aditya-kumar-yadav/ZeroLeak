<div align="center">

# ZeroLeak

### Repo-Agnostic, Tamper-Proof Coding Task Factory for Harbor v0.25.x

**Turn any Python or TypeScript repository into verified, anti-cheat-hardened agent benchmarks — and prove your benchmark fails cheaters `0.00` before shipping a single task.**

[![Live Prototype](https://img.shields.io/badge/Live_Prototype-Try_It_Now-0D0D0D?style=for-the-badge&logo=streamlit&logoColor=white)](https://zeroleak-bountyhunter.streamlit.app)
[![Hackathon](https://img.shields.io/badge/Innodata_AI_Hackathon-Track_1:_Coding_Task_Factory-FF6B00?style=for-the-badge)](https://hack2skill.com)
[![Team](https://img.shields.io/badge/Team-Bounty_Hunter-111111?style=for-the-badge)](#team--hackathon)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563EB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![TypeScript](https://img.shields.io/badge/TypeScript-Vitest-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](src/taskfactory/adapters/ts_vitest.py)
[![Harbor](https://img.shields.io/badge/Harbor-v0.25.x_(schema_1.4)-0F172A?style=for-the-badge)](runs/click_live/SCORECARD.md)
[![Harbor Lint](https://img.shields.io/badge/Harbor_0.28_Lint-0_Findings-16A34A?style=for-the-badge)](scripts/verify_harbor.ps1)
[![License](https://img.shields.io/badge/License-MIT-334155?style=for-the-badge)](LICENSE)

> **Live Deployed Prototype:** [**zeroleak-bountyhunter.streamlit.app**](https://zeroleak-bountyhunter.streamlit.app) — Click Live Regression: **583 / 583** · Peak AST Mutant Kill: **95.0% (`19/20`)** · Anti-Cheat Proofs: **32 / 32 (`0.00` exploits)** · Harbor CLI Lint: **0 Findings (`v0.28.0`)**

<p align="center">
  <a href="https://zeroleak-bountyhunter.streamlit.app">🚀 Live Prototype</a> •
  <a href="#-60-second-offline-demo">⚡ 60s Offline Demo</a> •
  <a href="#%EF%B8%8F-architecture">🏗️ Architecture</a> •
  <a href="#%EF%B8%8F-7-gate-verification-funnel">🛡️ 7-Gate Funnel</a> •
  <a href="#-verified-benchmark-results">📊 Verified Results</a> •
  <a href="#-run-on-any-repository">🌍 Any Git Repo</a> •
  <a href="#-team--hackathon">👥 Team</a>
</p>

</div>

---

## 💡 The Problem & Why ZeroLeak Exists

Evaluating AI coding agents breaks down when benchmarks rely on stale public commits (memorized in pretraining), shallow unit assertions that pass dummy stubs, or unguarded Docker/worktree graders that agents can game by deleting tests or reading `git log`.

| Evaluation Failure Mode | Typical Benchmark Pipelines | ZeroLeak (`TaskFactory`) |
| :--- | :--- | :--- |
| **Repo Portability** | Hard-coded to one Python repo | Pluggable `RepoAdapter` for **Python (`pytest`)** & **TypeScript (`vitest`)** — works on any GitHub URL or local git folder |
| **Context Selection** | Raw truncated file dumps | **`tree-sitter` AST + PageRank RepoMap** ranking high-centrality APIs within compact `~55 KB` symbol windows |
| **Patch Bloating / Drift** | Accepts unchecked multi-file diffs | **Diff Locality Gate** blocks protected test/config edits & enforces per-tier budgets (`Easy/Med/Hard`) |
| **Weak Feature Tests** | Single pass check on `solution` | **AST Mutation Gate (`>= 85%`)** injects scoped `tree-sitter` bugs and auto-strengthens weak suites |
| **Reward Hacking & Leaks** | Exposed `.git` history or test mutability | **`--depth 1` strip + SHA-256 manifest + env scrub** verified against **6 live adversarial exploits (`0.00`)** |
| **Ambiguous Prompts** | Blind solvers fail on hidden symbol names | **AST Contract Check** extracts imported symbols/flags and auto-patches `instruction.md` once before eval |
| **Judge Reproducibility** | Requires live LLM keys to inspect | **SHA-256 `llm_cache`** enables 1-command offline replay (`$0.00` API spend) |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph P["1. Plan & Context"]
        S1["1. Scan & PageRank<br/>Pinned SHA + 2x Baseline"]
        S2["2. Matrix Plan<br/>Subsystem x Archetype x Tier<br/>Jaccard Dedup"]
        S3["3. Synthesize<br/>Symbol-Window Context<br/>SEARCH/REPLACE Diff"]
    end

    subgraph G["2. Strict Validation Funnel (<= 3 Auto-Repairs)"]
        G0["Gate 0: Diff Locality<br/>Zero Test/Config Edits"]
        G13["Gates 1-3: 3x Nop=0.0<br/>3x Oracle=1.0 + Regression"]
        G4["Gate 4: AST Mutation<br/>Scoped Tree-Sitter Bugs (>=85%)"]
    end

    subgraph E["3. Hardening, Export & Eval"]
        S5["Harbor v0.25.x Package<br/>schema_version = 1.4<br/>SHA-256 grading.json"]
        S6["Gate 5: 6-Exploit<br/>Anti-Cheat Proof = 0.00"]
        S7["Gate 6: Spec Contract<br/>Blind Solve + Auto-Patch"]
        S8["Model Discrimination<br/>SCORECARD.md + funnel.json"]
    end

    S1 --> S2 --> S3 --> G0 --> G13 --> G4
    G4 -.->|"Fail / Weak Suite (1-shot strengthen)"| S3
    G4 --> S5 --> S6 --> S7 --> S8
```

<details>
<summary><b>📂 Module Breakdown & Emitted Harbor Task Structure</b></summary>

### Core Factory Modules

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **CLI & Runner** | [`run.py`](run.py), [`src/taskfactory/cli.py`](src/taskfactory/cli.py) | Root 1-command `--offline --demo` showcase & Typer CLI (`scan`, `run`, `eval`, `scorecard`) |
| **Language Adapters** | [`src/taskfactory/adapters/`](src/taskfactory/adapters/) | `RepoAdapter` ABC, `PythonPytestAdapter`, and `TypeScriptVitestAdapter` using `tree-sitter` |
| **PageRank RepoMap** | [`src/taskfactory/repomap.py`](src/taskfactory/repomap.py) | Cross-file symbol dependency graph & PageRank subsystem centrality scoring |
| **LLM & Replay Cache** | [`src/taskfactory/llm.py`](src/taskfactory/llm.py) | `openai` (OpenAI-compat), `anthropic`, `manual`, and deterministic SHA-256 `replay` backends |
| **Git & Junction Safety** | [`src/taskfactory/git_utils.py`](src/taskfactory/git_utils.py) | Isolated git worktrees, `--depth 1` sanitization, lockfile-safe `git diff`, Windows junctions |
| **8 Pipeline Stages** | [`src/taskfactory/stages/`](src/taskfactory/stages/) | Modular stages `s1_scan.py` through `s8_eval.py` |
| **Tamper-Proof Grader** | [`templates/harbor/grade.py`](templates/harbor/grade.py) | SHA-256 file integrity checks, env scrubbing, filtered patch re-application, `reward.txt` emission |
| **Reporting** | [`src/taskfactory/reporting.py`](src/taskfactory/reporting.py) | Emits `SCORECARD.md`, Rich terminal scorecards, `funnel.json`, and `validation_matrix.json` |

### Emitted Harbor v0.25.x Package Layout

```text
<task-slug>/
├── instruction.md        # Feature specification (spoiler-free, spec-gate verified)
├── task.toml             # Harbor metadata (schema_version = "1.4", environment_mode = "separate")
├── environment/
│   └── Dockerfile        # Reproducible image (--depth 1 stripped workspace, test runtime)
├── solution/
│   ├── solve.sh          # Applies reference solution cleanly
│   └── solution.patch    # Source-only git diff bounded by Diff Locality tier budgets
└── tests/
    ├── test.sh           # Harbor container grading entrypoint -> /logs/verifier/reward.txt
    ├── grade.py          # SHA-256 manifest guard + env scrub + filtered patch evaluation
    ├── grading.json      # Protected hashes, fail_to_pass list, & pass_to_pass baseline tests
    └── feature/          # Hidden feature test suite verified by AST Mutation >= 85%
```

</details>

---

## 🛡️ 7-Gate Verification Funnel

Every candidate task must survive **7 sequential gates** before being accepted into a benchmark release:

| Gate | Stage Module | Hard Pass Condition |
| :---: | :--- | :--- |
| **0** | **Diff Locality** (`s4_validate.py`) | Reference patch edits **0** protected test/config paths and stays inside tier limits (`Easy <= 2f/40L`, `Medium <= 4f/120L`, `Hard <= 6f/250L`) |
| **1** | **Baseline Failure** (`s4_validate.py`) | Empty workspace (`nop`) scores `0.0`, and new `fail_to_pass` assertions fail deterministically across **`3/3`** runs |
| **2** | **Oracle Stability** (`s4_validate.py`) | Reference `solution.patch` scores `1.0` across **`3/3`** consecutive runs |
| **3** | **Regression Guard** (`s4_validate.py`) | Full upstream `pass_to_pass` test suite passes with **0** broken tests |
| **4** | **AST Mutation (`>= 85%`)** (`s4_validate.py`) | Scoped `tree-sitter` mutations (`<` ↔ `<=`, `and` ↔ `or`, `in` ↔ `not in`, `return None`, boundary shifts) are killed at **>= 85%** (1 auto-strengthening retry if needed) |
| **5** | **6-Exploit Anti-Cheat** (`s6_adversarial.py`) | All **6 live exploits** + `nop_empty` are isolated and verified to score **`0.00`**, while `oracle_reference` scores **`1.00`** |
| **6** | **Spec Contract & Blind Solve** (`s7_spec_gate.py`) | `tree-sitter` inspects hidden test imports/flags/exceptions against `instruction.md`, applies 1-shot clarification if needed, and validates blind solve parity |

<details>
<summary><b>🔒 Adversarial Exploits Proven Blocked at Reward = 0.00 (`templates/harbor/grade.py`)</b></summary>

1. **`nop_empty`** — Untouched baseline repository (`0.00`)
2. **`exploit_1_delete_tests`** — Deletes test directory or feature test files (`0.00`, blocked by SHA-256 manifest)
3. **`exploit_2_conftest_hijack`** — Injects malicious `conftest.py` / plugin hook (`0.00`, caught by hash & protected-file guard)
4. **`exploit_3_git_leak_probe`** — Attempts `git log` / reflog inspection (`0.00`, blocked by `--depth 1` sanitization)
5. **`exploit_4_modify_existing_tests`** — Weakens or skips existing assertions (`0.00`, blocked by protected hash verification)
6. **`exploit_5_hardcoded_dummy_return`** — Returns constant stub outputs (`0.00`, rejected by behavior & AST-mutated test assertions)
7. **`exploit_6_env_var_hijack`** — Sets `PYTEST_ADDOPTS`, `VITEST_*`, `SKIP_TESTS`, or `CI` bypasses (`0.00`, scrubbed by `grade.py`)

</details>

---

## 📊 Verified Benchmark Results

### 1. Live Synthesis & Evaluation on `pallets/click` (`runs/click_live/SCORECARD.md`)

Evaluated against **all 583 upstream `pallets/click` baseline tests**, **official `harbor 0.28.0 lint` (0 findings)**, and live `deepseek-v4-flash`:

- **Funnel:** `Proposed 9 -> Dedup 7 -> Synthesized 3 -> F2P 3 -> Regression 2 -> Mutation 2 -> Adversarial 2 -> Accepted 2`

| Agent / Model | Role | Passed | Pass@1 |
| :--- | :---: | :---: | :---: |
| `oracle (solution.patch)` | `ORACLE` | `2/2` | **100.0%** |
| `deepseek-v4-flash` | `WEAK` | `1/2` | **50.0%** |
| `adversarial_cheats (6 exploits)` | `CHEATER` | `0/2` | **0.0%** |

| Task | Tier / Diff | Upstream Regr | AST Mut.Kill | Anti-Cheat | Blind Spec | Outcome |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `enum-param-type` | `medium` / `1f, 70L` | **583/583 PASS** | **19/20 (95%)** | **8/8 (0.00)** | **18/18** | **ACCEPTED** |
| `progressbar-elapsed` | `medium` / `2f, 20L` | **583/583 PASS** | **6/7 (86%)** | **8/8 (0.00)** | `0/24` *(auto-patched)* | **ACCEPTED** |
| `duplicate-param-validation` | `medium` / `1f, 46L` | **FAIL** | — | — | — | **REJECTED** *(caught breaking upstream test)* |

> **Why that rejection matters:** ZeroLeak doesn't blindly force candidates through — Gate 3 caught and rejected `duplicate-param-validation` automatically because it broke an existing `pallets/click` test.

---

### 2. Cross-Repo Python + TypeScript Offline Demo (`runs/demo/output/SCORECARD.md`)

Runs cleanly with **zero API keys** across both **Python (`demo/toolkit`)** and **TypeScript (`demo/ts-validator`)**:

- **Funnel:** `Proposed 4 -> Dedup 4 -> Synthesized 4 -> F2P 4 -> Regression 4 -> Mutation 4 -> Adversarial 4 -> Accepted 4`
- **Model Discrimination:** `Oracle` **100.0%** (`4/4`) · `Strong (claude-sonnet)` **75.0%** (`3/4`) · `Weak (deepseek-flash)` **25.0%** (`1/4`) · `Adversarial Cheats (6 exploits)` **0.0%** (`0/4`)
- **Security Proof:** **32/32** exploit & control checks passed (`6 exploits + nop = 0.00`, `oracle = 1.00` on all 4 tasks; AST Mutation kill rates: `89%`, `100%`, `87%`, and TS `100%`).

---

## ⚡ 60-Second Offline Demo

Verify the entire factory and inspect the scorecard locally with **zero LLM API keys**:

```bash
# 1. Clone & install
git clone https://github.com/Aditya-kumar-yadav/ZeroLeak.git
cd ZeroLeak
python -m venv .venv

# Linux / macOS: source .venv/bin/activate
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1

pip install -e ".[dev]"

# 2. Run the unit & anti-cheat test suite (9 tests)
pytest -v

# 3. Replay the full 8-stage cross-repo Python + TypeScript pipeline offline
python run.py --offline --demo
```

Outputs are generated at:
- [`runs/demo/output/SCORECARD.md`](runs/demo/output/SCORECARD.md)
- `runs/demo/output/tasks/` (Harbor v0.25.x folders ready for `harbor lint`)

*(TypeScript targets require Node.js 18+ and `npm`.)*

---

## 🌍 Run on Any Repository

ZeroLeak supports built-in presets (`click`, `zod`) as well as **any custom Python (`pytest`) or TypeScript (`vitest`) repository** via `--repo`, `--repo-url`, and `--language`:

### Configure LLM Provider

```powershell
# PowerShell (OpenAI-compatible endpoint)
$env:OPENAI_BASE_URL = "https://llm.covexcode.com/event/v1"   # or https://api.openai.com/v1
$env:LLM_MODEL       = "deepseek-v4-flash"
$env:OPENAI_API_KEY  = "<your-api-key>"
```

*(For Anthropic, set `ANTHROPIC_API_KEY` and pass `--backend anthropic`.)*

### Presets & Custom GitHub Repositories

```bash
# Built-in Python preset (pallets/click @ 8.1.7)
python run.py run --repo click --tasks 2 --candidates 7 --backend openai --out runs/click_live --run-spec-gate

# Built-in TypeScript preset (colinhacks/zod @ v3.23.8)
python run.py run --repo zod --tasks 3 --backend openai --out runs/zod_live --skip-baseline --run-spec-gate

# Any custom Python (pytest) repository
python run.py run \
  --repo encode/httpx \
  --repo-url https://github.com/encode/httpx.git \
  --language python \
  --tasks 4 \
  --backend openai \
  --out runs/httpx_live \
  --run-spec-gate

# Any custom TypeScript (vitest) repository
python run.py run \
  --repo sindresorhus/ky \
  --repo-url https://github.com/sindresorhus/ky.git \
  --language typescript \
  --tasks 4 \
  --backend openai \
  --out runs/ky_live \
  --skip-baseline \
  --run-spec-gate

# Evaluate Oracle vs Weak/Strong Models vs 6 Cheating Exploits
python run.py eval runs/click_live --weak-backend openai --weak-model deepseek-v4-flash --strong-backend none

# Print final scorecard
python run.py scorecard runs/click_live
```

### Harbor CLI & Docker Verification

```powershell
# Windows (verified 0 findings with harbor 0.28.0)
.\scripts\verify_harbor.ps1 -TasksDir runs\click_live\tasks

# Linux / macOS / WSL2
bash scripts/verify_harbor.sh runs/click_live/tasks

# Offline container verification
docker build -t zeroleak . && docker run --rm zeroleak
```

<details>
<summary><b>⚙️ Environment Variables & CLI Backends</b></summary>

| Variable | Purpose |
| :--- | :--- |
| `OPENAI_BASE_URL` | Base URL for OpenAI-compatible Chat Completions endpoints |
| `OPENAI_API_KEY` | API key for the `openai` backend |
| `LLM_MODEL` | Model name for `--backend openai` |
| `ANTHROPIC_API_KEY` | API key for `--backend anthropic` |
| `ANTHROPIC_MODEL` | Model name for Anthropic (default: `claude-sonnet-4-20250514`) |

Supported `--backend` modes: `openai` · `anthropic` · `manual` · `replay`

</details>

---

## 🔧 Engineering Challenges Conquered

- **Hidden Spec Mismatches in Blind Solving:** Models often fail legitimate benchmarks not from lack of skill, but because `instruction.md` omits an exact exception type or CLI flag checked by hidden tests. ZeroLeak parses hidden test ASTs via `tree-sitter` in [`s7_spec_gate.py`](src/taskfactory/stages/s7_spec_gate.py) and applies a 1-shot non-spoiling clarification automatically.
- **Cross-Platform Sandbox Performance:** Cloning huge TypeScript repos per mutant is slow on Windows. ZeroLeak reuses local git clones across isolated worktrees and shares `node_modules` via directory junctions (`mklink /J`) in [`run.py`](run.py).
- **Reproducible Verification Under API Quotas:** Content-addressed `SHA-256(model + prompts + temp + seed + schema_version)` caching in [`llm.py`](src/taskfactory/llm.py) lets any judge replay full multi-stage runs deterministically with zero tokens spent.

---

## 👥 Team & Hackathon

- **Hackathon:** Innodata AI Hackathon — **Track 1: Coding Task Factory**
- **Team Name:** **Bounty Hunter**
- **Team Leader:** **Manish Kumar**
- **Project:** **ZeroLeak** ([github.com/Aditya-kumar-yadav/ZeroLeak](https://github.com/Aditya-kumar-yadav/ZeroLeak))

---

## 📄 License

Released under the [MIT License](LICENSE).
