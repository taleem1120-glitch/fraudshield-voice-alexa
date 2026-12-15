# Relay transport limits and memory retention — 2026-12-15

Parent: 427bdebc8737050a6f9611cfd979e7b9038b1415. Linux, CPython 3.13.5, Uvicorn 0.48.0 and websockets 16.0. Local synthetic signed traffic only. No Twilio usage or charges. Local source copies of the parent relay and load harness were checked against Git blob IDs.

Changes: configure the local Uvicorn sans-I/O transport with ws_max_size=MAX_FRAME (8192) and ws_per_message_deflate=False. The relay application is unchanged. This reduces the message-size limit before application processing and avoids compression state in the local transport. It is not a global ingress memory bound or a production deployment.

Boundary test passed: a client offered compression, none was negotiated; exact 8192-byte text message accepted, 8193-byte message rejected with WebSocket code 1009; a subsequent signed session completed normally. Six diagnostic unit tests also passed.

A/B comparison: 12 fixed batches of 100 clients per process; discard 3 warmup batches for memory analysis. Two pairs executed in opposite order (baseline/candidate, candidate/baseline). Each run used a fresh server, same local load harness except transport flags, no forced GC. All 4800 sessions completed with no recorded errors or cross-session context. Units below are KiB, except text-only local P95 in ms.

| Run | Completed | Post-warmup USS first | USS last | USS growth | P95 range across batches |
|---|---:|---:|---:|---:|---:|
| Baseline 1 | 1200 | 99024 | 108876 | 9852 | 8.755–92.639 |
| Candidate 1 | 1200 | 89004 | 91768 | 2764 | 10.393–29.462 |
| Baseline 2 | 1200 | 98480 | 114040 | 15560 | 10.371–21.996 |
| Candidate 2 | 1200 | 88996 | 91728 | 2732 | 9.370–15.013 |

Post-batch file descriptors remained 11 in all runs. The reductions in USS growth were approximately 71.9% and 82.4% in the two pairs. Positive residual growth remains; these short tests do not prove a plateau, absence of a leak, or a general latency improvement. Because both transport settings changed together, their individual effects were not isolated. The repeated parent retention probe (10 requested seconds) completed 2100 sessions, zero errors, with USS growth of 32872 KiB after three warmup batches; it is separate from the fixed-batch comparison.

Reproduction:
```sh
python -m unittest test_relay_memory -v
python evaluation/relay_transport_check.py
python evaluation/relay_load.py 100 100 100 100 100 100 100 100 100 100 100 100 > run.jsonl
python evaluation/relay_memory.py run.jsonl --warmup 3
```
Use the parent revision for the comparison baseline. The parent boundary test is not expected to pass. For future isolated deployment, review equivalent server configuration with explicit message-size and compression limits, and test actual Twilio handshake compatibility before enabling public access. The local versions differ from contest CI; full repository suite, CI, long soak, public ingress rate and buffer limits, independent accuracy benchmark, direct competitor comparison and live voice remain unverified. No promotion to the contest branch or production was performed.
