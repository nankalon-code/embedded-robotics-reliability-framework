# ESP32-S3 V2 hardware study

**The decision tree warned on all four gradual ramp episodes in the test set. It missed all ten abrupt or combined episodes.** Use this as an offline early-warning experiment. Maintain independent deadline checks for every completion.

## What was measured

One ESP32-S3, six software restarts, 102 runs, 37,200 measured cycles at a 100 ms period. Boots 1 and 2 came from the verified checkpoint. Boot 3 was repeated from its beginning. The interrupted session, initial smoke test, V1 traces and simulated data do not enter this analysis. Boot IDs differ across all six groups. All runs use controlled software work, with no motor or physical sensor measurements.

| Split | Boots | Runs | Cycles | Late cycles | Episodes |
|---|---|---:|---:|---:|---:|
| Training | 1–3 | 48 | 18,000 | 47 | 16 |
| Validation | 4 | 16 | 6,000 | 21 | 6 |
| Test | 5–6 | 38 | 13,200 | 138 | 14 |
| Total | 6 boots | 102 | 37,200 | 206 | 36 |

A late cycle finishes strictly more than 100,000 microseconds after its scheduled release. An episode groups consecutive late cycles within a trial. Backlog can make a scheduled release earlier than the previous finish. The verifier checks actual starts for overlap and checks the release ordering across separate trials. This distinction fixed an initial export error without changing any captured data.

## Test results

| Method | Warned / 14 | False alerts | Median lead on hits |
|---|---:|---:|---:|
| Frozen 95 ms threshold | 2 | 12 | 102.02 ms |
| Validation-selected 105 ms threshold | 0 | 0 | No hits |
| Exponential moving average at 105 ms | 0 | 7 | No hits |
| Depth-two decision tree | 4 | 6 | 107.52 ms |

The tree learned to warn when response time exceeded about 88.48 ms and had risen more than 3.5 ms in two cycles. It issued 10 alerts, four of which matched an episode. Its recall was 4/14 (28.6%) and precision 4/10 (40%). With only 14 held-out episodes, results depend strongly on the workload mix. The 10 minutes of held-out clean baseline had no false alerts for any method. This is too short to estimate a rare false-alarm rate.

A decision uses only an on-time completion after two warm-up cycles and requires three subsequent cycles in the same run for scoring. The horizon is the next three cycles. A warning suppresses overlapping warning windows. Lead time runs from the warning to the first missed deadline. The firmware streams observations. Model training and predictions here are offline on the host.

The tree trained on 17,713 eligible windows, only 48 of which were positive. Inputs were response time, its exponential moving average (weight 0.5), and its change over two cycles. The rule search minimized validation false alerts, then maximized hits and broke ties toward higher cutoffs. This selected a fixed cutoff above 100 ms, effectively disabling that rule. The moving average can remain high after a late job. The 95 ms reference remained fixed. No test data was used to retune these results.

## Hardware findings

- All 18,000 clean cycles met their deadlines. CPU-only, steady-wait and memory runs had no misses.
- The stall profile produced 39 misses across 18 episodes. Ramps produced 61 across 14 episodes.
- Combined CPU and wait trials were reserved for testing. Four of six trials produced an episode, for 106 late cycles. One trial reached 489.985 ms response time. The competing worker runs on the same core at higher priority and delays the measured task before its wait. This controlled pattern is not a measurement of ordinary robot traffic.
- All 18 memory trials returned to their initial free heap by the last sample. Peak requested allocation was 32 KiB. The smallest observed largest free block was 286,708 bytes. These short runs cannot establish long-term leak freedom.
- Tick shares sample the controller core only. Short tasks can fall between ticks. A 100% idle sample share is not proof that the processor performed no work. The elapsed competitor time includes possible interruptions.

Next, compare alarms with a minimum validation recall requirement, keep a separate reactive deadline monitor for abrupt events and evaluate against new sessions. Reusing these two test boots for model selection would compromise the holdout.

## Reproduce locally

From the project directory with Python 3.12 and requirements.txt installed, no USB device is needed.

```sh
python -m unittest discover -s tests
python collect_v2.py measured-v2-complete
python summarize_v2.py measured-v2-complete
python compare_v2.py measured-v2-complete
```

The manifest lists boot IDs, reset reasons and raw file hashes. Each numbered text file contains original serial records. timing.csv combines measurements with derived fields. runs.csv summarizes trials. scores.csv breaks down the comparison by profile. model.json contains the decision rules. The comparison verifies every timing row against raw data and replays the exported rules against scikit-learn. Run the summary and comparison scripts in a writable copy because they regenerate derived outputs.
