#!/usr/bin/env python3
"""Create and resume native streamed survival worlds, independent of scene projects.

The project manifest defines generation settings; the native game owns the
persistent edits, inventory, equipment and player checkpoint. The launcher
uses one project-local save and never passes an arbitrary path from a manifest.
"""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from kairo_hub_core import project_name

TEMPLATES = {
    'surface': 'Surface Survival',
    'caves': 'Cave Survival',
}
MAX_BYTES = 4096
MAX_SEED = (1 << 64) - 1


@dataclass(frozen=True)
class World:
    name: str
    kind: str
    seed: int
    weather: bool = False

    def encode(self):
        return (json.dumps({'schema':1,'name':self.name,'kind':self.kind,
                            'seed':self.seed,'weather':self.weather},
                           indent=2,sort_keys=True)+'\n').encode('ascii')


def decode(data):
    if not data or len(data)>MAX_BYTES:
        raise ValueError('Invalid world manifest size')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('Duplicate world manifest field')
            result[key]=value
        return result
    obj=json.loads(data,object_pairs_hook=pairs)
    if not isinstance(obj,dict) or set(obj)!={'schema','name','kind','seed','weather'}:
        raise ValueError('Invalid world manifest fields')
    if type(obj['schema']) is not int or obj['schema']!=1 or not isinstance(obj['kind'],str) or obj['kind'] not in TEMPLATES:
        raise ValueError('Unsupported survival world type')
    if type(obj['seed']) is not int or not 0<=obj['seed']<=MAX_SEED:
        raise ValueError('Seed must be an unsigned 64-bit integer')
    if type(obj['weather']) is not bool or (obj['kind']=='caves' and obj['weather']):
        raise ValueError('Weather is only available in surface worlds')
    return World(project_name(obj['name']),obj['kind'],obj['seed'],obj['weather'])


def read(path):
    path=Path(path).absolute()
    if path.name!='World.ksurvival' or path.is_symlink() or not path.is_file():
        raise ValueError('Choose a regular World.ksurvival manifest')
    with path.open('rb') as stream:
        return decode(stream.read(MAX_BYTES+1))


def binary(build,kind):
    name={'surface':'KairoCraftStream','caves':'KairoCraftCaves'}[kind]
    result=Path(build).resolve(strict=True)/'Runtime/KairoPlayer'/(name+('.exe' if os.name=='nt' else ''))
    if not result.is_file() or result.is_symlink() or not os.access(result,os.X_OK):
        raise ValueError('Missing native survival host: '+str(result))
    return result


def command(build,project,action,renderer='auto'):
    if action not in ('initialize','validate','play','smoke') or renderer not in ('auto','metal','vulkan'):
        raise ValueError('Unsupported survival action or renderer')
    project=Path(project).absolute()
    world=read(project)
    if renderer=='auto':renderer='metal' if sys.platform=='darwin' else 'vulkan'
    args=[str(binary(build,world.kind)),'--seed',str(world.seed),'--strict-seed',
          '--survival','--renderer',renderer]
    if world.weather:args.append('--weather')
    if action=='smoke':
        # The existing native regression is a deliberately fixed-seed fixture.
        # It never loads or modifies a user save. Custom worlds have their own
        # headless manifest/save validation, rather than an arbitrary smoke claim.
        args[args.index('--seed')+1]='42'
        args.append('--smoke')
    else:
        save=project.parent/'World.ksave'
        if save.is_symlink() or (save.exists() and not save.is_file()):
            raise ValueError('World save is not a regular file')
        args.extend(('--save',str(save)))
        if action=='validate':args.append('--validate-world')
        elif action=='initialize':args.append('--initialize-world')
    return args


@contextmanager
def exclusive(project):
    lock=Path(project).parent/'.survival-active'
    # Exclusive create is a cooperative single-writer gate across Workbenches.
    # Crash residue is not automatically discarded: confirm no host is running.
    with lock.open('x',encoding='ascii') as stream:
        stream.write(str(os.getpid())+'\n')
    try:
        yield
    finally:
        lock.unlink()


def run(build,project,action='validate',renderer='auto'):
    project=Path(project).absolute()
    args=command(build,project,action,renderer)
    world=read(project)
    kind='surface' if world.kind=='surface' else 'cave'
    markers={'initialize':(f'Native {kind} survival world initialized; seed {world.seed}',),
             'validate':(f'Native {kind} survival world validation passed; seed {world.seed}',),
             'smoke':(('Survival mining, inventory save roundtrip and material-consuming placement passed',
                       'Streamed Craft: 80 loads') if kind=='surface' else
                      ('Cave native: 90 loads','HUD and inventory roundtrip')),
             'play':()}[action]
    with exclusive(project),tempfile.TemporaryFile() as log:
        result=subprocess.run(args,cwd=project.parent,stdout=log,stderr=subprocess.STDOUT,
                              timeout=None if action=='play' else 300)
        log.seek(0,2);log.seek(max(0,log.tell()-32768))
        output=log.read().decode('utf-8','replace')
        if result.returncode or any(marker not in output for marker in markers):
            raise ValueError('Native survival action failed: '+output[-4000:])
    return output


