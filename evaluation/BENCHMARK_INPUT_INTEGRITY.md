# Benchmark input integrity — 2026-12-15

Parent 00ce54b5afe5e1ffb9432f66d916c7e76ce1d6d0, regression job 152670833193 passed 69 tests and three authored transcript sets (24, 20, 24; one false positive, zero false negatives in the observed runs). Those are regression probes, not independent field data.

Add strict bounded transcript loader, case label checks, exact NFKC/casefold/whitespace normalized duplicate detection across all three authored sets and exact training-example overlap detection. Both benchmark scripts use the shared loader; CI runs the cross-set gate before benchmark metrics. Seven local unit tests passed under Python 3.13.5. The complete authored datasets have not yet been checked by the new gate; CI pending. No model or alert threshold changes, no new labels, no claim of independent test data or detection of semantic paraphrase leakage. No production changes or paid service.
