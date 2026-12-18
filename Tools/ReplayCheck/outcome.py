#!/usr/bin/env python3
"""Check a local replay against an approved outcome, even when other fields change."""
import argparse
import json
from pathlib import Path
import stat
import sys

from replay_check import FILE_LIMIT, MAX_TICKS, Invalid, require, states, unique


def evaluate(stream, policy, details=False):
    """Validate even after a failed assertion. Never print trace content by default."""
    require(type(policy) is dict and policy.keys() == {
        "scenario", "step_hz", "samples", "always", "final"}, "invalid_policy")
    require(type(policy["step_hz"]) is int and type(policy["samples"]) is int
            and 1 <= policy["samples"] <= MAX_TICKS, "invalid_policy")
    always, final = policy["always"], policy["final"]
    require(type(always) is dict and type(final) is dict and final, "invalid_policy")
    iterator = states(stream)
    header = next(iterator)
    require(all(header[k] == policy[k] for k in ("scenario", "step_hz")), "wrong_scenario_or_rate")
    first = None
    for tick, state in enumerate(iterator):
        if tick == 0:
            for checks in (always, final):
                for key, value in checks.items():
                    require(key in state and type(state[key]) is type(value), "invalid_policy_field")
        if first is None:
            for key in sorted(always):
                if state[key] != always[key]:
                    first = (tick, "always", key)
                    break
    # The expected length comes from a reviewed policy, not the candidate file.
    require(tick + 1 == policy["samples"], "wrong_sample_count")
    if first is None:
        for key in sorted(final):
            if state[key] != final[key]:
                first = (tick, "final", key)
                break
    if first is None:
        return dict(status="passed", samples=tick + 1)
    when, rule, field = first
    result = dict(status="failed", rule=rule, tick=when)
    if details:
        result["field"] = field
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--details", action="store_true", help="Reveal the first failed field name")
    args = parser.parse_args()
    try:
        for path, limit in ((args.policy, 65536), (args.trace, FILE_LIMIT)):
            meta = path.lstat()
            require(stat.S_ISREG(meta.st_mode) and meta.st_size <= limit, "invalid_input")
        with args.policy.open("rb") as file:
            raw = file.read(65537)
        require(len(raw) <= 65536, "policy_size")
        policy = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        with args.trace.open("rb") as file:
            report = evaluate(file, policy, args.details)
    except Invalid as exc:
        report = dict(status="invalid", reason=str(exc))
    except (OSError, ValueError, RecursionError, OverflowError):
        report = dict(status="invalid", reason="unreadable_or_malformed")
    print(json.dumps(report, sort_keys=True))
    return {"passed": 0, "failed": 1, "invalid": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())

