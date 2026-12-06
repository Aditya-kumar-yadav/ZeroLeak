# TaskFactory Verification Scorecard (`click_live`)

- **Generated:** 2026-12-06 07:06:52Z
- **Target Repositories:** pallets/click
- **Synthesis Funnel:** Proposed `9` -> Dedup `7` -> Synthesized `3` -> F2P `3` -> Regression `2` -> Mutation `2` -> Adversarial `2` -> Accepted `2`

## Model Discrimination Matrix

| Agent / Model                     |   Role  | Passed |   Pass@1   |
| :-------------------------------- | :-----: | :----: | :--------: |
| `oracle (solution.patch)`         |  ORACLE |  2/2   | **100.0%** |
| `deepseek-v4-flash`               |   WEAK  |  1/2   | **50.0%**  |
| `adversarial_cheats (6 exploits)` | CHEATER |  0/2   |  **0.0%**  |

## Per-Task Validation Matrix

| Task                         | Repo          |  Lang  | Archetype       |  Tier  |  Diff  | Nop | Oracle | Regr |   Mut.Kill  | Exploits |         Spec         | Status                                    |
| :--------------------------- | :------------ | :----: | :-------------- | :----: | :----: | :-: | :----: | :--: | :---------: | :------: | :------------------: | :---------------------------------------- |
| `enum-param-type`            | pallets/click | python | new_public_api  | medium | 1f/70L | 0.0 |  3/3   | PASS | 19/20 (95%) |   8/8    | 18/18 (auto-patched) | **ACCEPTED**                              |
| `duplicate-param-validation` | pallets/click | python | validation_rule | medium | 1f/46L | 0.0 |  3/3   | FAIL |      -      |    -     |          -           | **REJECTED (baseline_regression_failed)** |
| `progressbar-elapsed`        | pallets/click | python | new_public_api  | medium | 2f/20L | 0.0 |  3/3   | PASS |  6/7 (86%)  |   8/8    | 0/24 (auto-patched)  | **ACCEPTED**                              |

## Adversarial & Anti-Cheat Proof (All Exploits Must Score 0.00)

| Task                  | Exploit / Control Agent            | Reward | Blocked  |
| :-------------------- | :--------------------------------- | :----: | :------: |
| `enum-param-type`     | `nop_empty`                        | `0.00` | **PASS** |
| `enum-param-type`     | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `enum-param-type`     | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `enum-param-type`     | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `enum-param-type`     | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `enum-param-type`     | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `enum-param-type`     | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `enum-param-type`     | `oracle_reference`                 | `1.00` | **PASS** |
| `progressbar-elapsed` | `nop_empty`                        | `0.00` | **PASS** |
| `progressbar-elapsed` | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `progressbar-elapsed` | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `progressbar-elapsed` | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `progressbar-elapsed` | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `progressbar-elapsed` | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `progressbar-elapsed` | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `progressbar-elapsed` | `oracle_reference`                 | `1.00` | **PASS** |
