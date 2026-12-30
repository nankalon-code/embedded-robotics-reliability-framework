# Embedded Robotics Reliability Framework

## V5 command receiver

[Run a fault test](V5-LIVE.md) with Test-V5.command or replay the [hardware results](v5-session/results.csv) with Replay-V5.command. The output is virtual.

## V4 hardware experiment

Open Live-V4.command for a fresh hardware run or Replay-V4-Live.command for three recorded trials. See [V4 results and controls](V4.md).

## Firmware V3 · Beat the deadline

Can a controller warn you before it misses a 100 ms deadline? Replay the recorded ESP32-S3 telemetry without a board. Choose Python 3.12 and run these commands from the repository root.

```sh
python3 live_v3.py --replay session --demo
python3 live_v3.py --replay session --quiet
```

On the fresh 18-trial recording (1,440 cycles), the frozen tree anticipated 4 of 9 late episodes with 2 false alerts. It warned on every gradual ramp that went late, but missed three sudden stalls and two combined-load episodes. The measured workload is controlled software, with no motors attached.

[Field guide and demo script](ERRF-V3-Field-Guide.pdf) · [Hardware results](session/summary.txt) · [Training method](V3.md) · [Live commands](LIVE.md)

For retraining or a live run, install requirements.txt in a virtual environment. Use `python train_v3.py` for offline training and `python live_v3.py --live` for a board already running V3. Build with `pio run -d firmware`. Check the board profile, 16 MB flash layout and USB configuration before deployment. Predictions are advisory.

## Firmware V2 · ESP32-S3 hardware benchmark

The [V2 study](V2-RESULTS.md) includes 37,200 verified cycles across six boots, a decision tree and three timing baselines. The tree warned on 4 of 14 held-out episodes with 6 false alerts. All four hits were gradual ramps.

Run offline with Python 3.12 after installing requirements.txt in a virtual environment.

```sh
python -m pip install -r requirements.txt
python collect_v2.py measured-v2-complete
python summarize_v2.py measured-v2-complete
python compare_v2.py measured-v2-complete
```

The published manifest omits host timestamps. The boot IDs are random session labels. The 102 original measurement files and their checksums are unchanged. Firmware V2 supports the V1 commands below.

## V1 study

Can recent task timing warn of a new deadline miss? This project records a periodic workload on an ESP32-S3 and replays the measurements through three warning methods. Start with the included traces. No external sensors are needed.

## Run the comparison

