#!/usr/bin/env python3
"""Build one offline editor or one playable HTML file from a native .klab project."""
import argparse
import base64
import hashlib
import re
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from kairo_lab_workbench import TEMPLATES, read  # noqa: E402


def compile_probe(directory):
    probe = Path(directory) / ('kairo-lab-check.exe' if os.name == 'nt' else 'kairo-lab-check')
    subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++23', '-Wall', '-Wextra',
                    '-Werror', '-Wpedantic', '-O2', '-I' + str(ROOT / 'Runtime/KairoPlayer'),
                    str(HERE / 'probe.cpp'), '-o', str(probe)], check=True)
    return probe


def bundle(data):
    """Only base64 can reach a script data slot, including user-authored dialogue."""
    source = (HERE / 'index.html').read_text('utf-8')
    for slot, name in [('STYLE','style.css'), ('RUNTIME','runtime.js'), ('ART','scene.js'), ('APP','app.js')]:
        source = source.replace('/*@' + slot + '*/', (HERE / name).read_text('utf-8'))
    # Trust only the three immutable runtime scripts. The payload is inert data.
    scripts = re.findall(r'<script>(.*?)</script>', source, re.S)
    if len(scripts) != 3:
        raise ValueError('Unexpected script layout')
    hashes = [base64.b64encode(hashlib.sha256(s.encode('utf-8')).digest()).decode('ascii')
              for s in scripts]
    source = source.replace('@HASHES@', ' '.join("'sha256-" + h + "'" for h in hashes))
    notice = (ROOT / 'LICENSE').read_text('utf-8')
    source = source.replace('<!--@LICENSE-->', '<!--\n' + notice + '\n-->')
    # Export only build-time assets. Runtime DOM can contain browser extensions,
    # site-specific scripts or editing state that never belongs in a game.
    if not data['player']:
        data = dict(data,template=base64.b64encode(source.encode('utf-8')).decode('ascii'))
    payload = base64.b64encode(json.dumps(data,ensure_ascii=True).encode('ascii')).decode('ascii')
    return source.replace('@PAYLOAD@', payload).encode('utf-8')


def build(output, project=None):
    with tempfile.TemporaryDirectory() as tmp:
        probe = compile_probe(tmp)
        demos = {k:v[1] for k,v in TEMPLATES.items()}
        demos = {"cloudbreak":(HERE / "Cloudbreak.klab").read_text("ascii"), **demos}
        if project:
            demos = {'custom':read(project).decode('ascii')}
        # Freeze the bytes used for both verifiers and packaging. Never reread
        # the user's file after validation, even if it changes on disk.
        candidate = Path(tmp) / 'Project.klab'
        for document in demos.values():
            candidate.write_bytes(document.encode('ascii'))
            subprocess.run([str(probe),str(candidate)],check=True,timeout=15)
            subprocess.run(['node','-e','require("./runtime.js").qualify(require("fs").readFileSync(0,"ascii"))'],
                           cwd=HERE,input=document.encode('ascii'),check=True,timeout=15)
        content = bundle({'player':bool(project),'projects':demos})
        with output.open('xb') as dest:
            dest.write(content)
        print(f'Built {output.name} ({len(content)} bytes)')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path,help='New HTML path. Existing files are preserved.')
    parser.add_argument('--project',type=Path,help='Optional native .klab file for player mode')
    args=parser.parse_args()
    build(args.output,args.project)
