Propose the MINIMUM verification commands that give high confidence.

Rules:
- Prefer build/test/smoke run over style/lint.
- Only include lint/format commands if they are known to fail CI or block merges.
- Never include markdown/doc lint unless explicitly requested.

Output:
1) Command
2) Why it matters (1 line)
3) Expected success signal (1 line)