"""Create and verify host-native specialized game archives for private use."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

from clean_studio_linux import extract
from studio_distribution import INDEX, digest, inventory
from kairo_hub_core import sample_files
from kairo_release import platform_of, zip_info


TOOLSETS = {
    'lab': ('Runtime/KairoPlayer/KairoGameLab',),
    'racing': ('Samples/KairoRacingGame/KairoRacingGame',),
    'surface': ('Runtime/KairoPlayer/KairoCraftStream',),
    'caves': ('Runtime/KairoPlayer/KairoCraftCaves',),
    'coop': ('Runtime/KairoPlayer/KairoCoopLab', 'Runtime/KairoPlayer/KairoCoopClient'),
}
MODULES = {
    'lab': ('kairo_lab_workbench.py',),
    'racing': ('kairo_racing_workbench.py', 'kairo_hub_core.py'),
    'surface': ('kairo_survival_workbench.py', 'kairo_hub_core.py'),
    'caves': ('kairo_survival_workbench.py', 'kairo_hub_core.py'),
    'coop': ('kairo_multiplayer_workbench.py', 'kairo_matchmaking.py'),
}

MAX_FILES = 20000
MAX_BYTES = 4 * 1024**3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def copy(source, target, executable=False):
    if not source.is_file() or source.is_symlink():
        raise ValueError(f'Expected a regular input: {source}')
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open('rb') as input_file, target.open('xb') as output_file:
        shutil.copyfileobj(input_file, output_file)
    target.chmod(0o755 if executable else 0o644)


def export(studio, game, key, project, archive, extracted):
    studio_input = Path(studio)
    require(not studio_input.is_symlink(), 'Studio directory must not be linked')
    studio = studio_input.resolve(strict=True)
    archive, extracted = Path(archive).absolute(), Path(extracted).absolute()
    require(game in TOOLSETS and isinstance(key, str) and re.fullmatch(r'[a-z0-9-]{1,48}', key),
            'Invalid specialized game')
    require(archive.suffix == '.zip' and not archive.exists() and not archive.is_symlink(),
            'Choose an unused ZIP destination')
    require(not extracted.exists() and not extracted.is_symlink(), 'Choose an unused extraction destination')
    require(archive != extracted and not archive.is_relative_to(extracted) and not extracted.is_relative_to(archive),
            'Archive and extraction destinations must be separate')
    require(archive.resolve().parent.is_dir() and extracted.resolve().parent.is_dir(),
            'Create both destination parent directories first')
    require(not archive.resolve().is_relative_to(studio) and not extracted.resolve().is_relative_to(studio),
            'Keep exports outside Studio')
    if game == 'coop':
        require(project is None, 'Co-op export does not take a project')
    else:
        require(project is not None, 'Choose a project to export')
        project = Path(project)
        require(not project.is_symlink() and project.is_file(), 'Project must be a regular file')
        project = project.resolve(strict=True)
        require(not project.is_relative_to(studio), 'Export a project outside Studio')
        expected_suffix = {'lab': '.klab', 'racing': '.kproject', 'surface': '.ksurvival',
                           'caves': '.ksurvival'}[game]
        require(project.suffix == expected_suffix, 'Project type does not match specialized game')
        if game in ('surface', 'caves'):
            require(project.name == 'World.ksurvival' and key == game,
                    'Survival export needs its matching World.ksurvival project id')
        if game == 'racing':
            require(project.name == 'Project.kproject', 'Racing project needs Project.kproject')
    require(studio.is_dir() and not studio.is_symlink(), 'Choose an installed Studio directory')
    with tempfile.TemporaryDirectory(prefix='kairo-specialized-', dir=archive.parent) as directory:
        root = Path(directory)
        stage = root / 'bundle'
        stage.mkdir()
        for module in MODULES[game]:
            copy(studio / 'scripts' / module, stage / 'scripts' / module)
        copy(studio / 'scripts/kairo_specialized_launch.py', stage / 'run.py')
        copy(studio / 'LICENSE', stage / 'LICENSE')
        for name in ('KairoNotices', 'ThirdPartySourceNotices'):
            if (studio / name).is_dir() and not (studio / name).is_symlink():
                for file in inventory(studio / name):
                    copy(studio / name / file, stage / name / file)
        targets = set()
        for tool in TOOLSETS[game]:
            relative = Path('build/game-clang') / tool
            if (studio / relative.with_suffix('.exe')).is_file():
                relative = relative.with_suffix('.exe')
            source = studio / relative
            require(source.is_file() and not source.is_symlink() and os.access(source, os.X_OK),
                    'Missing executable specialized host: ' + str(source))
            with source.open('rb') as stream:
                targets.add(platform_of(stream))
            copy(source, stage / relative, executable=True)
        if len(targets) != 1:
            raise ValueError('Mixed native targets in specialized export')
        kind = 'survival' if game in ('surface', 'caves') else game
        project_name = ''
        if game != 'coop':
            project_name = 'project/' + project.name
            if game == 'racing':
                source_root = project.parent
                files = sample_files(source_root)
                require(project in files, 'Racing descriptor is outside the project inventory')
                require(len(files) <= MAX_FILES, 'Racing project has too many files')
                for path in files:
                    require(path.is_file() and not path.is_symlink(), 'Invalid racing project asset: ' + str(path))
                    copy(path, stage / 'project' / path.relative_to(source_root))
            else:
                copy(project, stage / project_name)
                if kind == 'survival':
                    save = project.parent / 'World.ksave'
                    require(save.is_file() and not save.is_symlink(), 'Survival project needs its initialized World.ksave')
                    copy(save, stage / 'project/World.ksave')
        (stage / 'game.json').write_text(json.dumps({
            'schema': 1, 'kind': kind, 'id': key, 'project': project_name, 'target': targets.pop()
        }, sort_keys=True) + '\n', encoding='utf-8')
        (stage / 'README.txt').write_text(
            'Extract this ZIP, then run python3 -B run.py (Python 3.11+).\n'
            'Use --smoke for a native check. Use --save-root to choose persistent survival storage.\n'
            'Native graphics libraries and drivers are host prerequisites. Private use only.\n', encoding='utf-8')
        files = inventory(stage)
        require(0 < len(files) <= MAX_FILES and
                sum(row['bytes'] for row in files.values()) <= MAX_BYTES,
                'Specialized export exceeds file or byte budget')
        (stage / INDEX).write_text(json.dumps(files, sort_keys=True) + '\n', encoding='utf-8')
        candidate = root / 'game.zip'
        with zipfile.ZipFile(candidate, 'x', compression=zipfile.ZIP_DEFLATED) as package:
            for name, row in sorted(inventory(stage).items()):
                with (stage / name).open('rb') as stream, package.open(zip_info(name, row['executable']), 'w') as output:
                    shutil.copyfileobj(stream, output)
        sha = digest(candidate)
        os.link(candidate, archive)
        try:
            extract(candidate, extracted, sha)
        except BaseException:
            if archive.exists() and not archive.is_symlink() and archive.samefile(candidate):
                archive.unlink()
            raise
    return sha


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--studio', type=Path, required=True)
    parser.add_argument('--game', choices=TOOLSETS, required=True)
    parser.add_argument('--key', required=True)
    parser.add_argument('--project', type=Path)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--extracted', type=Path, required=True)
    args = parser.parse_args()
    print(export(args.studio, args.game, args.key, args.project, args.archive, args.extracted))
