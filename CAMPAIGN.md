**Completed.** See [the measured results](V2-RESULTS.md). The pre-recording plan below describes the original V1 limitations.

# Next hardware study

**Plan only.** The installed LAB1 firmware supports fixed schedules. It cannot execute this CSV. Generate it with `python campaign.py > planned-runs.csv`. The targets are inputs, never measured outcomes.

## What changes

Use six distinct boots on the same device. Record boot number, reset reason, build ID and seed. Confirm the clock restarted. Each boot starts with five minutes of arithmetic-only monitoring. Stream or double-buffer samples in blocks and check sequence continuity. Avoid pauses between blocks during the long baseline. Run the other profiles in seeded order, leaving at least 30 cycles for recovery. Do not classify a rejected or interrupted trial as healthy.

| Profile | Proposed change during the injection window |
|---|---|
| Ramp | Increase the requested wait linearly from zero to target over the assigned duration. Include ramps that stay below deadline. |
| Stall | Block for one cycle with a randomly chosen wait. |
| Steady | Request a near-deadline but subperiod wait as a difficult control. |
| CPU | Release a bounded higher-priority worker on the measured task's core each period. Log actual run time and idle time separately from wall time. |
| Memory | Hold one temporary allocation, touch it, release it and check recovery. Skip on insufficient headroom. Track free heap, minimum free heap, largest contiguous block and allocation result. |
| CPU plus wait | Hold back concurrent contention and blocking for the final test only. |

Keep the watchdog active, bound each worker, and stop on allocation failure, a missed sequence or a reset. A five-minute healthy run may still produce a late cycle. Label each outcome from observed timestamps.

## Evaluation

Use boots 1-3 for fitting, boot 4 for tuning and boots 5-6 once for evaluation. Fit any preprocessing on training data only. Keep profile, requested timing, boot ID and future records out of features. Compare fresh detectors with the frozen 95 ms baseline. Report per-profile episode warnings, missed episodes, median advance time, false alerts per healthy hour, and actual processor and memory costs. Report raw counts too. The planned 30 minutes of clean data is a pilot, insufficient for estimating rare false alarms. The six boots do not establish cross-board generalization.

The schedule contains 37,200 planned cycles at 100 ms each, about 62 minutes before setup, restarts, serial transfers and recovery checks.
