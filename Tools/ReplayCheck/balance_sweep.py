#!/usr/bin/env python3
"""Run the bundled C++23 Cloudbreak scenario at all 20 supported health values."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from outcome import evaluate
from replay_check import compare, Invalid

HERE = Path(__file__).resolve().parent
LAB = HERE.parent / "WebLab"
RUNTIME = HERE.parents[1] / "Runtime/KairoPlayer"


def compile_runner(folder):
    exe = folder / ("kairo-trace.exe" if os.name == "nt" else "kairo-trace")
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++23", "-Wall", "-Wextra",
                    "-Werror", "-Wpedantic", "-O2", "-I" + str(RUNTIME),
                    str(HERE / "native_trace.cpp"), "-o", str(exe)], check=True, timeout=120)
    return exe


def run(exe, health=None):
    args = [exe, LAB / "Cloudbreak.klab"]
    if health is not None:
        args += ["--health", str(health)]
    return subprocess.run(args, stdout=subprocess.PIPE, check=True, timeout=15).stdout


def sweep(exe):
    policy = json.loads((HERE / "fixtures/cloudbreak.json").read_text("utf8"))
    baseline = run(exe)
    if evaluate(io.BytesIO(baseline), policy)["status"] != "passed":
        raise Invalid("reference_failed")
    results = []
    for hp in range(1, 21):
        trial = run(exe, hp)
        diff = compare(io.BytesIO(baseline), io.BytesIO(trial))
        outcome = evaluate(io.BytesIO(trial), policy, details=True)
        results.append({"health": hp, "difference_tick": diff.get("tick"), **outcome})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print all 20 results as JSON")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            rows = sweep(compile_runner(Path(tmp)))
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            print(" HP    First difference    First failed rule")
            for row in rows:
                tick = row["difference_tick"]
                decision = "pass" if row["status"] == "passed" else f"{row['field']} at tick {row['tick']}"
                print(f"{row['health']:3}    {str(tick if tick is not None else 'same'):19} {decision}")
    except (Invalid, OSError, subprocess.SubprocessError, ValueError) as error:
        print(f"Could not qualify sweep ({type(error).__name__}).", file=sys.stderr)
        sys.exit(2)

