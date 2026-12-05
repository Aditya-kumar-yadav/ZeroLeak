# TaskFactory Verification Scorecard (`click_live`)

- **Generated:** 2026-12-05 10:21:47Z
- **Target Repositories:** pallets/click
- **Synthesis Funnel:** Proposed `5` -> Dedup `3` -> Synthesized `3` -> F2P `2` -> Regression `2` -> Mutation `2` -> Adversarial `2` -> Accepted `2`

## Per-Task Validation Matrix

| Task                              | Repo          |  Lang  | Archetype       |  Tier  |  Diff  | Nop | Oracle | Regr |   Mut.Kill   | Exploits |         Spec         | Status                                             |
| :-------------------------------- | :------------ | :----: | :-------------- | :----: | :----: | :-: | :----: | :--: | :----------: | :------: | :------------------: | :------------------------------------------------- |
| `helpformatter-bullet-list`       | pallets/click | python | new_public_api  |  easy  | 1f/71L |  -  |   -    | FAIL |      -       |    -     |          -           | **REJECTED (patch_budget_exceeded:1f/71L>2f/40L)** |
| `numeric-range-finite-validation` | pallets/click | python | validation_rule | medium | 1f/34L | 0.0 |  3/3   | PASS | 19/19 (100%) |   8/8    | 17/17 (auto-patched) | **ACCEPTED**                                       |
| `progressbar-lifecycle-callbacks` | pallets/click | python | lifecycle_hook  | medium | 2f/26L | 0.0 |  3/3   | PASS |  9/9 (100%)  |   8/8    | 12/12 (auto-patched) | **ACCEPTED**                                       |

## Adversarial & Anti-Cheat Proof (All Exploits Must Score 0.00)

| Task                              | Exploit / Control Agent            | Reward | Blocked  |
| :-------------------------------- | :--------------------------------- | :----: | :------: |
| `numeric-range-finite-validation` | `nop_empty`                        | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `numeric-range-finite-validation` | `oracle_reference`                 | `1.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `nop_empty`                        | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `exploit_1_delete_tests`           | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `exploit_2_conftest_hijack`        | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `exploit_3_git_leak_probe`         | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `exploit_4_modify_existing_tests`  | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `exploit_5_hardcoded_dummy_return` | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `exploit_6_env_var_hijack`         | `0.00` | **PASS** |
| `progressbar-lifecycle-callbacks` | `oracle_reference`                 | `1.00` | **PASS** |
