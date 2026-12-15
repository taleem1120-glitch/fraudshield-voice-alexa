# Extended retention acceptance — 2026-12-15

Parent df8b657d4c3516ae8fc4d51bd2ced6d3417ebe38. Historical public Actions run 49541639851, job
152532096897: 30-minute synthetic loopback diagnostic, 1407 batches of
100 concurrent sessions, 140700 completed, zero reported errors.
USS after three warmup batches: 22788 to 23476 KiB. The final 705
batches had identical USS (23476 KiB); post-batch descriptors were 11.
Median of batch-level P95 reply times: 17.771 ms; range 12.456–27.947 ms.
Raw JSONL SHA256 reported by the run:
769eaea5284d6c17d1f22781fa5240c17839fd824872176caf5d4b56d2825eac.

Prospective engineering acceptance policy for new experiments: 60 minutes
at 100 concurrent sessions and 120 minutes at 500, repeated local bursts.
No incomplete batches or reported session errors; measurements must be
present; at least 110 batches, excluding first 10 for retention analysis.
Post-warmup peak USS growth <= 8192 KiB; last 100 batches' USS span
<= 1024 KiB; constant post-batch descriptor count after warmup. These
are chosen engineering targets, not an external certification standard.
Elapsed command time is checked, not individual connection lifetime.
Ten local unit tests of the new gate passed; full workflow results pending.
Logs include summary and digest without uploading additional artifacts.
No Twilio network calls or commercial branch changes.
