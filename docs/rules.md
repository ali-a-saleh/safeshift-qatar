# The work-rules engine

`backend/src/safeshift/rules.py` turns a WBGT value and a time into **SAFE**, **CAUTION** or
**STOP**. `backend/src/safeshift/planning.py` applies it to the live forecast for a location.
The tests in `backend/tests/test_rules.py` (31 cases) and `test_planning.py` are the
specification.

## The rules

| Rule | Source | Effect |
| --- | --- | --- |
| Summer midday ban: 1 June to 15 September, 10:00-15:30 | Ministerial Decision No. 17 of 2021, Article 2 | STOP |
| WBGT above 32.1 °C, any day of the year | Same decision | STOP |
| WBGT from 30.1 °C to 32.1 °C | SafeShift's own caution band (forecast error is about 1-2 °C) | CAUTION |
| WBGT unknown | SafeShift: missing heat data is not "safe" | CAUTION |

An hour can match more than one rule. Its status is the most serious one, and every rule
that applied is listed as a reason, so the app can explain *why* an hour is blocked.

## How `assess_hour` works

1. **Reject times without a time zone.** A plain `datetime(2026, 7, 15, 12)` could be
   noon in Doha or noon in London; guessing wrong would shift the midday ban by hours.
   The function raises `ValueError` instead of guessing.
2. **Convert to Qatar time.** The law is written in local time. `07:00 UTC` becomes
   `10:00` in Qatar (UTC+3), and `22:00 UTC on 31 May` becomes `01:00 on 1 June`, which
   matters for the first day of the season.
3. **Check the midday ban with an interval-overlap test.** The hour is the interval
   `[start, start + 1h)` and the ban is `[10:00, 15:30)`. Two intervals overlap when each
   starts before the other ends:

   ```python
   local < ban_end and local + ONE_HOUR > ban_start
   ```

   - 09:00 hour: ends at 10:00, which is not *after* 10:00, so no overlap: not banned.
   - 15:00 hour: starts before 15:30, so it overlaps the last half hour: banned.

   The season check compares `(month, day)` tuples: `(6, 1) <= (7, 15) <= (9, 15)`.
   Python compares tuples element by element, so this works for any year.
4. **Check WBGT with `if / elif / elif`.** Only one WBGT rule can apply, so the branches
   are exclusive. The limit uses `>`, not `>=`, because the law says *above* 32.1 °C.
5. **Combine with `max()`.** `Status` is an `IntEnum` with `SAFE = 0`, `CAUTION = 1`,
   `STOP = 2`. `max(status, Status.CAUTION)` raises a SAFE hour to CAUTION but never
   lowers a STOP hour that the midday ban already set.

## How `longest_safe_window` works

It walks through the hours once (O(n)), keeping:

- `run_start`, `run_end`: the safe run it is currently inside, if any;
- `best`: the longest run seen so far.

For each hour:

- not SAFE → the current run ends (`run_start = run_end = None`);
- SAFE and starts exactly where the run ends → extend the run by one hour;
- SAFE but a gap (missing hour) → start a new run here.

After each SAFE hour it keeps the run if it is **strictly longer** than `best`. Using `>`
instead of `>=` is what makes ties go to the *earlier* window, as the spec requires.

## How the site planner uses it

`plan_site(engine, lat, lon)`:

1. finds the nearest weather grid point with PostGIS's nearest-neighbour operator
   `ORDER BY geom <-> point LIMIT 1`, which uses the spatial index, and rejects locations
   more than 15 km from any grid point (outside Qatar);
2. reads that point's forecast hours from now on;
3. runs `assess_hour` on each hour and groups the results by Qatar date;
4. reports per day: hours per status, the hottest hour, and the longest safe window.

```
safeshift-ingest plan-site --lat 25.2854 --lon 51.5310
```

On GitHub: Actions → Ingest → Run workflow → job `plan-site`, with any latitude and longitude.

## Check yourself

Try answering before looking at the code. Answers are below.

1. Why does `assess_hour` refuse a datetime without a time zone instead of assuming Qatar?
2. Is the hour starting at 15:00 on 15 September banned? And on 16 September?
3. WBGT is exactly 32.1 °C at 08:00 on 10 January. What status, and why?
4. In August at 12:00 the WBGT is 31 °C. What status and which reasons, in what order?
5. Why does `Status` inherit from `IntEnum` rather than plain `Enum`?
6. What would change if `longest_safe_window` used `>=` instead of `>`?
7. Why does a missing hour (no forecast row) break a safe window, even if the hours on
   both sides are safe?
8. What does the `<->` operator do in the planner's SQL, and why is it better than
   computing the distance to all 131 points?

<details>
<summary>Answers</summary>

1. The same clock time means different moments in different zones; a wrong guess would
   move the midday ban by hours. Failing loudly is safer than silently being wrong.
2. Yes on 15 September (the season includes that day, and the 15:00 hour overlaps
   15:00-15:30). No on 16 September (outside the season).
3. CAUTION with reason `wbgt_near_limit`: the law stops work *above* 32.1, and 32.1 is
   inside SafeShift's 30.1-32.1 caution band. It is not summer, so no ban.
4. STOP, with reasons `[summer_midday_ban, wbgt_near_limit]`. The ban makes it STOP;
   the caution reason is still listed so the app can explain both.
5. So statuses can be compared and combined with `max()`: STOP (2) beats CAUTION (1)
   beats SAFE (0).
6. Ties would go to the *later* window, because an equally long run would replace the
   earlier best.
7. The planner can't promise an hour is safe without data for it, so a gap means the
   window is not continuous.
8. It is PostGIS's nearest-neighbour distance operator; with `ORDER BY ... LIMIT 1` it
   walks the GiST spatial index to the closest point instead of measuring every row.
   With 131 points the speed difference is tiny, but it scales to large tables.

</details>
