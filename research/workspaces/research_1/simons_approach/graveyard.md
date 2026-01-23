
<!-- cycle_001 -->
## cycle_001 (rejected)
- **Reason codes**: `NEG_XEV_QUOTED`, `NO_NULL_REJECT`, `SINGLE_DAY_WF_WEAK`, `NO_EXECUTED_LAYER`
- **Summary**: all tested skeleton opportunities show negative quoted-layer xEV on this day; null tests do not reject.

<!-- cycle_002 -->
## cycle_002 (rejected)
- **Reason codes**: `NEG_XEV_QUOTED`, `NO_NULL_REJECT`, `LOW_SAMPLE_MOM`, `NO_EXECUTED_LAYER`
- **Summary**: expanded to **10 tick days** with a **5-day train / 5-day test** split. Quoted-layer xEV remained negative across contexts; null tests did not reject. Negative-control (random timestamps) is also negative (e.g. ~-1.134 bps @60s quoted on test), consistent with spread drag dominating at these horizons.

<!-- cycle_003 -->
## cycle_003 (rejected)
- **Reason codes**: `NEG_XEV_QUOTED`, `NO_NULL_REJECT`, `HORIZON_FRAGILE`, `NO_EXECUTED_LAYER`
- **Summary**: pre-registered medium-move continuation variant (medium follows; high/extreme fade). Small improvements at some horizons (60–900s) but large degradation at 1800–3600s; no null rejection.

<!-- cycle_004 -->
## cycle_004 (rejected)
- **Reason codes**: `NEG_XEV_QUOTED`, `NO_NULL_REJECT`, `HORIZON_FRAGILE`, `NO_EXECUTED_LAYER`
- **Summary**: implemented 3 aggressive follow-ups in one comparison run: (a) two-horizon “short-only continuation”, (b) one-axis conditioning (trend regime), and (c) delta vs direction-symmetric control. Medium-follow variants showed small improvements vs baseline at ~60–180s but degraded sharply at 900s+; quoted xEV stayed negative and null tests did not reject.
