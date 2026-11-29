#!/usr/bin/env python3
"""Stage a bounded relocatable Studio toolset; no implicit compilation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

import kairo_release
import native_dependency_audit
import studio_import_inventory
import studio_dll_bundle
import unix_dependency_resolution
import first_party_notices
import build_notice_inventory

SCRIPTS = ('kairo_hub.py', 'kairo_hub_core.py', 'kairo_project_workflow.py',
           'create_kairo_project.py', 'kairo_world2d_editor.py', 'kairo_platformer_editor.py',
           'kairo_gameplay_editor.py', 'kairo_menu_designer.py', 'kairo_ui2d_designer.py',
           'kairo_audio2d_editor.py', 'kairo_vfx2d_editor.py', 'kairo_release.py', 'studio_game_export.py', 'install_local_windows_game.py',
           'install_local_macos_game.py', 'verify_private_game_install.py', 'launch_private_game.py', 'kairo_game_installer.py', 'local_runtime_discovery.py', 'kairo_template_variants.py', 'kairo_lab_workbench.py', 'kairo_racing_workbench.py', 'kairo_survival_workbench.py', 'kairo_multiplayer_workbench.py', 'kairo_matchmaking.py', 'kairo_lan_workbench.py', 'kairo_lan_tls.py', 'kairo_specialized_launch.py')
SAMPLES = ('PlayableVerticalSlice', 'BeaconRun', 'KeyGateArena', 'PlatformerProject',
           'World2DProject', 'PhysicsWorld2DProject', 'SignalVault',
           'CombatArena', 'EnemyArena', 'NavigationArena', 'VisibleProjectileArena',
           'HealthArena', 'DoorArena', 'EventArena', 'TriggerArena', 'AuthoredMenu',
           'MeshParticleArena', 'CheckpointSprint', 'FirstPersonGallery', 'ThirdPersonAction')
TOOLS = {'components/KairoEditor': ('KairoEditorApp', 'KairoProjectCompiler'),
         'Runtime/KairoPlayer': ('KairoPlayer', 'KairoWorld2DTool', 'KairoWorld2DInputTool',
                                 'KairoWorld2DAudioTool', 'KairoMenuDocumentTool', 'KairoGameLab', 'KairoCraftStream', 'KairoCraftCaves', 'KairoCoopLab', 'KairoCoopClient'),
         'Samples/KairoRacingGame': ('KairoRacingGame',)}
MAX_BYTES = 4 * 1024**3
MAX_FILES = 20000
INDEX = 'studio-inventory.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_path(name):
    # Archive paths are relative, ASCII, and canonical across desktop hosts.
    parts = name.split('/')
    require(name.isascii() and len(name) <= 1024 and all(p not in ('', '.', '..') and
            not p.endswith((' ', '.')) and all(32 <= ord(c) < 127 and c not in '\\:<>"|?*' for c in p)
            for p in parts), 'Unsafe path: ' + name)
    return name


def inventory(root):
    files = {}
    seen = set()
    total = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        for leaf in dirs + names:
            path = Path(current) / leaf
            name = safe_path(path.relative_to(root).as_posix())
            require(name.casefold() not in seen, 'Case alias: ' + name)
            seen.add(name.casefold())
            mode = path.lstat().st_mode
            if leaf in dirs:
                require(stat.S_ISDIR(mode), 'Linked directory: ' + name)
                continue
            require(stat.S_ISREG(mode), 'Nonregular file: ' + name)
            total += path.stat().st_size
            require(total <= MAX_BYTES and len(files) < MAX_FILES, 'Studio inventory exceeds limits')
            files[name] = {'sha256': digest(path), 'bytes': path.stat().st_size,
                           'executable': bool(mode & stat.S_IXUSR)}
    return files


def copy_file(source, dest, executable=False):
    require(source.is_file() and not source.is_symlink(), 'Missing or linked file: ' + str(source))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    dest.chmod(0o755 if executable else 0o644)


def stage(source, build, dest):
    source, build, dest = Path(source).resolve(strict=True), Path(build).resolve(strict=True), Path(dest).absolute()
    require(not dest.exists() and not dest.is_symlink(), 'Destination exists')
    dest.mkdir()
    try:
        for name in SCRIPTS:
            copy_file(source / 'scripts' / name, dest / 'scripts' / name)
        for sample in SAMPLES:
            origin = source / 'Samples' / sample
            require(origin.is_dir() and not origin.is_symlink(), 'Missing sample: ' + sample)
            for name in inventory(origin):
                require(not any(p in ('.git', '.kairo', 'Build', '__pycache__') for p in name.split('/')),
                        'Transient sample content: ' + name)
                copy_file(origin / name, dest / 'Samples' / sample / name)
        for directory, names in TOOLS.items():
            for name in names:
                binary = name + ('.exe' if os.name == 'nt' else '')
                copy_file(build / directory / binary, dest / 'build/game-clang' / directory / binary, True)
        for name in ('LICENSE', 'workspace.lock'):
            copy_file(source / name, dest / name)
        if os.name == 'nt':
            (dest / 'launch-studio.cmd').write_bytes(
                b'@echo off\r\nsetlocal\r\nif not defined KAIRO_PYTHON set "KAIRO_PYTHON=python"\r\n'
                b'"%KAIRO_PYTHON%" -B "%~dp0scripts\\kairo_hub.py" %*\r\nexit /b %errorlevel%\r\n')
        else:
            (dest / 'launch-studio.sh').write_text('#!/bin/sh\nset -eu\nROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\nexec "${KAIRO_PYTHON:-python3}" -B "$ROOT/scripts/kairo_hub.py" "$@"\n', encoding='utf-8')
            (dest / 'launch-studio.sh').chmod(0o755)
        (dest / 'README.txt').write_text('Kairo Studio developer-host distribution\nRequires Python 3.11+ with Tk and native graphics/runtime dependencies.\nOn macOS, install a matching Python/Tk pair (for example brew install python@3.13 python-tk@3.13), then set KAIRO_PYTHON to its full interpreter path before launching.\nRun launch-studio.cmd on Windows or ./launch-studio.sh on Unix; projects are stored outside this directory.\nNo compiler or build system is invoked by the launcher.\nWindows private game installation: scripts/install_local_windows_game.py --help describes explicitly supplied, hash-verified local GLFW and Vulkan DLLs. The public game ZIP is unchanged; this does not authorize redistribution.\nApple Silicon private game installation: scripts/install_local_macos_game.py --help describes explicit local dylib hashes and private native relocation. Not a notarized or redistributable package.\nPrivate installation audit: scripts/verify_private_game_install.py --help verifies the original ZIP and immutable installation against a trusted receipt SHA-256. Capture the receipt digest at installation time and store it separately. This is not a signature or dependency audit.\nPrivate game launcher: scripts/launch_private_game.py --help checks host architecture, runtime imports and renderer compatibility before explicitly launching a trusted game. The default action is check only; GPU and driver readiness require native execution.\nGame installer: open Game installer in the Studio Hub for graphical private installation, an external launch ticket and explicit Check/Validate/Smoke/Play actions. Use Inspect runtime with a flat directory, the vcpkg root or /opt/homebrew on Apple Silicon. Compare reported SHA-256 values against trusted pins; no libraries are downloaded or automatically trusted. Runtime source and original ZIP remain untouched.\nStrategy, story and tower defense: create or open a .klab project in the specialized workbench. Requires Vulkan or Metal. Edit the map or dialogue text, Validate & Save, Native Smoke and Play. Not a general scene-editor or standalone export format.\nRacing: open Racing in the Hub to create an original Checkpoint Sprint scene, Edit, Smoke or Play using the native racing executable. No third-party track assets required.\nUnsigned, not clean-machine qualified.\n', encoding='utf-8')
        files = inventory(dest)
        (dest / INDEX).write_text(json.dumps(files, sort_keys=True, indent=2) + '\n', encoding='utf-8')
        return files
    except BaseException:
        shutil.rmtree(dest)
        raise


def archive_and_relocate(source, archive, target):
    files = inventory(source)
    require(not archive.exists() and not target.exists(), 'Output exists')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for name in sorted(files):
            z.write(source / name, name)
    shutil.rmtree(source)
    target.mkdir()
    with zipfile.ZipFile(archive) as z:
        require(sorted(z.namelist()) == sorted(files), 'Archive inventory differs')
        for name, record in files.items():
            path = target / safe_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, path.open('xb') as dst:
                shutil.copyfileobj(src, dst)
            path.chmod(0o755 if record['executable'] else 0o644)
    require(inventory(target) == files, 'Relocated content differs')
    return files


def run(command, cwd, env=None):
    subprocess.run([str(x) for x in command], cwd=cwd, env=env, check=True, timeout=180)


def qualify(source, build, output, graphical=False, dll_roots=(), dll_policy=None, notice_root=None, notice_engine=None,
            creator_runtime=None, creator_renderer=None):
    source, build, output = Path(source).resolve(strict=True), Path(build).resolve(strict=True), Path(output).absolute()
    require(os.name == 'nt' or sys.platform == 'darwin' or sys.platform.startswith('linux'), 'Unsupported native Studio host')
    require(not output.exists() and not output.is_symlink(), 'Output exists')
    require((dll_policy is None) == (notice_root is None), 'DLL policy and notice root must be supplied together')
    require(dll_policy is None or os.name == 'nt', 'App-local DLL bundling requires Windows')
    require((creator_runtime is None and creator_renderer is None) or notice_engine is not None,
            'Complete creator qualification requires notice-inclusive Studio')
    with tempfile.TemporaryDirectory(prefix='kairo-studio-', dir=output.parent) as temp:
        root = Path(temp)
        staged = root / 'staged Studio'
        stage(source, build, staged)
        notices = None
        third_party = None
        if notice_engine is not None:
            notices = first_party_notices.stage(notice_engine, staged / 'workspace.lock', staged / 'KairoNotices')
            if os.environ.get('GITHUB_SHA'):
                require(notices['engine_commit'] == os.environ['GITHUB_SHA'], 'Notice source commit differs')
            third_party = build_notice_inventory.collect(build, staged / 'ThirdPartySourceNotices',
                                                         editor=True, distribution=True)
            (staged / INDEX).unlink()
            (staged / INDEX).write_text(json.dumps(inventory(staged), sort_keys=True, indent=2) + '\n',
                                        encoding='utf-8')
        suffix = '.exe' if os.name == 'nt' else ''
        native_tools = [Path('build/game-clang') / directory / (name + suffix)
                        for directory, names in TOOLS.items() for name in names]
        def target_of(path):
            with path.open('rb') as stream:
                return kairo_release.platform_of(stream)
        system_dir = Path(os.environ['SystemRoot']) / 'System32' if os.name == 'nt' else None
        bundle_evidence = None
        if dll_policy is not None:
            staged_imports = studio_import_inventory.collect(
                staged, native_tools, native_dependency_audit.audit, target_of, dll_roots, system_dir)
            bundle_evidence = studio_dll_bundle.stage(
                staged, native_tools, staged_imports['windows_candidate_graph'],
                dll_policy, notice_root, dll_roots, staged_imports['target'])
            (staged / 'dll-bundle.json').write_text(json.dumps(bundle_evidence, sort_keys=True, indent=2) + '\n',
                                                  encoding='utf-8')
            (staged / INDEX).unlink()
            (staged / INDEX).write_text(json.dumps(inventory(staged), sort_keys=True, indent=2) + '\n',
                                        encoding='utf-8')
        archive = root / 'KairoStudio.zip'
        installed = root / 'relocated Studio'
        expected = archive_and_relocate(staged, archive, installed)
        projects = root / 'user projects'
        projects.mkdir()
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': str(installed / 'scripts')}
        if bundle_evidence is not None:
            # Exercise explicit app-local copies without the build/vcpkg PATH.
            # Windows system libraries and the installed Python remain host prerequisites.
            env['PATH'] = os.pathsep.join((str(system_dir), os.environ['SystemRoot']))
        # Execute the installed Python modules from a different cwd, using
        # the real compiler and Player for every available Hub template.
        code = '''from pathlib import Path
import sys
from kairo_hub_core import TEMPLATES, create, editor_command
from kairo_project_workflow import ProjectTools, run_cli
root, projects = map(Path, sys.argv[1:3])
build = root / 'build/game-clang'
for template in TEMPLATES:
    project = create(template.key, 'Studio ' + template.key, projects, root)
    assert run_cli(ProjectTools(project, build, root), 'validate') == 0
    command = editor_command(project, build, 'auto', root)
    assert command
print('All installed Hub templates created and validated')
'''
        run([sys.executable, '-c', code, installed, projects], root, env)
        # Specialized documents have their own native authoring host. A
        # normal .kproject compiler is intentionally not used for these.
        lab_code = '''from pathlib import Path
import json, subprocess, sys
from kairo_lab_workbench import TEMPLATES, binary, create, command
root, projects = map(Path, sys.argv[1:3])
renderer = sys.argv[3]
host = binary(root / 'build/game-clang')
for key in TEMPLATES:
    document = create(key, projects, 'Specialized ' + key, host)
    if renderer != 'none':
        result = subprocess.run(command(host, document, renderer, 'smoke'),
                                cwd=document.parent, capture_output=True, text=True,
                                errors='replace', timeout=180)
        print(result.stdout, result.stderr, flush=True)
        if result.returncode or 'Native game lab objective and image-change gate passed' not in result.stdout:
            raise RuntimeError('Specialized project native graphical replay failed: ' + key)
print(json.dumps({'schema':2,'projects_validated':sorted(TEMPLATES),
                  'native_graphical_replays':renderer != 'none','renderer':renderer}))
'''
        lab_renderer = creator_renderer or ('vulkan' if graphical else 'none')
        if lab_renderer == 'auto':
            lab_renderer = 'metal' if sys.platform == 'darwin' else 'vulkan'
        result = subprocess.run([sys.executable, '-B', '-c', lab_code, str(installed), str(projects), lab_renderer],
                                cwd=root, env=env, capture_output=True, text=True, errors='replace', timeout=800)
        print(result.stdout, result.stderr, flush=True)
        require(result.returncode == 0, 'Specialized project qualification failed')
        lab_evidence = json.loads(result.stdout.strip().splitlines()[-1])
        require(len(lab_evidence['projects_validated']) == 5 and
                (lab_renderer == 'none' or lab_evidence['native_graphical_replays']),
                'Missing specialized project evidence')
        racing_code = '''from pathlib import Path
import json, sys
from kairo_racing_workbench import binary, create, run, EXE
root, projects = map(Path, sys.argv[1:3])
renderer = sys.argv[3]
host = binary(root / 'build/game-clang')
project = create(projects, 'Studio Checkpoint Sprint', host, root)
local = project.parent / 'Build/Development' / EXE
run(local, project, 'validate')
if renderer != 'none':
    print(run(local, project, 'smoke', renderer), flush=True)
print(json.dumps({'schema':1,'project':'checkpoint-sprint',
                  'project_owned_executable_validated':True,
                  'native_movement_and_capture':renderer!='none','renderer':renderer}))
'''
        result = subprocess.run([sys.executable,'-B','-c',racing_code,str(installed),str(projects),lab_renderer],
                                cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=300)
        print(result.stdout,result.stderr,flush=True)
        require(result.returncode == 0, 'First-party racing qualification failed')
        racing_evidence=json.loads(result.stdout.strip().splitlines()[-1])
        require(racing_evidence['project_owned_executable_validated'] and
                (lab_renderer=='none' or racing_evidence['native_movement_and_capture']),
                'Missing first-party racing evidence')
        fps_evidence={'schema':1,'project':'first-person-gallery','renderer':lab_renderer,
                      'native_aim_defeat_and_capture':False}
        if lab_renderer!='none':
            player=installed/'build/game-clang/Runtime/KairoPlayer'/('KairoPlayer'+suffix)
            gallery=projects/'Studio fps/Project.kproject'
            result=subprocess.run([str(player),str(gallery),'--renderer',lab_renderer,'--aim-smoke'],
                                  cwd=gallery.parent,env=env,capture_output=True,text=True,
                                  errors='replace',timeout=180)
            print(result.stdout,result.stderr,flush=True)
            require(result.returncode==0 and 'Native first-person aim and target defeat passed.' in result.stdout
                    and 'Native viewport smoke passed' in result.stdout,'First-person native aim qualification failed')
            fps_evidence['native_aim_defeat_and_capture']=True
        orbit_evidence={'schema':1,'project':'third-person-action','renderer':lab_renderer,
                        'native_obstruction_defeat_and_capture':False}
        if lab_renderer!='none':
            action=projects/'Studio tps/Project.kproject'
            result=subprocess.run([str(player),str(action),'--renderer',lab_renderer,'--orbit-smoke'],
                                  cwd=action.parent,env=env,capture_output=True,text=True,
                                  errors='replace',timeout=180)
            print(result.stdout,result.stderr,flush=True)
            require(result.returncode==0 and 'Native orbit camera obstruction passed.' in result.stdout
                    and 'Native third-person facing and target defeat passed.' in result.stdout
                    and 'Native viewport smoke passed' in result.stdout,'Third-person native orbit qualification failed')
            orbit_evidence['native_obstruction_defeat_and_capture']=True
        survival_code = '''from pathlib import Path
import json, sys
from kairo_survival_workbench import TEMPLATES, World, create, run, read
root, projects = map(Path, sys.argv[1:3])
renderer = sys.argv[3]
build = root / 'build/game-clang'
for kind in TEMPLATES:
    project = create(projects, 'Survival ' + kind, kind, 42, kind=='surface', build)
    save=project.parent/'World.ksave'
    original=save.read_bytes()
    assert original
    print(run(build,project,'validate'),flush=True)
    try:
        run(build,project,'initialize')
    except ValueError:
        pass
    else:
        raise RuntimeError('Existing world save was accepted for initialization')
    manifest=project.read_bytes()
    world=read(project)
    project.write_bytes(World(world.name,kind,43,world.weather).encode())
    try:
        try:
            run(build,project,'validate')
        except ValueError:
            pass
        else:
            raise RuntimeError('Mismatched saved seed was accepted')
    finally:
        project.write_bytes(manifest)
    print(run(build,project,'validate'),flush=True)
    if renderer != 'none':
        print(run(build,project,'smoke',renderer),flush=True)
    assert save.read_bytes()==original
    assert not (project.parent/'.survival-active').exists()
print(json.dumps({'schema':1,'worlds_validated':sorted(TEMPLATES),'native_survival_smokes':renderer!='none',
                  'user_save_untouched':True,'renderer':renderer}))
'''
        result=subprocess.run([sys.executable,'-B','-c',survival_code,str(installed),str(projects),lab_renderer],
                              cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=720)
        print(result.stdout,result.stderr,flush=True)
        require(result.returncode==0,'Native survival qualification failed')
        survival_evidence=json.loads(result.stdout.strip().splitlines()[-1])
        require(survival_evidence['worlds_validated']==['caves','surface'] and survival_evidence['user_save_untouched']
                and (lab_renderer=='none' or survival_evidence['native_survival_smokes']),
                'Missing survival world qualification')
        coop_evidence={'schema':1,'project':'coop-relay','transport':'loopback-tcp',
                       'native_two_client_victory_and_capture':False,'renderer':lab_renderer}
        if lab_renderer!='none':
            result=subprocess.run([sys.executable,'-B',str(installed/'scripts/kairo_multiplayer_workbench.py'),
                                   '--build',str(installed/'build/game-clang'),'--renderer',lab_renderer,'--smoke'],
                                  cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=150)
            print(result.stdout,result.stderr,flush=True)
            require(result.returncode==0 and
                    'Both graphical clients reached the same authoritative victory and changed actual native captures' in result.stdout,
                    'Local multiplayer native qualification failed')
            coop_evidence['native_two_client_victory_and_capture']=True
        # Execute source test orchestration with the relocated Studio modules
        # and binaries only. The test uses an actually assigned private IPv4
        # interface, not a loopback alias, and checks every server turn.
        lan_result=subprocess.run([sys.executable,'-B',str(source/'scripts/tests/test_lan_workbench.py'),
                                  str(installed/'build/game-clang'),'-v'],
                                 cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=100)
        print(lan_result.stdout,lan_result.stderr,flush=True)
        require(lan_result.returncode==0 and
                'Actual private IPv4 TLS session: plaintext and wrong certificates rejected; both clients verified all six turns.' in lan_result.stdout,
                'Installed private LAN qualification failed')
        lan_evidence={'schema':1,'transport':'private-ipv4-tls',
                      'same_host_private_interface':True,'authoritative_turns_verified':6,
                      'ticket_bound_clients':2,'invalid_endpoints_and_missing_ticket_rejected':True,
                      'physical_two_device_qualified':False,'encrypted_transport':True,'wrong_certificate_and_plaintext_rejected':True}
        creator_evidence = None
        if notices is not None:
            # Test the same installed Workbench export path used by creators.
            export_code = '''from pathlib import Path
import sys
from kairo_project_workflow import ProjectTools, run_cli
from kairo_release import verify, unpack
root, projects = map(Path, sys.argv[1:3])
project = projects / 'Studio world2d/Project.kproject'
archive = projects / 'Creator game.zip'
tools = ProjectTools(project, root / 'build/game-clang', root)
assert run_cli(tools, 'package', archive=archive) == 0
index = verify(archive)
assert 'project/KairoNotices/notice-index.json' in index['files']
assert 'project/ThirdPartySourceNotices/source-notices.json' in index['files']
assert not any('ThirdPartySourceNotices/dearimgui/' in n or 'ThirdPartySourceNotices/imguizmo/' in n for n in index['files'])
for name in ('KairoNotices', 'ThirdPartySourceNotices'):
    assert not (project.parent / name).exists()
    assert not (project.parent / 'Build/Release/project' / name).exists()
unpack(archive, projects / 'Exported game')
'''
            run([sys.executable, '-c', export_code, installed, projects], root, env)
            run([projects / 'Exported game/bin' / ('KairoPlayer' + suffix),
                 projects / 'Exported game/project/Project.kproject', '--validate'], root, env)
        if notices is not None:
            creator_work = root / 'Complete creator qualification'; creator_work.mkdir()
            command = [sys.executable, '-B', str(source / 'scripts/qualify_complete_creator_workflow.py'),
                       str(installed), str(creator_work)]
            renderer = creator_renderer or ('vulkan' if graphical else None)
            if renderer is not None:
                command += ['--renderer', renderer]
            if creator_runtime is not None:
                command += ['--runtime', str(Path(creator_runtime).resolve(strict=True))]
            result = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors='replace', timeout=600)
            print(result.stdout, flush=True)
            require(result.returncode == 0, 'Complete creator workflow failed')
            creator_evidence = json.loads(result.stdout.strip().splitlines()[-1])
            require(creator_evidence['authored_ui_and_campaign_edits_exported'] and
                    creator_evidence['both_relocated_players_validated'], 'Incomplete creator workflow evidence')
            if renderer is not None:
                require(creator_evidence['relocated_graphical_smoke'] is True and
                        creator_evidence['requested_renderer'] == renderer, 'Required creator graphics evidence missing')
            if creator_runtime is not None:
                require(creator_evidence['private_install_and_launch_validation'] is True and
                        creator_evidence['private_developer_path_removed'] is True and
                        len(creator_evidence['runtime_library_sha256']) == 2 and
                        (renderer is None or creator_evidence['private_graphical_smoke'] is True),
                        'Required private creator installation evidence missing')
        # Exercise the actual packaged launcher without opening a GUI.
        launcher = installed / ('launch-studio.cmd' if os.name == 'nt' else 'launch-studio.sh')
        launch_env = {**env, 'KAIRO_PYTHON': sys.executable}
        if os.name == 'nt':
            run(['cmd.exe', '/d', '/c', launcher, '--help'], root, launch_env)
        else:
            run([launcher, '--help'], root, launch_env)
        if graphical:
            require(os.name != 'nt', 'Windows graphics smoke is a separate qualification gate')
            editor = installed / ('build/game-clang/components/KairoEditor/KairoEditorApp' + suffix)
            project = projects / 'Studio empty/Project.kproject'
            run([editor, '--project', project, '--renderer', 'vulkan', '--frames', '3', '--no-layout-persistence'], root, env)
            player = installed / 'build/game-clang/Runtime/KairoPlayer/KairoPlayer'
            run([player, projects / 'Studio world2d/Project.kproject', '--renderer', 'vulkan', '--smoke'], root, env)
        require(inventory(installed) == expected, 'Studio changed installed tree')
        imports = studio_import_inventory.collect(
            installed, native_tools, native_dependency_audit.audit, target_of, dll_roots, system_dir)
        if imports['target'].startswith('linux-'):
            for tool in imports['tools']:
                if tool['interpreter'] is None and not tool['imports']:
                    tool['host_resolution'] = {'method': 'no ELF interpreter or direct imports',
                                               'host_loader_resolution_verified': False}
                else:
                    tool['host_resolution'] = unix_dependency_resolution.linux_loader_inventory(
                        installed / tool['path'], imports['target'], tool['interpreter'])
        elif imports['target'].startswith('macos-'):
            for tool in imports['tools']:
                tool['host_resolution'] = unix_dependency_resolution.macos_graph(
                    installed / tool['path'], tool,
                    lambda path: native_dependency_audit.audit(path, imports['target']))
        import_bytes = (json.dumps(imports, sort_keys=True, indent=2) + '\n').encode('utf-8')
        receipt = {'schema': 1, 'archive_sha256': digest(archive), 'workspace_lock_sha256': digest(installed / 'workspace.lock'),
                   'commit': os.environ.get('GITHUB_SHA'), 'platform': sys.platform,
                   'file_count': len(expected), 'hub_template_validation': True, 'launcher_help_validated': True,
                   'installed_creator_export_validated': notices is not None,
                   'complete_creator_workflow': creator_evidence,
                   'specialized_project_validation': lab_evidence,
                   'racing_project_validation': racing_evidence,
                   'first_person_project_validation': fps_evidence,
                   'third_person_project_validation': orbit_evidence,
                   'survival_project_validation': survival_evidence,
                   'local_multiplayer_validation': coop_evidence,
                   'private_lan_validation': lan_evidence,
                   'editor_and_player_graphical_smoke': graphical,
                   'native_import_inventory_sha256': hashlib.sha256(import_bytes).hexdigest(),
                   'native_target': imports['target'], 'native_tools_inspected': len(imports['tools']),
                   'first_party_notice_count': len(notices['notices']) if notices else 0,
                   'first_party_notice_index_sha256': digest(installed / 'KairoNotices/notice-index.json') if notices else None,
                   'third_party_source_notice_dependencies': len(third_party['dependencies']) if third_party else 0,
                   'third_party_source_notice_index_sha256': digest(installed / 'ThirdPartySourceNotices/source-notices.json') if third_party else None,
                   'host_loader_resolved_tools': sum(bool(t.get('host_resolution', {}).get('host_loader_resolution_verified')) for t in imports['tools']),
                   'dependency_closure_verified': False,
                   'app_local_dll_policy_applied': bundle_evidence is not None,
                   'bundled_dll_count': len(bundle_evidence['libraries']) if bundle_evidence else 0,
                   'developer_path_removed_during_validation': bundle_evidence is not None,
                   'fresh_machine_qualified': False, 'signed': False, 'third_party_licenses_verified': False}
        output.mkdir()
        try:
            shutil.copyfile(archive, output / archive.name)
            require(digest(output / archive.name) == receipt['archive_sha256'], 'Published archive differs')
            (output / 'native-imports.json').write_bytes(import_bytes)
            (output / 'receipt.json').write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n', encoding='utf-8')
        except BaseException:
            shutil.rmtree(output)
            raise
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('build', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--graphical', action='store_true')
    parser.add_argument('--dll-root', type=Path, action='append', default=[])
    parser.add_argument('--dll-policy', type=Path)
    parser.add_argument('--notice-root', type=Path)
    parser.add_argument('--notice-engine', type=Path)
    parser.add_argument('--creator-runtime', type=Path, help='Explicit trusted local runtime for private creator install gate')
    parser.add_argument('--creator-renderer', choices=('auto', 'metal', 'vulkan'),
                        help='Require actual complete-game textured atlas rendering')
    args = parser.parse_args()
    print(json.dumps(qualify(args.source, args.build, args.output, args.graphical, args.dll_root,
                             args.dll_policy, args.notice_root, args.notice_engine,
                             args.creator_runtime, args.creator_renderer), sort_keys=True))
