# Exporting KairoLab defense traces

With Node.js installed, run from this directory:

```sh
node klab_trace.js ../WebLab/Cloudbreak.klab /tmp/cloudbreak.jsonl
```

The exporter uses the WebLab parser and simulation. It records initial state at tick 0 and one snapshot after each replay tick. Orders between ticks appear in the next snapshot. The trace uses the conventional 10 ticks per second; the simulation itself advances by discrete ticks. A losing or incomplete replay can be exported for diagnosis. Malformed files fail the command before output is written. Rejected in-game orders are treated as no-ops, allowing a changed balance to make an upgrade unaffordable.

The scalar fields summarize the defense state. Equal summaries can hide differences in individual enemy positions or tower placement. Add stable, consistently keyed entity fields if those differences matter to your comparison.
