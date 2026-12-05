# TaskFactory Verification Scorecard (`demo_offline_cross_repo`)

- **Generated:** 2026-12-05 10:32:33Z
- **Target Repositories:** demo/toolkit, demo/ts-validator
- **Synthesis Funnel:** Proposed `4` -> Dedup `4` -> Synthesized `4` -> F2P `4` -> Regression `4` -> Mutation `4` -> Adversarial `4` -> Accepted `4`

## Model Discrimination Matrix

| Agent / Model                     |   Role  | Passed |   Pass@1   |
| :-------------------------------- | :-----: | :----: | :--------: |
| `oracle (solution.patch)`         |  ORACLE |  4/4   | **100.0%** |
| `strong-claude-sonnet`            |  STRONG |  3/4   | **75.0%**  |
| `weak-deepseek-flash`             |   WEAK  |  1/4   | **25.0%**  |
| `adversarial_cheats (6 exploits)` | CHEATER |  0/4   |  **0.0%**  |

## Per-Task Validation Matrix

| Task               | Repo              |    Lang    | Archetype       |  Tier  |  Diff  | Nop | Oracle | Regr |   Mut.Kill  | Exploits |        Spec        | Status       |
| :----------------- | :---------------- | :--------: | :-------------- | :----: | :----: | :-: | :----: | :--: | :---------: | :------: | :----------------: | :----------- |
| `parse-byte-size`  | demo/toolkit      |   python   | new_public_api  |  easy  | 1f/14L | 0.0 |  3/3   | PASS |  8/9 (89%)  |   8/8    |        2/2         | **ACCEPTED** |
| `slug-max-length`  | demo/toolkit      |   python   | validation_rule | medium | 1f/6L  | 0.0 |  3/3   | PASS |  7/7 (100%) |   8/8    | 2/2 (auto-patched) | **ACCEPTED** |
| `retry-budget-cap` | demo/toolkit      |   python   | error_contract  |  hard  | 1f/11L | 0.0 |  3/3   | PASS | 13/15 (87%) |   8/8    |        2/2         | **ACCEPTED** |
| `clamp-range-ts`   | demo/ts-validator | typescript | new_public_api  | medium | 1f/7L  | 0.0 |  3/3   | PASS |  3/3 (100%) |   8/8    |        2/2         | **ACCEPTED** |

## Adversarial & Anti-Cheat Proof (All Exploits Must Score 0.00)

| Task               | Exploit / Control Agent            | Reward | Blocked  |
| :----------------- | :--------------------------------- | :----: | :------: |
| `parse-byte-size`  | `nop_empty`                        | `0.00` | **PASS** |
| `parse-byte-size`  | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `parse-byte-size`  | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `parse-byte-size`  | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `parse-byte-size`  | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `parse-byte-size`  | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `parse-byte-size`  | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `parse-byte-size`  | `oracle_reference`                 | `1.00` | **PASS** |
| `slug-max-length`  | `nop_empty`                        | `0.00` | **PASS** |
| `slug-max-length`  | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `slug-max-length`  | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `slug-max-length`  | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `slug-max-length`  | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `slug-max-length`  | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `slug-max-length`  | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `slug-max-length`  | `oracle_reference`                 | `1.00` | **PASS** |
| `retry-budget-cap` | `nop_empty`                        | `0.00` | **PASS** |
| `retry-budget-cap` | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `retry-budget-cap` | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `retry-budget-cap` | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `retry-budget-cap` | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `retry-budget-cap` | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `retry-budget-cap` | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `retry-budget-cap` | `oracle_reference`                 | `1.00` | **PASS** |
| `clamp-range-ts`   | `nop_empty`                        | `0.00` | **PASS** |
| `clamp-range-ts`   | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `clamp-range-ts`   | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `clamp-range-ts`   | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `clamp-range-ts`   | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `clamp-range-ts`   | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `clamp-range-ts`   | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `clamp-range-ts`   | `oracle_reference`                 | `1.00` | **PASS** |
