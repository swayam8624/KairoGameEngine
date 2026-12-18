# Gate replay check

This Godot 4.8 headless example runs a tiny gate defense scenario. The player fires on ticks 1–4. Baseline enemies have 3 HP and changed enemies have 5 HP. An enemy alive at tick 4 defeats the player. The observable state tracks shots, kills, lives and outcome. Enemy HP is intentionally excluded so the first recorded difference appears when the baseline kill occurs.

Use two new file paths in a private directory. From this directory, run

```sh
godot --headless --path . --script res://gate.gd -- /tmp/gate-baseline.jsonl baseline
godot --headless --path . --script res://gate.gd -- /tmp/gate-changed.jsonl changed
```

The baseline wins at tick 3. The changed scenario loses at tick 4. The first shared tick with different state is 3.

## Integrating into a game

Copy `recorder.gd` into the project. Instantiate its script with `preload`, call `begin` with a writable output path, scenario ID and simulation frequency, and check the returned Error. Record the initial authoritative state at tick 0, then call `record` once after each fixed simulation update. Check each returned Error and discard incomplete traces. Call `close` on completion or cancellation. For a running game, hook the authoritative simulation tick rather than the render loop. The recorder assigns contiguous tick numbers and writes a header followed by one JSON object per line.

Use stable entity ordering and integer units for positions or health where practical. Keep the same state keys on every tick and use only integers and booleans. Drive both builds with the same recorded commands, seed and initial conditions. Fixed physics ticks alone do not guarantee cross-platform determinism. Compare traces from the same engine and platform configuration first. Store inputs and build identifiers alongside traces for reproduction.
