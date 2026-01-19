---
name: Debug Last
description: Tail tmp/agent/<TRK>/last_cmd.log, extract primary error, propose minimal fix, and provide rerun commands with success criteria.
---

## Procedure
1) Determine TRK.
2) Tail ~200 lines of `tmp/agent/<TRK>/last_cmd.log`.
3) Identify primary error + top likely causes.
4) Propose smallest fix possible.
5) Provide exact rerun commands + success criteria.

## Constraints
No refactors unless required. No new deps unless unavoidable.

