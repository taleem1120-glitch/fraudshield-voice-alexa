# Link parser integrity and extended retention — 2026-12-15

Parent d3dbeb57f33625dc55fcba9388f909d73c048a55. Extended retention run 49550464287 passed both synthetic local tests:
- 3602 seconds, 2936 batches, 293600 completed sessions, post-warmup peak USS growth 428 KiB, tail span 0 KiB, FDs 11 throughout.
- 7204 seconds, 1998 batches, 999000 completed sessions, post-warmup peak USS growth 136 KiB, tail span 0 KiB, FDs 11 throughout.
- Retention gates passed, zero errors; raw JSONL SHA-256 0102208b7480f5371b8919ce1ebd182dab129d73bd04d4ce3b1dde43fb04eb6f and aebc3c7ba71db2556aaf417137e2f1b80d8a8fafc696fdb87cb6764d29ae8159 respectively.
These are repeated local synthetic sessions, not real voice calls or a service SLA.

Link parser regression reproduced locally on exact parent engine blob 96658d70caab9fc92c2ee5bf82b8dea7165c91cd: six test methods with four errors and six assertion failures (subtests). Fix case-insensitive scheme recognition, catch urllib ValueError, check port, report missing hosts, preserve malformed link text and continue with other links. No network lookup or new numeric risk weight for malformed URLs. Six tests passed on Python 3.13.5. Not a comprehensive URL validator or calibrated fraud classifier. Full branch regression pending. No commercial promotion.
