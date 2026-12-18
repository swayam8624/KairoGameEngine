# Kairo developer guide · preview 0.2

[Try Replay Check](https://kairo-engine.awakefairy131072.chatgpt.site/#replay-check) · [Project grammar](../Tools/WebLab/FORMAT.md) · [Trace contract](../Tools/ReplayCheck/README.md) · [Godot example](../Tools/ReplayCheck/godot/README.md)

## Choose your starting point

| Goal | Start here | What you get |
|---|---|---|
| Make a level in the browser | Web Lab or the packaged Kairo-Web-Lab.html | Six examples, three .klab game types, a winning solution and standalone HTML export |
| Check a gameplay change | Tools/ReplayCheck | Native C++23 defense simulation, a balance sweep, local outcome tests and exact trace comparison |
| Connect another game | Godot example | A headless Godot 4.8 demonstration and a recorder for your own scripted runs |
| Build a full scene | Studio source workspace | Hub, Editor, Player and 33 starters in several formats on this candidate branch |

The small offline ZIP includes the first three paths. Studio needs a full checkout of the integrated branch. A .klab contains a map or story and orders. A .kproject describes a native scene project. A .jsonl trace is observed state. These files have different readers.

## First experiment in a browser

1. Open Replay Check from the footer. The slider always operates on Cloudbreak Pass using fixed tower orders. At health 3, all samples match. Set health to 9 and then 10. At 9, health changes on tick 1 and all lives survive. At 10, the first life is lost on tick 20.
2. Close the dialog and open **Edit** on Cloudbreak Pass. Change the first wave health to 10. Confirm the replay warning. The current project trace and the built-in slider trial have separate save buttons.
3. Undo, play or take over from Replay. When you have a perfect win, use **Use this run**. Export a project for editing and an HTML file to play independently. Reopen the project before closing the original tab.
4. For a story, choose Midnight Signal. Change a line, replay the choices, export and reopen. Consult the [complete format reference](../Tools/WebLab/FORMAT.md) for working examples.

The editor keeps changes in tab memory. Projects have no cloud save. Exports include game content and recorded solutions. Protect the Downloads directory, especially when a sync client watches it.

## Native balance sweep

Run the examples below from the source or extracted archive root. Use Python 3.10+, Node 20+ and a C++23 compiler with GCC-compatible options. These commands were tested on Linux. Set CXX to the compiler executable if c++ is unavailable. The sweep itself needs Python and C++ only.

```sh
python3 Tools/ReplayCheck/balance_sweep.py
python3 Tools/ReplayCheck/balance_sweep.py --json
```

The runner compiles in a temporary directory. The native loader first validates the authored winning replay. Each trial overrides only wave-one health in memory and starts a fresh world. The original map, tower orders and subsequent waves stay fixed. The driver tries every integer from 1 through 20. It makes no monotonicity assumption.

| Health | First recorded difference | First outcome failure |
|---|---|---|
| 3 | None | None |
| 1–2 and 4–9 | Tick 1 | None |
| 10 | Tick 1 | Life lost at tick 20 |
| 11–20 | Tick 1 | Life lost at tick 17 |

This is one strategy on one map. A designer might find a different winning strategy. The sweep exits successfully if it completed, even when trials failed. Gate a build with the following command instead.

## Make the result enforceable in CI

Use a fresh private working directory for output. These POSIX examples create a temporary directory and stop on compilation or simulation errors. Use a reviewed .klab and policy. Print only the default summary in shared logs.

```sh
set -eu
work=$(mktemp -d)
c++ -std=c++23 -O2 -IRuntime/KairoPlayer Tools/ReplayCheck/native_trace.cpp -o "$work/kairo-trace"
"$work/kairo-trace" Tools/WebLab/Cloudbreak.klab --health 9 > "$work/trial.jsonl"
python3 Tools/ReplayCheck/outcome.py Tools/ReplayCheck/fixtures/cloudbreak.json "$work/trial.jsonl"
```

Repeat with health 10 and a fresh output. Exit 1 is expected. The policy requires a defense run at a nominal 10 Hz with 211 samples, including initial tick 0. Every sample must retain three lives and zero rejected orders. The final sample must show an ended win and 27 defeats. Choose sample count and fields for each distinct test. A truncated recording is invalid even if its final state resembles a win.

Use `replay_check.py` when the goal is equality between two recordings. Use `outcome.py` when a change is acceptable if named rules still hold. Both tools use exit 0 for success, 1 for observed failure and 2 for invalid data or arguments. The optional `--details` exposes fields locally. The comparator can also expose values. Always check the recorder process exit code before processing files.

## How the engine runs the example

The native loader in RuntimeLabProject.hpp reads a bounded document and qualifies the original commands. RuntimeTowerDefense.hpp owns wave timing, targeting, movement and rewards. Each expanded tick produces one state sample after simulation. Commands between ticks are visible at the next snapshot. A rejected command increments a counter. A command after the final tick is outside the trace, so end custom trials with a tick. The simulation is discrete. The file rate is metadata rather than a wall-clock measurement.

Web Lab uses a separate JavaScript implementation. The parity suite compares both implementations after orders and ticks. The sweep tests compare all exposed state fields across all twenty health settings. Neither test establishes equivalence of every possible game, frame or GPU.

For an external game, capture only approved scalar fields on authoritative updates. Pin the scenario, RNG, command stream and environment. Repeat the reference run to detect noise. The [Godot recorder](../Tools/ReplayCheck/godot/README.md) demonstrates this workflow. It does not capture arbitrary user input or force deterministic physics.

## Run the suite and make an offline copy

```sh
python3 -m unittest discover -s Tools/ReplayCheck
node Tools/WebLab/tests/parity.js
python3 Tools/ReplayCheck/package_preview.py Kairo-Preview.zip
```

Use a new output filename. The packager uses an explicit list of source files. After extraction run `sha256sum -c SHA256SUMS` from the extracted root on Linux. Verify the source independently before executing it. Rebuild with the same toolchain to compare bytes. CI publishes the preview ZIP separately from desktop artifacts.

## Full native Studio

Use a fresh directory with room for sibling repositories. The ordinary workspace follows workspace.lock. Existing sibling checkouts are preserved. See the [integrated source branch](https://github.com/swayam8624/KairoGameEngine/tree/preview/studio-replay-02) and [desktop qualification guide](https://github.com/swayam8624/KairoGameEngine/blob/preview/studio-replay-02/docs/STUDIO_RELEASE_CANDIDATE_GUIDE.md) for host dependencies, platform-specific launchers and export limits.

```sh
git clone --branch preview/studio-replay-02 https://github.com/swayam8624/KairoGameEngine.git
cd KairoGameEngine
bash scripts/bootstrap_workspace.sh
bash scripts/build_and_test.sh --verify-lock
./build/game-clang/components/KairoEditor/KairoEditorApp --project ../KairoEditor/examples/StarterProject/Project.kproject
```

These are source build steps for a configured game-clang host. Windows uses the MSVC workflow. For a qualified developer package, extract the matching Studio archive, launch the Hub and create Signal Vault outside the installation. Edit the project, validate, play, package to a new path and test on a different machine. Keep saves outside the installation. Use the specialized workbenches for racing, survival, GameLab and co-op.

## Troubleshooting and privacy

| Symptom | First action |
|---|---|
| The native runner rejects a losing file | Start with a verified win and supply the health override to the runner. A losing trial is valid diagnostic output. |
| Different schema or rate | Check the exact field names, integer versus Boolean types, scenario and update frequency. Never pad a missing recording. |
| Output exists | Choose a new destination. Keep previously accepted baselines until reviewed. |
| Compiler, Tk or GLFW missing | Check the host toolchain and native prerequisites. The offline HTML editor needs none of those dependencies. |
| A CI result is noisy | Run identical inputs twice, check the seed and timing, and remove unstable counters only after review. |

Use synthetic content in public issues. Trace files are plaintext. CI artifacts, remote jobs, backups and hosting logs follow their provider policies. Keep private invitations, credentials and source off public channels. Treat the desktop distribution as unsigned developer software until signing, third-party clearance and clean physical hardware checks are recorded. Physical LAN play requires separate testing on two trusted machines.

