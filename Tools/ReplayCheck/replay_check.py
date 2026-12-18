#!/usr/bin/env python3
"""Compare two local Kairo v1 JSONL traces. Exit 0 equal, 1 different, 2 invalid."""
import argparse
from contextlib import ExitStack
from itertools import zip_longest
import json
import os
import re
import stat
import sys

LINE_LIMIT = 65536
FILE_LIMIT = 64 * 1024 * 1024
MAX_TICKS = 1000000
NAME = re.compile(r"[a-zA-Z_][a-zA-Z0-9_.-]{0,63}")


class Invalid(Exception):
    """Only static messages are safe to put into CI logs."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate_key")
    return obj


def rows(stream):
    total = 0
    while True:
        raw = stream.readline(LINE_LIMIT + 1)
        if not raw:
            return
        total += len(raw)
        require(len(raw) <= LINE_LIMIT and total <= FILE_LIMIT, "size_limit")
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        require(type(obj) is dict, "expected_object")
        yield obj


def states(stream):
    it = rows(stream)
    header = next(it, {})
    require(header.keys() == {"format", "scenario", "step_hz"}
            and header["format"] == "kairo.trace.v1"
            and isinstance(header["scenario"], str) and NAME.fullmatch(header["scenario"])
            and type(header["step_hz"]) is int and 1 <= header["step_hz"] <= 1000000,
            "invalid_header")
    yield header
    schema = None
    for tick, row in enumerate(it):
        require(tick < MAX_TICKS and row.keys() == {"tick", "state"}
                and type(row["tick"]) is int and row["tick"] == tick, "invalid_tick")
        state = row["state"]
        require(type(state) is dict and 1 <= len(state) <= 256, "invalid_state")
        for key, value in state.items():
            require(NAME.fullmatch(key) and (type(value) is bool
                    or type(value) is int and -(2**63) <= value < 2**63), "invalid_field")
        current = {k: type(v) for k, v in state.items()}
        if schema is None:
            schema = current
        require(schema == current, "schema_changed")
        yield state
    require(schema is not None, "empty_trace")


def compare(left, right, details=False):
    a, b = states(left), states(right)
    require(next(a) == next(b), "different_scenarios_or_rates")
    first = None
    # Exhaust both iterators. Corruption after a real difference invalidates the result.
    for tick, (old, new) in enumerate(zip_longest(a, b)):
        if first is not None:
            continue
        if old is None or new is None:
            first = dict(status="changed", tick=tick, reason="different_length")
            continue
        if tick == 0:
            require(old.keys() == new.keys() and all(type(old[k]) is type(new[k]) for k in old),
                    "different_schemas")
        if old != new:
            changed = sorted(k for k in old if old[k] != new[k])
            first = dict(status="changed", tick=tick, reason="state", field_count=len(changed))
            if details:
                first["fields"] = {k: [old[k], new[k]] for k in changed}
    return first or dict(status="equal", samples=tick + 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--details", action="store_true", help="Reveal changed fields and values locally")
    args = parser.parse_args(argv)
    try:
        with ExitStack() as stack:
            streams = []
            for path in (args.baseline, args.candidate):
                require(stat.S_ISREG(os.stat(path).st_mode), "regular_file_required")
                stream = stack.enter_context(open(path, "rb"))
                info = os.fstat(stream.fileno())
                require(stat.S_ISREG(info.st_mode) and info.st_size <= FILE_LIMIT, "invalid_file")
                streams.append(stream)
            result = compare(*streams, details=args.details)
    except Invalid as exc:
        result = dict(status="invalid", reason=str(exc))
    except (OSError, ValueError, RecursionError, OverflowError):
        result = dict(status="invalid", reason="unreadable_or_malformed")
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return {"equal": 0, "changed": 1, "invalid": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
