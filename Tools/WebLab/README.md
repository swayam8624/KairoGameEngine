# Kairo Web Lab

[Open the public preview](https://kairo-engine.awakefairy131072.chatgpt.site/) to edit tower defense, resource gathering and branching fiction projects. The browser uses the native KairoGameLab `.klab` format. It runs a JavaScript simulation and a Canvas renderer. The desktop renderer, full Studio editor and arbitrary `.kproject` scenes remain separate.

[Read the complete project grammar and three working starters](FORMAT.md).

## Break a winning strategy

1. Open **Cloudbreak Pass**. Choose **Replay**, press play and watch the towers clear three waves. Scrub to any earlier step and select **Take over here** to try another strategy.
2. Choose **Edit** and change wave 1 health from 3 to 20. The original solution loses its first life at tick 17. This tells you exactly where that strategy stops working.
3. Undo the change, or finish a perfect playtest and select **Use this run**. A single working solution establishes that one route exists. Difficulty, alternative routes and balance still need human testing.
4. **Export** a self-contained HTML player or the editable `.klab` file. **Privacy** explains exports and local storage. New exports are files only. Legacy project URLs still contain the whole document. The editor tries to clear the fragment on opening one, but existing copies remain readable. Keep a file copy before closing the tab. The editor has no cloud saves.

Choose a different game from the title menu. In strategy, select a worker and a deposit, then move the other worker if it blocks the route. In fiction, use the numbered choices to complete objectives. The Source button accepts the native document language for larger edits. Only exportable projects can be opened as files. An edited draft can be playtested before it has a valid replay.

## Replay Check

[Compare two Cloudbreak runs](https://kairo-engine.awakefairy131072.chatgpt.site/#replay-check) from the footer. Save the two JSONL files separately, or export the current defense replay even if it loses. Use [the local comparison tool](../ReplayCheck/) for automation. The slider always uses the built-in example. Trace files contain gameplay state in plain text. Keep them private.

## Build and check

Run these commands from the KairoGameEngine root with a C++23 compiler, Python 3 and Node 20 or newer. No graphics SDK or sibling checkout is needed. Use new output paths. The builder preserves existing files.

```sh
node Tools/WebLab/tests/parity.js
python3 Tools/WebLab/build.py kairo.html
python3 Tools/WebLab/build.py game.html --project Tools/WebLab/Cloudbreak.klab
```

The builder compiles `probe.cpp`, runs the native loader and replay, then verifies the same frozen bytes with the JavaScript adapter. The site packages all assets inline. The browser export uses a clean embedded player template and base64 data, so untrusted dialogue stays out of HTML and scripts. The running website checks exports in JavaScript. Run the CLI for independent C++ confirmation.

If you have the full native host, open the same file with a backend available on your machine.

```sh
./build/game-clang/Runtime/KairoPlayer/KairoGameLab --project Tools/WebLab/Cloudbreak.klab --renderer vulkan
```

## Test boundary

The parity test compares visible state after each order and tick with the existing C++ simulation. It also checks invalid paths, missing objectives, malformed numbers and replay limits. It does not compare frames or guarantee equivalence on all possible inputs. The web adapter accepts printable ASCII text, decimal counts, maps up to 20 by 16 and documents up to 16 KiB. The native parser now rejects explicit signs on unsigned fields, including negative values that previously wrapped. Use plain decimal numerals for compatibility.

The project and original sample art follow the [repository license](../../LICENSE). For a studio pilot, [start a public discussion](https://github.com/swayam8624/KairoGameEngine/issues/new?title=Studio%20pilot%20inquiry) with the kind of test you need and your existing tools. Keep unreleased assets and private builds out of public issues.
