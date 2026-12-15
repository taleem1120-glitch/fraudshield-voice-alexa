# Relay memory diagnostic run — 2026-12-15

Parent: 875c4d692b3ddd9c3a1575788ce4dd1247a242a2. Source files used for local testing were reconstructed from GitHub and their Git blob IDs checked. Linux x86_64, CPython 3.13.5, uvicorn 0.48.0, websockets 16.0; dependency versions differ from the contest CI environment. Localhost only; synthetic sessions; no Twilio charges.

- Memory diagnostic unit tests: 6/6 passed.
- Unprofiled integration on parent: 10, 50, 100 simultaneous clients, 160 completed, zero errors.
- Parent retention run: 30 batches of 100 clients, 3000 completed, zero errors, 15-second requested workload. Excluding first 3 batches, RSS/PSS/USS each rose 28000 KiB; post-batch FDs stayed 11. Local textual P95 across all batches 9.362–24.127 ms. This is evidence of short-run retention, not proof of a leak.
- Optional profiler run on candidate: 12 batches of 100 clients, 1200 completed, zero errors, 8-second requested workload. In final batch traced Python allocations fell from 6894679 to 456628 bytes after explicit GC. No live RelaySession objects observed before or after GC in any of the 12 post-batch samples. Post-GC USS rose from 96988 to 97820 KiB across the 12 batches; FDs remained 12 (includes profiling IPC).
- Candidate normal mode regression: 160 sessions in stages 10/50/100, zero errors; no profiling fields emitted. Six memory tests rerun successfully.

Commands (from repo root):
```sh
python -m unittest test_relay_memory -v
python evaluation/relay_load.py 10 50 100
python evaluation/relay_load.py 100 --seconds 15 --interval 0.3 > retention.jsonl
python evaluation/relay_memory.py retention.jsonl --warmup 3
python evaluation/relay_load.py 100 --seconds 8 --interval 0.2 --profile-python > profile.jsonl
```

The optional profiler starts tracemalloc only inside the server child and explicitly collects garbage after every batch. Its results must not be compared as ordinary latency benchmarks. GC may change allocator behavior. No production change or leak fix is claimed. Unprofiled and profiled long-duration measurements (30/60/120 minutes), complete regression suite and CI, independent classification data and live voice validation remain open.
