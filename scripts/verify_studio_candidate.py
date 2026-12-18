#!/usr/bin/env python3
"""Verify a qualified Studio artifact and its exact-commit evidence, offline.

A successful result certifies the recorded hosted qualification and archive
integrity only. It does not certify signatures, hardware GPU compatibility,
third-party redistribution, or physical clean-machine installation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

import kairo_release as release

TARGETS = ('linux-x86_64', 'macos-arm64', 'windows-x86_64')
MAX_FILES = 20000
MAX_BYTES = 4 * 1024**3
MAX_JSON = 32 * 1024**2


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    release.require(path.is_file() and not path.is_symlink(), 'Missing evidence file: ' + str(path))
    with path.open('rb') as stream:
        raw = stream.read(MAX_JSON + 1)
    release.require(len(raw) <= MAX_JSON, 'Evidence JSON exceeds size limit')
    data = json.loads(raw)
    release.require(isinstance(data, dict), 'Expected evidence object')
    return data


def sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def verify_lan_evidence(index, receipt):
    # Earlier candidates did not ship the LAN Workbench. Once its script is
    # present, the LAN receipt is mandatory, not an optional assertion.
    lan = receipt.get('private_lan_validation')
    if 'scripts/kairo_lan_workbench.py' not in index and lan is None:
        return
    encrypted = 'scripts/kairo_lan_tls.py' in index
    release.require('scripts/kairo_lan_workbench.py' in index and
                    isinstance(receipt.get('local_multiplayer_validation'),dict) and
                    isinstance(lan,dict) and lan.get('schema')==1 and
                    lan.get('transport')==('private-ipv4-tls' if encrypted else 'private-ipv4-tcp') and
                    lan.get('same_host_private_interface') is True and
                    lan.get('authoritative_turns_verified')==6 and
                    lan.get('ticket_bound_clients')==2 and
                    lan.get('invalid_endpoints_and_missing_ticket_rejected') is True and
                    lan.get('physical_two_device_qualified') is False and
                    lan.get('encrypted_transport') is encrypted and
                    (not encrypted or lan.get('wrong_certificate_and_plaintext_rejected') is True),
                    'Missing or inconsistent private LAN evidence')


def verify_candidate(folder, target, commit):
    folder = Path(folder).resolve(strict=True)
    release.require(target in TARGETS and re.fullmatch(r'[0-9a-f]{40}', commit),
                    'Expected supported target and exact commit SHA')
    receipt_path = folder / 'receipt.json'
    imports_path = folder / 'native-imports.json'
    archive = folder / 'KairoStudio.zip'
    receipt, imports = read_json(receipt_path), read_json(imports_path)
    release.require(archive.is_file() and not archive.is_symlink(), 'Missing Studio archive')
    release.require(receipt.get('schema') == 1 and receipt.get('commit') == commit
                    and receipt.get('native_target') == target, 'Receipt commit or target differs')
    release.require(digest(archive) == receipt.get('archive_sha256')
                    and digest(imports_path) == receipt.get('native_import_inventory_sha256'),
                    'Archive or native inventory digest differs')
    for key in ('hub_template_validation', 'installed_creator_export_validated', 'launcher_help_validated'):
        release.require(receipt.get(key) is True, 'Missing required Studio evidence: ' + key)
    creator = receipt.get('complete_creator_workflow')
    release.require(isinstance(creator, dict) and creator.get('schema') == 1
                    and creator.get('template') == 'signalvault', 'Missing complete creator receipt')
    for key in ('native_authoring_validation', 'invalid_and_stale_edits_rejected',
                'authored_ui_and_campaign_edits_exported', 'previous_release_and_private_state_preserved',
                'both_relocated_players_validated', 'relocated_graphical_smoke'):
        release.require(creator.get(key) is True, 'Missing required creator evidence: ' + key)
    release.require(sha(creator.get('original_archive_sha256')) and sha(creator.get('edited_archive_sha256'))
                    and creator['original_archive_sha256'] != creator['edited_archive_sha256'],
                    'Creator release hashes missing or identical')
    if target != 'linux-x86_64':
        for key in ('private_install_and_launch_validation', 'private_graphical_smoke',
                    'private_developer_path_removed'):
            release.require(creator.get(key) is True, 'Missing private creator evidence: ' + key)
        hashes = creator.get('runtime_library_sha256')
        release.require(isinstance(hashes, dict) and len(hashes) == 2 and all(sha(v) for v in hashes.values()),
                        'Missing native runtime hashes')
    expected_renderer = {'linux-x86_64': 'vulkan', 'macos-arm64': 'metal', 'windows-x86_64': 'auto'}[target]
    release.require(creator.get('requested_renderer') == expected_renderer, 'Unexpected renderer qualification')
    release.require(imports.get('target') == target and imports.get('schema') == 1,
                    'Native import inventory target differs')
    tools = imports.get('tools', [])
    lab = receipt.get('specialized_project_validation')
    race = receipt.get('racing_project_validation')
    orbit = receipt.get('third_person_project_validation')
    if orbit is not None:
        release.require(isinstance(orbit,dict) and orbit.get('schema')==1 and orbit.get('project')=='third-person-action'
                        and orbit.get('native_obstruction_defeat_and_capture') is True
                        and orbit.get('renderer')==('metal' if target=='macos-arm64' else 'vulkan'),
                        'Missing third-person orbit and combat qualification')
    fps = receipt.get('first_person_project_validation')
    if fps is not None:
        release.require(isinstance(fps,dict) and fps.get('schema')==1 and fps.get('project')=='first-person-gallery'
                        and fps.get('native_aim_defeat_and_capture') is True
                        and fps.get('renderer')==('metal' if target=='macos-arm64' else 'vulkan'),
                        'Missing first-person aim and capture qualification')
    survival = receipt.get('survival_project_validation')
    coop = receipt.get('local_multiplayer_validation')
    expected_tools = 13 if coop is not None else (11 if survival is not None else (9 if race is not None else (8 if lab is not None else 7)))
    if coop is not None:
        release.require(survival is not None and isinstance(coop,dict) and coop.get('schema')==1
                        and coop.get('project')=='coop-relay' and coop.get('transport')=='loopback-tcp'
                        and coop.get('native_two_client_victory_and_capture') is True
                        and coop.get('renderer')==('metal' if target=='macos-arm64' else 'vulkan'),
                        'Missing native local multiplayer qualification')
        suffix = '.exe' if target.startswith('windows-') else ''
        for name in ('KairoCoopLab','KairoCoopClient'):
            release.require(any(row['path']=='build/game-clang/Runtime/KairoPlayer/'+name+suffix for row in tools),
                            'Multiplayer native host missing')
    if survival is not None:
        release.require(race is not None and isinstance(survival,dict) and survival.get('schema')==1
                        and survival.get('worlds_validated')==['caves','surface']
                        and survival.get('user_save_untouched') is True
                        and survival.get('native_survival_smokes') is True
                        and survival.get('renderer')==('metal' if target=='macos-arm64' else 'vulkan'),
                        'Missing native survival qualification')
        suffix = '.exe' if target.startswith('windows-') else ''
        for name in ('KairoCraftStream','KairoCraftCaves'):
            release.require(any(row['path']=='build/game-clang/Runtime/KairoPlayer/'+name+suffix for row in tools),
                            'Survival native host missing')
    if race is not None:
        release.require(lab is not None and isinstance(race,dict) and race.get('schema')==1
                        and race.get('project')=='checkpoint-sprint'
                        and race.get('project_owned_executable_validated') is True
                        and race.get('native_movement_and_capture') is True
                        and race.get('renderer')==('metal' if target=='macos-arm64' else 'vulkan'),
                        'Missing native racing qualification')
        race_suffix = '.exe' if target.startswith('windows-') else ''
        release.require(any(row['path']=='build/game-clang/Samples/KairoRacingGame/KairoRacingGame'+race_suffix for row in tools),
                        'Racing host missing')
    release.require(len(tools) == receipt.get('native_tools_inspected') == expected_tools
                    and len({row['path'] for row in tools}) == expected_tools, 'Unexpected native tool inventory')
    if lab is not None:
        release.require(isinstance(lab, dict) and lab.get('schema') in (1,2)
                        and lab.get('projects_validated') == (['keeper-quest','midnight-signal','mining-colony','relay-defense','resource-relay'] if lab.get('schema') == 2 else ['keeper-quest','midnight-signal','mining-colony','resource-relay'])
                        and lab.get('native_graphical_replays') is True
                        and lab.get('renderer') == ('metal' if target == 'macos-arm64' else 'vulkan'),
                        'Missing specialized project qualification')
        suffix = '.exe' if target.startswith('windows-') else ''
        release.require(any(row['path'] == 'build/game-clang/Runtime/KairoPlayer/KairoGameLab' + suffix for row in tools),
                        'Specialized native host missing')
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        names = [release.safe_name(e.filename) for e in entries]
        release.require(0 < len(names) <= MAX_FILES and len(set(n.casefold() for n in names)) == len(names)
                        and sum(e.file_size for e in entries) <= MAX_BYTES, 'Invalid archive inventory bounds')
        release.require(all(stat.S_ISREG(e.external_attr >> 16) and not e.flag_bits & 1 for e in entries),
                        'Unexpected archive entry type')
        index_name = 'studio-inventory.json'
        release.require(index_name in names and z.getinfo(index_name).file_size <= MAX_JSON,
                        'Missing bounded Studio inventory')
        index = json.loads(z.read(index_name))
        release.require(isinstance(index, dict) and set(index) == set(names) - {index_name}
                        and len(names) == receipt.get('file_count'), 'Studio inventory differs')
        verify_lan_evidence(index, receipt)
        # The receipt counts the entire archive, including the index itself.
        # The index lists only the other files to avoid recursive self-hashing.
        for entry in entries:
            if entry.filename == index_name:
                continue
            with z.open(entry) as stream:
                size, checksum = release.copy_hash(stream)
            row = index[entry.filename]
            release.require(size == row['bytes'] and checksum == row['sha256'],
                            'Archive file differs: ' + entry.filename)
        for row in tools:
            release.require(index[row['path']]['sha256'] == row['sha256'],
                            'Native tool evidence differs: ' + row['path'])
        for name, field in (('workspace.lock', 'workspace_lock_sha256'),
                            ('KairoNotices/notice-index.json', 'first_party_notice_index_sha256'),
                            ('ThirdPartySourceNotices/source-notices.json', 'third_party_source_notice_index_sha256')):
            release.require(index[name]['sha256'] == receipt.get(field), 'Notice or lock differs: ' + name)
    return {'schema': 1, 'commit': commit, 'target': target, 'archive_sha256': receipt['archive_sha256'],
            'receipt_sha256': digest(receipt_path), 'native_import_inventory_sha256': digest(imports_path),
            'files_verified': len(index), 'complete_creator_hosted_qualification': True,
            'physical_clean_host_qualified': False, 'hardware_gpu_qualified': False,
            'signed_release': False, 'redistribution_approved': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--target', choices=TARGETS, required=True)
    parser.add_argument('--commit', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify_candidate(args.folder, args.target, args.commit), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as error:
        parser.exit(1, f'Candidate rejected: {error}\n')


if __name__ == '__main__':
    main()