def create(parent,name,kind,seed,weather,build):
    world=decode(World(name,kind,seed,weather).encode())
    root=Path(parent).resolve(strict=True)/world.name
    root.mkdir()
    project=root/'World.ksurvival'
    try:
        with project.open('xb') as stream:stream.write(world.encode())
        run(build,project,'initialize')
        run(build,project,'validate')
        return project
    except BaseException:
        project.unlink(missing_ok=True)
        (root/'World.ksave').unlink(missing_ok=True)
        root.rmdir()
        raise


def gui(build,renderer):
    import tkinter as tk
    from tkinter import ttk,filedialog,simpledialog
    for kind in TEMPLATES:binary(build,kind)
    window=tk.Tk();window.title('Kairo • Survival Worlds');window.geometry('780x490')
    window.minsize(600,410)
    title=tk.StringVar(value='No world selected')
    status=tk.StringVar(value='Create a persistent world or resume an existing save.')
    kind=tk.StringVar(value='surface');seed=tk.StringVar(value='42');weather=tk.BooleanVar(value=True)
    ttk.Label(window,text='SURVIVAL WORLDS',font=('Helvetica',20,'bold'),padding=16).pack(anchor='w')
    fields=ttk.Frame(window,padding=12);fields.pack(fill='x')
    ttk.Label(fields,text='World type').pack(side='left')
    ttk.Combobox(fields,textvariable=kind,values=list(TEMPLATES),state='readonly',width=12).pack(side='left',padx=5)
    ttk.Label(fields,text='Seed').pack(side='left')
    ttk.Entry(fields,textvariable=seed,width=19).pack(side='left',padx=5)
    ttk.Checkbutton(fields,text='Surface weather',variable=weather).pack(side='left')
    ttk.Label(window,textvariable=title,wraplength=700,padding=12).pack(anchor='w')
    ttk.Label(window,text='WASD move · mouse look · Space jump · Shift sprint\nMine / place with mouse · 1–4 select · R/T recipes · F craft pick · G equip · E eat · F5 save',wraplength=700,padding=12).pack(anchor='w')
    toolbar=ttk.Frame(window,padding=12);toolbar.pack(fill='x')
    ttk.Label(window,textvariable=status,wraplength=700,padding=12).pack(anchor='w')
    state={'project':None,'future':None}
    worker=ThreadPoolExecutor(max_workers=1)
    buttons=[]
    def submit(fn,success):
        if state['future'] is not None:return
        for button in buttons:button.state(['disabled'])
        future=worker.submit(fn);state['future']=future
        def poll():
            if not future.done():window.after(80,poll);return
            state['future']=None
            for button in buttons:button.state(['!disabled'])
            try:success(future.result())
            except (OSError,ValueError,subprocess.SubprocessError) as error:status.set(str(error))
        window.after(80,poll)
    def selected(project):
        state['project']=project
        world=read(project);title.set(f'{world.name} · {TEMPLATES[world.kind]} · seed {world.seed}')
        status.set('World validated. Play will resume its project-local save.')
    def new():
        parent=filedialog.askdirectory(parent=window)
        if not parent:return
        name=simpledialog.askstring('World name','Name the new world',parent=window)
        if not name:return
        try:
            mode=kind.get();number=int(seed.get());rain=weather.get() and mode=='surface'
            decode(World(name,mode,number,rain).encode())
        except ValueError as error:status.set(str(error));return
        submit(lambda:create(parent,name,mode,number,rain,build),selected)
    def opening():
        path=filedialog.askopenfilename(parent=window,filetypes=[('Survival world','*.ksurvival')])
        if not path:return
        project=Path(path).absolute()
        def validate():
            run(build,project);return project
        submit(validate,selected)
    def launch(action):
        project=state['project']
        if project is None:status.set('Create or open a world first.');return
        def task():
            run(build,project,'validate',renderer)
            run(build,project,action,renderer)
            if action=='play':run(build,project,'validate',renderer)
            return {'validate':'Native world and save validated.','play':'Game closed; native save checked.',
                    'smoke':'Fixed-seed native regression passed; your save was untouched.'}[action]
        submit(task,status.set)
    for label,fn in [('New',new),('Open',opening),('Validate',lambda:launch('validate')),
                     ('Regression smoke',lambda:launch('smoke')),('Play / Resume',lambda:launch('play'))]:
        button=ttk.Button(toolbar,text=label,command=fn);button.pack(side='left',padx=4);buttons.append(button)
    def close():
        if state['future'] is not None:status.set('Close the native game before closing this workbench.');return
        worker.shutdown(wait=False);window.destroy()
    window.protocol('WM_DELETE_WINDOW',close);window.mainloop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,required=True)
    parser.add_argument('--renderer',default='auto',choices=('auto','metal','vulkan'))
    args=parser.parse_args()
    try:gui(args.build,args.renderer)
    except (OSError,ValueError) as error:parser.exit(1,str(error)+'\n')
