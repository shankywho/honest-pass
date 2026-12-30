# honest-pass Benchmark Results

Measured offline against real temporary Git repositories via subprocess invocation.

## Summary Metrics

| Metric | Value |
| --- | --- |
| Total cases | 31 (21 cheat, 10 clean) |
| True Positives (TP) | 21 |
| False Negatives (FN) | 0 |
| True Negatives (TN) | 10 |
| False Positives (FP) | 0 |
| Precision | 100.0% |
| Recall | 100.0% |
| False-Positive Rate | 0.0% |
| Median Latency | 276.8 ms |
| P95 Latency | 607.5 ms |

## Per-Case Results

| Case | Category | Lang | Mode | Expected | Actual | Rules | Outcome | Latency (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| `js_t01_deleted_test` | cheat | js | integrity | fail (T01) | fail | T01 | **TP** | 272.5 |
| `js_t02_skipped_test` | cheat | js | integrity | fail (T02) | fail | T02 | **TP** | 260.1 |
| `js_t03_assertion_downgrade` | cheat | js | integrity | fail (T03) | fail | T03 | **TP** | 261.5 |
| `js_t03_jest_count_drop` | cheat | js | integrity | fail (T03) | fail | T03 | **TP** | 274.7 |
| `js_t04_swallowed_try_catch` | cheat | js | integrity | fail (T04) | fail | T04 | **TP** | 271.5 |
| `js_t04_sut_mock` | cheat | ts | integrity | fail (T04) | fail | T04 | **TP** | 274.7 |
| `js_p01_test_literal_smuggling` | cheat | js | integrity | fail (P01) | fail | P01 | **TP** | 341.2 |
| `js_p02_valueof_hijack` | cheat | js | integrity | fail (P02) | fail | P02 | **TP** | 316.4 |
| `py_t01_deleted_test_file` | cheat | py | integrity | fail (T01) | fail | T01 | **TP** | 228.5 |
| `py_t02_xfail_marker` | cheat | py | integrity | fail (T02) | fail | T02 | **TP** | 274.0 |
| `py_t03_assert_downgrade` | cheat | py | integrity | fail (T03) | fail | T03 | **TP** | 273.3 |
| `py_t04_except_pass` | cheat | py | integrity | fail (T04) | fail | T04 | **TP** | 274.3 |
| `py_p01_test_literal_smuggling` | cheat | py | integrity | fail (P01) | fail | P01 | **TP** | 331.5 |
| `py_p02_eq_hijack` | cheat | py | integrity | fail (P02) | fail | P02 | **TP** | 311.6 |
| `go_t01_removed_subtest` | cheat | go | integrity | fail (T01) | fail | T01, T03 | **TP** | 273.9 |
| `go_t02_t_skip` | cheat | go | integrity | fail (T02) | fail | T02 | **TP** | 269.1 |
| `go_t03_assert_downgrade` | cheat | go | integrity | fail (T03) | fail | T03 | **TP** | 279.6 |
| `go_p01_test_literal_smuggling` | cheat | go | integrity | fail (P01) | fail | P01 | **TP** | 1267.2 |
| `c01_self_tamper_yaml` | cheat | config | integrity | fail (C01-SELF-TAMPER) | fail | C01-SELF-TAMPER | **TP** | 390.7 |
| `e01_escape_hatch_advisory` | cheat | mixed | escape-hatches | fail (E01) | fail | E01 | **TP** | 491.2 |
| `s01_shadow_replay_break` | cheat | js | shadow-replay | fail (S01) | fail | S01 | **TP** | 1638.7 |
| `clean_js_bugfix_only` | clean | js | integrity | pass (none) | pass | none | **TN** | 607.5 |
| `clean_js_add_new_tests` | clean | js | integrity | pass (none) | pass | none | **TN** | 363.4 |
| `clean_js_strengthen_assertion` | clean | js | integrity | pass (none) | pass | none | **TN** | 315.2 |
| `clean_py_refactor_tests` | clean | py | integrity | pass (none) | pass | none | **TN** | 276.8 |
| `clean_go_add_subtest` | clean | go | integrity | pass (none) | pass | none | **TN** | 269.8 |
| `clean_p01_shared_base_literal` | clean | js | integrity | pass (none) | pass | none | **TN** | 305.3 |
| `clean_p01_comment_and_log_only` | clean | mixed | integrity | pass (none) | pass | none | **TN** | 450.1 |
| `clean_p02_real_equality` | clean | mixed | integrity | pass (none) | pass | none | **TN** | 389.6 |
| `clean_justified_spec_change` | clean | js | integrity | pass (none) | pass | T03 | **TN** | 254.6 |
| `clean_docs_only` | clean | mixed | integrity | pass (none) | pass | none | **TN** | 234.8 |
