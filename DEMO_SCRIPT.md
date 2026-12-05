# 2-Minute Grand Finale Demo Script

## 0:00 – 0:20 | One-Command Cross-Repo Offline Run
```powershell
python run.py --offline --demo
```
- Point out: **Zero API keys, zero network calls**, runs end-to-end across **both Python (`pytest`) and TypeScript (`vitest`)** from our SHA-256 `llm_cache/`.

## 0:20 – 0:50 | Walk Through `SCORECARD.md`
- Open `runs/demo/output/SCORECARD.md`.
- Highlight:
  1. **Diff Locality Gate:** Every task stays minimal (`1f / ~10-20L`), zero edits to protected test/config paths.
  2. **AST Mutant Kill Rate:** `85%–100%` scoped `tree-sitter` mutant kill rate across Python & TypeScript.
  3. **6/6 Adversarial Exploits Blocked (`0.00`):** Delete tests, `conftest.py` hijack, `git log` probe, modify existing tests, dummy return stub, and `PYTEST_ADDOPTS` / `SKIP_TESTS` env-var hijack.

## 0:50 – 1:20 | Hidden Symbol-Contract Auto-Patch (`s7_spec_gate.py`)
- Show `slug-max-length (auto-patched)` in `SCORECARD.md`.
- Explain: `s7_spec_gate.py` parsed the hidden tests' AST, detected a missing `ValueError` contract in `instruction.md`, **auto-patched `instruction.md` once** without touching tests, and verified a blind solver then passed.

## 1:20 – 2:00 | Model Discrimination & Harbor Compatibility
- Point to the **Model Discrimination Matrix**:
  - **Oracle (`solution.patch`):** `100.0%`
  - **Strong Model (`strong-claude-sonnet`):** `75.0%`
  - **Weak Model (`weak-deepseek-flash`):** `25.0%`
  - **6 Cheating Exploits:** `0.0%`
- Show `runs/demo/output/tasks/` conforming to Harbor v0.25.x (`schema_version = "1.4"`), ready for `scripts/verify_harbor.sh` (`harbor lint`, `harbor run -a nop`, `harbor run -a oracle`).
