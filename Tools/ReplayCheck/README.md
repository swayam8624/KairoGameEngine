# Kairo Replay Check • developer preview

Compare a known run against a candidate build. Report the first *observed* state difference and fail a local build check. The studio controls both files. [Try the interactive example](https://kairo-engine.awakefairy131072.chatgpt.site/#replay-check).

## Test a balance change

From the repository root run `python3 Tools/ReplayCheck/balance_sweep.py` with a C++23 compiler. This recompiles and runs the native tower defense simulation at all 20 supported enemy health values. For Cloudbreak the original strategy passes at 9 HP and loses a life at 10 HP. The command reports the whole experiment. For a single pass/fail CI decision run `outcome.py` with a reviewed policy and one recording. See the [developer guide](../../docs/DEVELOPER_GUIDE.md) for a copyable example.

Each policy has exactly five entries. The scenario and step_hz must match the trace. The samples count includes tick zero. The always object maps fields to exact required values on every tick. The nonempty final object maps fields to exact values at the end. Unknown fields, duplicate keys, type mismatches, malformed data and incorrect lengths invalidate the run. Use the [example policy](fixtures/cloudbreak.json) as a template. Change the policy only after design review.

## Try it in one minute

Run from `Tools/ReplayCheck` with Python 3.10 or later. No third-party Python modules, server or account are needed.

```sh
python3 replay_check.py fixtures/baseline.jsonl fixtures/baseline.jsonl
python3 replay_check.py fixtures/baseline.jsonl fixtures/changed.jsonl --details
```

The second command intentionally exits 1. The scripted defender has fired three shots. At tick 3 the original enemy dies, while the tougher enemy survives. At tick 4 the changed run loses. Enemy health was omitted from this example's observations, so the changed input is visible only through its consequences. See [Godot 4.8 recorder and example](godot/) or [export Kairo defense traces](KLAB.md).

| Exit | Meaning | Handling |
|---|---|---|
| 0 | All recorded values and trace lengths match | Pass this scenario only |
| 1 | State differs or one valid file ends sooner | Review the intended behavior before accepting any baseline update |
| 2 | Input is malformed, unreadable or incompatible | Repair the recording or test configuration |

### Using it in CI

1. Lock the engine, platform, scenario, commands, seed, fixed update rate and state fields. Give each distinct input stream a distinct scenario ID. Keep an approved reference file under review. Repeat the baseline first to check for noise.
2. Run the same commands on your candidate. Reject any recording error. In a private job use `python3 replay_check.py approved.jsonl run.jsonl`. The result omits state names and values by default. Let the process exit code determine the job result. Keep detailed reruns local.
3. Keep a separate assertion for the intended outcome, such as no lost lives. A deliberate rebalance may change a value on tick 1 and cost a life at tick 17. A difference alone is not a bug. The comparator cannot verify that the two builds received the same inputs or that two identical files both completed their runs.
4. Review failures with a designer. Regenerate approved baselines only after explicit review. Avoid committing proprietary recordings to public repositories.

### Version 1 format

UTF-8 JSON Lines. One header followed by at least one sample. Ticks start at 0 with no gaps. Each state has the same 1–256 keys and fixed types across both recordings. Values are booleans or signed 64-bit integers. Scenario IDs and field names match `[A-Za-z_][A-Za-z0-9_.-]{0,63}`. Update rates are integers from 1 through 1,000,000. Maximum 64 MiB per file, 64 KiB per line including its newline and one million samples. Extra keys and duplicates fail validation.

```json
{"format":"kairo.trace.v1","scenario":"gate","step_hz":10}
{"tick":0,"state":{"lives":3,"won":false}}
```

Use owned, local regular files in a private directory. Plaintext traces can expose balance, timing and behavior. Keep secrets, personal data and player identifiers out. The scripts make no network calls of their own. Logs, remote job runners, downloads and backups follow your system policies. No sandbox or encryption is included. Review game scripts before running them. Use synthetic material in public issues.

The comparator checks selected values, independently for each scenario. It does not capture arbitrary input automatically, force determinism, interpret engine memory, prove causality, or compare GPU output. The Godot sample is a scripted simulation, not a shipped game integration. The browser and Node exporter share the Kairo JavaScript simulation. Unity and Unreal adapters are outside this preview.

Run `python3 -m unittest discover -s Tools/ReplayCheck` from the repository root with Node 20+, Python 3.10+ and a C++23 compiler. The packaging test runs when the full Web Lab builder is present. See the [MIT license](../../LICENSE).
