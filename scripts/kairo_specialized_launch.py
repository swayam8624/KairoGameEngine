"""Launch a specialized game from its private, host-native archive."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


INDEX = 'studio-inventory.json'
MAX_INDEX = 32 * 1024**2
MAX_FILES = 20000
MAX_BYTES = 4 * 1024**3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verified_bundle(root):
    root = Path(root).resolve(strict=True)
    index_path = root / INDEX
    require(not index_path.is_symlink() and index_path.is_file() and index_path.stat().st_size <= MAX_INDEX,
            'Missing or invalid specialized inventory')
    inventory = json.loads(index_path.read_bytes())
    require(isinstance(inventory, dict) and 0 < len(inventory) <= MAX_FILES, 'Invalid specialized inventory')
    total = 0
    for name, row in inventory.items():
        require(isinstance(name, str) and name.isascii() and len(name) <= 1024
                and all(part not in ('', '.', '..') and not part.endswith((' ', '.'))
                        and all(32 <= ord(char) < 127 and char not in '\\:<>"|?*' for char in part)
                        for part in name.split('/')),
                'Unsafe specialized inventory path')
        path = root / name
        require(path.resolve().is_relative_to(root) and not path.is_symlink() and path.is_file(),
                'Missing or linked specialized file: ' + name)
        require(isinstance(row, dict) and type(row.get('bytes')) is int and row['bytes'] >= 0
                and isinstance(row.get('sha256'), str) and re.fullmatch(r'[0-9a-f]{64}', row['sha256'])
                and type(row.get('executable')) is bool, 'Invalid inventory row: ' + name)
        total += row['bytes']
        require(total <= MAX_BYTES and path.stat().st_size == row['bytes'], 'Specialized file size mismatch: ' + name)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest == row['sha256'], 'Specialized file hash mismatch: ' + name)
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p.name != INDEX}
    require(actual == set(inventory), 'Specialized bundle differs from its inventory')
    return inventory


def read_manifest(root, inventory):
    name = 'game.json'
    require(name in inventory, 'Missing specialized game descriptor')
    manifest = json.loads((root / name).read_text(encoding='utf-8'))
    require(isinstance(manifest, dict) and set(manifest) == {'schema', 'kind', 'id', 'project', 'target'}
            and type(manifest['schema']) is int and manifest['schema'] == 1,
            'Invalid specialized game descriptor')
    require(manifest['kind'] in ('lab', 'racing', 'survival', 'coop'), 'Unknown specialized game type')
    require(isinstance(manifest['id'], str) and re.fullmatch(r'[a-z0-9-]{1,48}', manifest['id']),
            'Invalid specialized game id')
    require(isinstance(manifest['target'], str) and manifest['target'], 'Invalid specialized target')
    project = manifest['project']
    if manifest['kind'] == 'coop':
        require(project == '', 'Co-op descriptor must not contain a project')
    else:
        require(isinstance(project, str) and project.startswith('project/')
                and '/' not in project[len('project/'):]
                and project in inventory, 'Invalid specialized project path')
        suffix = {'lab': '.klab', 'racing': '.kproject', 'survival': '.ksurvival'}[manifest['kind']]
        require(project.lower().endswith(suffix), 'Specialized project type does not match its game')
        if manifest['kind'] == 'racing':
            require(project == 'project/Project.kproject', 'Invalid racing project descriptor')
        if manifest['kind'] == 'survival':
            require(project == 'project/World.ksurvival' and 'project/World.ksave' in inventory,
                    'Invalid survival project checkpoint')
    if manifest['kind'] == 'survival':
        require(manifest['id'] in ('surface', 'caves'), 'Invalid survival game id')
        binary_names = ('KairoCraftStream',) if manifest['id'] == 'surface' else ('KairoCraftCaves',)
    else:
        binary_names = {
            'lab': ('KairoGameLab',), 'racing': ('KairoRacingGame',),
            'coop': ('KairoCoopLab', 'KairoCoopClient'),
        }[manifest['kind']]
    for binary in binary_names:
        candidates = [f'build/game-clang/Runtime/KairoPlayer/{binary}',
                      f'build/game-clang/Runtime/KairoPlayer/{binary}.exe',
                      f'build/game-clang/Samples/KairoRacingGame/{binary}',
                      f'build/game-clang/Samples/KairoRacingGame/{binary}.exe']
        require(any(candidate in inventory and inventory[candidate]['executable'] for candidate in candidates),
                'Missing executable host: ' + binary)
    return manifest


def initialize_save(source_project, source_save, destination):
    """Create a new save directory atomically; never repair partial/user data."""
    require(not source_project.is_symlink() and source_project.is_file()
            and not source_save.is_symlink() and source_save.is_file(),
            'Packaged survival project or checkpoint is invalid')
    require(destination.parent.is_dir() and not destination.parent.is_symlink(),
            'Specialized save parent is not a regular directory')
    if destination.exists() or destination.is_symlink():
        require(not destination.is_symlink() and destination.is_dir(), 'Specialized save path is not a directory')
        project = destination / source_project.name
        save = destination / 'World.ksave'
        require(not project.is_symlink() and project.is_file() and not save.is_symlink() and save.is_file(),
                'Existing specialized save is incomplete')
        return project
    temporary = Path(tempfile.mkdtemp(prefix='.kairo-save-', dir=destination.parent))
    try:
        for source, target in ((source_project, temporary / source_project.name),
                               (source_save, temporary / 'World.ksave')):
            with source.open('rb') as input_file, target.open('xb') as output_file:
                shutil.copyfileobj(input_file, output_file)
                output_file.flush()
                os.fsync(output_file.fileno())
        os.replace(temporary, destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination / source_project.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--renderer', choices=('metal', 'vulkan'),
                        default='metal' if sys.platform == 'darwin' else 'vulkan')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--save-root', type=Path, default=Path.home() / 'Kairo Specialized Saves')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    inventory = verified_bundle(root)
    manifest = read_manifest(root, inventory)
    build = root / 'build/game-clang'
    project = root / manifest['project'] if manifest['project'] else None
    action = 'smoke' if args.smoke else 'play'
    sys.path.insert(0, str(root / 'scripts'))
    kind = manifest['kind']
    try:
        if kind == 'lab':
            from kairo_lab_workbench import binary, command, validate
            require(project is not None, 'Missing lab project')
            host = binary(build)
            print(validate(host, project))
            native_command = command(host, project, args.renderer, action)
            if args.smoke:
                result = subprocess.run(native_command, cwd=project.parent, check=False,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, errors='replace', timeout=180)
                if result.returncode or 'Native game lab objective and image-change gate passed' not in result.stdout:
                    raise ValueError('Native lab smoke failed: ' + result.stdout[-4000:])
                print(result.stdout)
                return 0
            return subprocess.run(native_command, cwd=project.parent, check=False).returncode
        if kind == 'racing':
            from kairo_racing_workbench import binary, run
            require(project is not None, 'Missing racing project')
            print(run(binary(build), project, 'validate', args.renderer))
            print(run(binary(build), project, action, args.renderer))
        elif kind == 'survival':
            from kairo_survival_workbench import run
            # A packaged checkpoint is immutable. Give it a separate writable
            # home, and preserve the resulting save on subsequent launches.
            require(project is not None and project.name == 'World.ksurvival', 'Invalid survival project')
            inventory_digest = hashlib.sha256((root / INDEX).read_bytes()).hexdigest()
            args.save_root = Path(args.save_root).expanduser().absolute()
            if args.save_root.exists():
                require(args.save_root.is_dir() and not args.save_root.is_symlink(),
                        'Specialized save root is not a regular directory')
            else:
                args.save_root.mkdir(parents=True)
            require(not args.save_root.is_symlink(), 'Specialized save root must not be linked')
            digest = inventory_digest
            save = args.save_root / (manifest['id'] + '-' + digest[:16])
            save_project = initialize_save(project, project.parent / 'World.ksave', save)
            print(run(build, save_project, 'validate', args.renderer))
            print(run(build, save_project, action, args.renderer))
        elif kind == 'coop':
            import kairo_multiplayer_workbench as coop
            if args.smoke:
                result = coop.run(build, args.renderer, True)
                print(result)
                if result != coop.SUCCESS:
                    return 1
            else:
                coop.gui(build, args.renderer)
        else:
            raise ValueError('Unknown specialized game type')
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
