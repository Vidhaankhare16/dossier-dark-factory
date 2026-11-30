# Dossier service, stage 1

Build and start (no other setup):

```sh
docker build -t dossier-s1 stage-1 && docker run --rm -e PORT=8080 -p 8080:8080 \
  -e NIMBLE_API_KEY=... -e NIMBLE_BASE_URL=http://web:8080/nimble dossier-s1
```

Leave `NIMBLE_BASE_URL` unset to use the live Nimble endpoint. Tavily is not used.

- Python 3.12, aiohttp, one process, in-memory state (lost on restart, as §2 allows).
- Every provider call goes through `web_router` (`webrouter[search,extract,research]>=0.12.0`,
  pinned to 0.12.0 by `constraints.txt`, the version the mock endpoints answer for).
- Passwords are hashed with scrypt.

## Research strategy (per build, at most 80 units)

1. Nimble research run for the six fields (25 units), started first so its units are reserved.
2. Nimble `lite` search for the normalised domain (1) and for the company name (1).
3. Nimble extract of each distinct result URL (1 per URL, at most 20).
4. Every prose sentence of every extracted page is tested against Appendix A; research claims
   count only when their citation supports the claimed value. The value with the most
   supporting excerpts wins; only excerpts that support it are cited.

Refused calls (429/5xx) cost nothing and are retried after 1.2 s, at most 3 times; a timeout is
charged. A build stops before its spending would pass 80 units.

## Self-check

`bash selfcheck.sh` builds the image, starts the mock web and the service with timeouts, and runs
`tests/smoke.py` against them.
