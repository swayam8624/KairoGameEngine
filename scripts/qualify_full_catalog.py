#!/usr/bin/env python3
"""Run repeatable native acceptance against a verified, extracted Studio candidate.

Run from the matching trusted source checkout, on the intended desktop.
Every case uses a new scratch project. No existing saves or releases are replaced.
Graphical smoke is not a substitute for interactive usability/playtesting.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--studio',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--renderer',choices=('metal','vulkan'),default='metal' if sys.platform=='darwin' else 'vulkan')
    parser.add_argument('--export',action='store_true',help='Package, verify, unpack and smoke each ordinary starter')
    args=parser.parse_args()
    studio=args.studio.resolve(strict=True)
    build=studio/'build/game-clang'
    scripts=studio/'scripts'
    if not build.is_dir() or not (scripts/'kairo_hub_core.py').is_file():
        parser.error('Expected an extracted Studio candidate')
    # Use the installed modules, not the checkout versions.
    sys.path.insert(0,str(scripts))
    import kairo_hub_core as hub
    import kairo_project_workflow as workflow
    import kairo_lab_workbench as lab
    import kairo_racing_workbench as race
    import kairo_survival_workbench as survival
    import kairo_multiplayer_workbench as coop
    import kairo_release as release

    output=args.output.absolute()
    if output.resolve().is_relative_to(studio):
        parser.error('Keep acceptance output outside the installed Studio')
    output.mkdir(parents=True,exist_ok=False)
    projects=output/'projects'; projects.mkdir()
    logs=output/'logs'; logs.mkdir()
    releases=output/'releases'; releases.mkdir()
    results=[]
    report=output/'results.json'
    env=dict(os.environ,PYTHONPATH=str(scripts))
    source=Path(__file__).resolve().parent

    def save_report():
        # Write incrementally, so completed evidence survives interruption.
        data={'schema':1,'studio':str(studio),'renderer':args.renderer,
              'ordinary_exports_requested':args.export,'results':results,
              'interactive_playtesting':'not assessed by automated harness',
              'physical_two_device_lan':'not assessed by automated harness',
              'specialized_standalone_export':'not implemented by this harness'}
        tmp=report.with_suffix('.tmp')
        tmp.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
        tmp.replace(report)

    def run(command,cwd,log,timeout=180,required=(),any_of=()):
        with log.open('x',encoding='utf-8') as stream:
            process=subprocess.run([str(x) for x in command],cwd=cwd,
                stdout=stream,stderr=subprocess.STDOUT,env=env,timeout=timeout)
        output_text=log.read_text(encoding='utf-8',errors='replace')
        if process.returncode or any(m not in output_text for m in required) or (any_of and not any(m in output_text for m in any_of)):
            raise RuntimeError('Native action failed or lacked positive evidence: '+str(log))
        return output_text

    def case(name,fn):
        started=time.monotonic()
        try:
            detail=fn()
            row={'case':name,'status':'PASS','detail':detail}
        except Exception as error:
            row={'case':name,'status':'FAIL','detail':str(error)}
        row['seconds']=round(time.monotonic()-started,2)
        results.append(row);save_report()
        print(row['status'],name,row['detail'],flush=True)

    def smoke(player,project,key,log):
        mode={'fps':'--aim-smoke','tps':'--orbit-smoke'}.get(key,'--smoke')
        required={'fps':('Native first-person aim and target defeat passed.',),
                  'tps':('Native orbit camera obstruction passed.','Native third-person facing and target defeat passed.')}.get(key,())
        return run([player,project,'--renderer',args.renderer,mode],project.parent,log,
            required=required,any_of=('Native viewport smoke passed at','Native World2D rectangle viewport smoke passed',
                'Native World2D textured atlas viewport smoke passed','Native 2D project viewport smoke passed'))

    def ordinary(template):
        key=template.key
        project=hub.create(key,'Acceptance '+key,projects,studio)
        tools=workflow.ProjectTools(project,build,studio)
        for i,command in enumerate(tools.commands('validate',args.renderer)):
            run(command,project.parent,logs/f'{key}-validate-{i}.log')
        player=tools.binary('KairoPlayer','Runtime/KairoPlayer')
        smoke(player,project,key,logs/f'{key}-smoke.log')
        if args.export:
            archive=releases/f'{key}.zip'
            for i,command in enumerate(tools.commands('package',args.renderer,archive=archive)):
                run(command,project.parent,logs/f'{key}-package-{i}.log',timeout=300)
            release.verify(archive)
            dest=releases/key
            release.unpack(archive,dest)
            exported=dest/'project/Project.kproject'
            runtime=dest/'bin'/('KairoPlayer.exe' if os.name=='nt' else 'KairoPlayer')
            run([runtime,exported,'--validate'],exported.parent,logs/f'{key}-export-validate.log')
            smoke(runtime,exported,key,logs/f'{key}-export-smoke.log')
        return str(project)

    def specialized(key):
        host=lab.binary(build)
        project=lab.create(key,projects,'Acceptance '+key,host)
        run(lab.command(host,project,args.renderer,'smoke'),project.parent,
            logs/f'{key}-smoke.log',required=('Native game lab objective and image-change gate passed',))
        return str(project)

    def racing():
        project=race.create(projects,'Acceptance racing',race.binary(build),studio)
        host=project.parent/'Build/Development'/race.EXE
        run(race.command(host,project,'smoke',args.renderer),project.parent,logs/'racing-smoke.log',
            required=('Native racing fixed-step movement passed.','KAIRO Racing native smoke passed'))
        return str(project)

    def world(kind):
        project=survival.create(projects,'Acceptance '+kind,kind,42,kind=='surface',build)
        save=project.parent/'World.ksave'
        baseline=hashlib.sha256(save.read_bytes()).hexdigest()
        for action in ('validate','smoke','validate'):
            result=survival.run(build,project,action,args.renderer)
            with (logs/f'{kind}.log').open('a',encoding='utf-8') as stream:
                stream.write(action+'\n'+result+'\n')
        if hashlib.sha256(save.read_bytes()).hexdigest()!=baseline:
            raise RuntimeError('Native save changed during non-mutating qualification')
        return str(project)

    def multiplayer():
        message=coop.run(build,args.renderer,True)
        if message!=coop.SUCCESS:raise RuntimeError(message)
        (logs/'local-coop.log').write_text(message+'\n',encoding='utf-8')
        return message

    def lan():
        run([sys.executable,source/'tests/test_lan_workbench.py',build,'-v'],
            studio,logs/'private-lan.log',timeout=100,
            required=('Actual private IPv4 TCP session:',))
        return 'Same-host private-interface authority; not physical two-device qualification'

    def ui():
        run([sys.executable,source/'tests/test_hub_layout.py','-v'],studio,
            logs/'hub-ui.log',timeout=90,required=('test_specialized_page_remains_navigable',))
        return 'Real Tk layout, scrolling, keyboard focus, catalog search, creation and recents'

    save_report()
    if len(hub.TEMPLATES)!=24 or len(lab.TEMPLATES)!=5 or set(survival.TEMPLATES)!={'surface','caves'}:
        raise SystemExit('Unexpected catalog: use matching consolidated 33-starter candidate')
    case('hub-ui',ui)
    for template in hub.TEMPLATES:
        case('ordinary:'+template.key,lambda t=template:ordinary(t))
    for key in lab.TEMPLATES:
        case('lab:'+key,lambda k=key:specialized(k))
    case('racing',racing)
    for kind in survival.TEMPLATES:
        case('survival:'+kind,lambda k=kind:world(k))
    case('local-coop',multiplayer)
    case('private-lan',lan)
    passed=sum(r['status']=='PASS' for r in results)
    print(f'{passed}/{len(results)} automated cases passed; evidence: {report}',flush=True)
    return 0 if passed==len(results) else 1


if __name__=='__main__':
    raise SystemExit(main())
