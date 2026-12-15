# Load-harness acceptance hardening — 2026-12-15

Parent: ac230806fbc1a7fe57a1cb9db96add877c8cb52d. Local Linux CPython 3.13.5, Uvicorn 0.48.0, websockets 16.0. No external calls.

The previous harness used Python assert for critical client-response checks (removed by python -O), and a client failing before the release barrier could leave the harness waiting until timeout. Replace those checks with explicit exceptions, observe early client completion, and reject duplicate, invalid or out-of-range readiness signals. These are test-harness integrity changes, not a production application change.

Local results: six new barrier tests and six memory diagnostics tests passed in ordinary mode; six barrier tests passed again under python -O. The optimized-mode actual localhost signed WebSocket load run completed all 1660 sessions at stages 10, 50, 100, 500, 1000, no errors. At 1000 the text-only P95 was 144.009 ms and P99 146.445 ms (single run; not a stable comparative benchmark). Transport boundary check passed again.

Separate parent retention run of 15 requested seconds: 30 batches of 100, 3000 completed, zero errors. After 3 warmup batches, USS rose 6048 KiB (89000 to 95048), with FDs constant at 11. Residual retention is unresolved; no leak-free verdict.

Reproduce:
```sh
python -m unittest test_relay_barrier test_relay_memory -v
python -O -m unittest test_relay_barrier -v
python -O evaluation/relay_load.py 10 50 100 500 1000
python evaluation/relay_transport_check.py
```

Full repository regression suite and CI, long soak, independent accuracy and competitor comparisons, live Twilio voice and external assessment are still open. This isolated engineering candidate has not been promoted to contest or production.
