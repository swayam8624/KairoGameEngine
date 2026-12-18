#!/usr/bin/env python3
"""Create a reproducible offline developer preview from a fixed list of sources."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools/WebLab"))
from build import build  # noqa: E402

# Do not walk the working directory. Local projects, captures, invitations and
# customer fixtures must never be picked up simply because they live nearby.
MEMBERS = {
    "": "LICENSE scripts/kairo_lab_workbench.py docs/DEVELOPER_GUIDE.md",
    "Tools/WebLab": "Cloudbreak.klab FORMAT.md README.md app.js build.py index.html probe.cpp "
                    "runtime.js scene.js style.css tests/parity.js",
    "Runtime/KairoPlayer": "RuntimeLabProject.hpp RuntimeQuestDialogue.hpp RuntimeStrategy.hpp "
                           "RuntimeTowerDefense.hpp",
    "Tools/ReplayCheck": "KLAB.md README.md balance_sweep.py klab_trace.js native_trace.cpp "
                         "outcome.py package_preview.py replay_check.py test_replay_check.py "
                         "test_outcome.py fixtures/baseline.jsonl fixtures/changed.jsonl "
                         "fixtures/cloudbreak.json godot/README.md godot/gate.gd godot/recorder.gd "
                         "godot/project.godot",
}


def package(output):
    blobs = {}
    for directory, names in MEMBERS.items():
        for entry in names.split():
            path = ROOT / directory / entry
            if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError("Expected regular preview source")
            blobs[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        editor = Path(tmp) / "Kairo-Web-Lab.html"
        build(editor)
        blobs[editor.name] = editor.read_bytes()
    blobs["START-HERE.md"] = (
        "# Kairo developer preview 0.2\n\nOpen Kairo-Web-Lab.html locally and select Replay Check. "
        "Use the comparison slider to try health 9, then 10. "
        "Read [the developer guide](docs/DEVELOPER_GUIDE.md) for setup and automation. "
        "This archive contains the offline editor, GameLab simulation headers, source, tests and examples. "
        "The full Studio workspace is separate. Use only trusted code and data. "
        "SHA256SUMS helps detect corruption and is not a publisher signature.\n"
    ).encode()
    blobs["SHA256SUMS"] = "".join(
        hashlib.sha256(data).hexdigest() + "  " + path + "\n"
        for path, data in sorted(blobs.items())).encode()
    with ZipFile(output, "x") as archive:
        for path, data in sorted(blobs.items()):
            info = ZipInfo("Kairo-Preview/" + path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .zip output path")
    package(parser.parse_args().output)