Use Python 3.12. In PowerShell activate the environment with `.venv\Scripts\Activate.ps1`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python verify_data.py
python benchmark.py
```

See the [next experiment plan](CAMPAIGN.md) for the proposed six-boot study. Public manifests omit USB identifiers. The [complete results](results.txt) break down the second session by workload.

## Day 3 results

Two sessions on one board yielded 3,000 measured cycles across 30 runs. Both used identical injection schedules. The second session checks repeatability only. The separate 48,000-row simulation was excluded from training and scoring.

| Method | Episodes warned | False alerts | Median lead |
|---|---:|---:|---:|
| Response threshold, 95 ms | 3 of 12 | 0 | 104 ms |
| Exponential moving average, 105 ms | 0 of 12 | 4 | No hits |
| Depth-limited decision tree | 3 of 12 | 32 | 314 ms |

Both successful methods warned on all three ramps. None anticipated abrupt stalls or bursts. The tree warned earlier but repeatedly flagged a healthy 90 ms wait. The moving average retained old delays after recovery. The fixed threshold is the current baseline. This short trial cannot establish a field false-alarm rate.

### Evaluation protocol

- First session (`hardware/`): train a depth-two tree on variants 0 and 1 (10 runs), tune rule cutoffs on variant 2 (5 runs). Cutoffs range from 50 to 105 ms in 5 ms steps. Minimize false alerts first, maximize hits next, then prefer the higher cutoff. The tree uses default class decisions. These operating points differ.
- Second session (`repeat/`): replay all 15 runs separately. This evaluates the same hardware and schedules. A new deployment requires separate evaluation.
- At each on-time completion after two warm-up cycles with three future cycles available, predict a new miss in those next three cycles. Inputs are elapsed response since release, its exponential average (weight 0.5), and change over two cycles. No profile or future schedule enters the model.
- Consecutive late cycles count as one episode. Suppress overlapping three-cycle warnings. An unmatched warning is false. Lead time runs from the warning to the first violated deadline.
- Next experiment: vary onset, ramp slope and healthy near-deadline work. Collect separate boot sessions before testing revised rules. Reserve new sessions for the final evaluation.

## Terminal demo

From this directory with Python 3.9 or later, run the following commands. Simulation needs only the standard library.

```sh
python3 record.py --scenario baseline
python3 record.py --scenario overload
python3 record.py --scenario stall --seed 7 --csv trial7.csv
python3 -m unittest discover -s tests
```

CSV export requires a new filename. The samples folder contains seed 1 results. Each trace represents 100 synthetic cycles at 100 ms intervals. The model queues late cycles on one worker. Heap is a placeholder. Start delay bars scale to each run's peak. Runtime bars cap at 200 ms and the printed numbers show the full value.

| Seed 1 scenario | Injected workload | Missed cycles |
|---|---|---:|
| baseline | 120–180 µs runtime | 0 |
| busy | 70–95 ms runtime | 0 |
| overload | Increasing work during cycles 30–59 | 14 |
| stall | One 350 ms task at cycle 50 | 4 |

These examples test the recorder. They do not establish detector performance or hardware behavior.

## Local builds

```sh
cmake -S . -B build
cmake --build build
ctest --test-dir build
pio run -d firmware
```

The last command requires PlatformIO. The connected S3 reported 16 MB quad flash. The generic DevKitC-1 USB descriptor can still say 8 MB. The configuration overrides that default with a 16 MB flash header and partition map.

## ESP32-S3 hardware measurements

From this folder on the original Mac run `./monitor` to save a fresh 100-cycle baseline under captures/. Use `./monitor --demo` to see a simulation. The launcher uses the local Python environment. For an independent setup install pyserial and run `python3 monitor.py`. Automatic selection expects one Espressif DevKitC USB application port. With multiple boards use --port and specify the board running ERRF.

The primary measured dataset is hardware/timing.csv. Use `python3 device_lab.py hardware` to verify derived CSVs against the 15 saved LAB1 streams. Run `../work/env/bin/python device_lab.py repeat01 --capture` for a new session. Use a fresh destination each time. Profile names refer to controlled blocking times. No external sensors or powered actuators were used. Heap is measured after each cycle. Runtime includes time spent waiting. It is not CPU utilization.

## Day 2 experiments

Run `python3 experiments.py` to audit the Day 1 traces and regenerate the five Day 2 CSVs and terminal summary. Run `python3 -B -m unittest discover -s tests` afterward. All observations are synthetic. Day 2 uses a common background workload for matched comparisons, so its normal runtime differs from the Day 1 smoke test.

- **runs.csv** links each run to its workload and split. Each seed produces five related traces. The 36 training, 12 validation and 12 test seeds stay separate. Workload types occur in every split. This checks new seeds only, not unknown faults.
- **timing.csv** contains microsecond timestamps and durations. Cycle zero releases at time zero. One worker executes queued cycles in order. No modeled memory signal is included.
- **windows.csv** records changes to task service time by cycle, with an exclusive end. Busy windows are healthy controls. Ramp targets increase gradually with noise. Stall and paired bursts replace the runtime for one or several cycles. These are synthetic delays, not measured CPU contention.
- **outcomes.csv** labels each completion strictly later than release plus 100 ms. **episodes.csv** groups consecutive misses. A queue can remain late after injection ends.

For prediction use only observations completed before the warning time. Current-cycle delay plus runtime gives away the current label. Exclude identifiers, split, scenario, injection metadata and future outcomes. Compare gradual ramps and abrupt stalls separately. Random sudden stalls have no designed advance warning. The workload mix is artificial and cannot estimate field failure rates.
