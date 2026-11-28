#!/usr/bin/env python3
"""Specialized strategy and interactive-fiction projects, separate from .kproject.

The native KairoGameLab is the authority: every publication must pass its
parser and deterministic winning replay. The workbench never executes text
as code, invokes a shell, or overwrites an existing project implicitly.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

TEMPLATES = {
    'relay-defense': ('Tower Defense — Relay Defense', '''kairo-lab 1
kind defense
size 14 7
gold 12
lives 3
map
##############
#............#
#..P..P..P...#
#S==========E#
#...P..P..P..#
#............#
##############
waves 2
wave 6 3 2
wave 8 5 2
replay 9
build 3 2
build 6 2
build 9 2
start
tick 100
upgrade 3 2
upgrade 6 2
start
tick 150
'''),
    'resource-relay': ('Strategy — Resource Relay', '''kairo-lab 1
kind strategy
size 10 6
goal 6
map
##########
#B..#...R#
#U..#....#
#...#....#
#...U....#
##########
replay 3
move 0 2 1
gather 1 8 1
tick 100
'''),
    'mining-colony': ('Strategy — Mining Colony', '''kairo-lab 1
kind strategy
size 12 7
goal 12
map
############
#B..#.....R#
#U..#......#
#...#......#
#...U......#
#.........R#
############
replay 5
move 0 2 1
gather 1 10 1
tick 250
gather 1 10 5
tick 250
'''),
    'keeper-quest': ('Narrative RPG — The Keeper', '''kairo-lab 1
kind story
objectives 3
objective accept -
objective find accept
objective return find
entry village
nodes 3
node village "THE KEEPER NEEDS A CRYSTAL" 2
choice "ENTER THE CAVE" cave - accept
choice "RETURN THE CRYSTAL" reward find return
node cave "A CRYSTAL GLOWS IN THE DARK" 2
choice "TAKE CRYSTAL" village accept find
choice "GO BACK" village - -
node reward "THE KEEPER THANKS YOU" 1
choice "FINISH QUEST" - return -
replay 4
0 0 1 0
'''),
    'midnight-signal': ('Visual Novel — Midnight Signal', '''kairo-lab 1
kind story
objectives 3
objective listen -
objective decode listen
objective rescue decode
entry station
nodes 4
node station "A RADIO CALL BREAKS THE SILENCE" 2
choice "LISTEN TO THE SIGNAL" radio - listen
choice "LEAVE THE STATION" - - -
node radio "TWO FREQUENCIES OVERLAP" 2
choice "DECODE THE DISTRESS CALL" bridge listen decode
choice "RETURN TO STATION" station - -
node bridge "THE BRIDGE IS FLOODING" 2
choice "WARN THE CREW" safe decode rescue
choice "RETURN TO THE RADIO" radio - -
node safe "THE CREW IS SAFE AT LAST" 1
choice "FINISH THE STORY" - rescue -
replay 4
0 0 0 0
'''),
}
MAX_BYTES = 16384


def binary(build):
    build = Path(build).resolve(strict=True)
    path = build / 'Runtime/KairoPlayer' / ('KairoGameLab.exe' if os.name == 'nt' else 'KairoGameLab')
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError('Built KairoGameLab is missing: ' + str(path))
    return path


def read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.suffix != '.klab':
        raise ValueError('Choose an existing regular .klab document')
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES+1)
    if not data or len(data) > MAX_BYTES:
        raise ValueError('Invalid lab document size')
    return data


def command(host, document, renderer='auto', action='play'):
    if renderer == 'auto':
        renderer = 'metal' if sys.platform == 'darwin' else 'vulkan'
    if renderer not in ('metal','vulkan') or action not in ('play','smoke','validate'):
        raise ValueError('Specialized projects require Vulkan or Metal')
    args = [str(Path(host).resolve(strict=True)), '--project', str(Path(document).resolve(strict=True)),
            '--renderer', renderer]
    if action != 'play':
        args.append('--'+action)
    return args


def validate(host, document):
    result = subprocess.run(command(host, document, action='validate'), cwd=Path(document).parent,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace',
                            timeout=30)
    if result.returncode or 'Native authored lab validation passed' not in result.stdout:
        raise ValueError('Native validation rejected the document: '+result.stdout[-4000:])
    return result.stdout.strip()


def create(key, parent, name, host):
    from kairo_hub_core import project_name
    parent = Path(parent).resolve(strict=True)
    root = parent / project_name(name)
    data = TEMPLATES[key][1].encode('ascii')
    root.mkdir()
    try:
        project = root / 'Project.klab'
        with project.open('xb') as stream:
            stream.write(data)
        validate(host, project)
        return project
    except BaseException:
        # Only remove our own reserved document; no recursive deletion.
        (root / 'Project.klab').unlink(missing_ok=True)
        root.rmdir()
        raise


def publish(host, project, baseline, data):
    project = Path(project)
    if not data or len(data)>MAX_BYTES or read(project)!=baseline:
        raise ValueError('Document is oversized or changed on disk; reopen before publishing')
    fd, name = tempfile.mkstemp(suffix='.klab', dir=project.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        validate(host, temporary)
        if read(project)!=baseline:
            raise ValueError('Document changed during validation')
        os.replace(temporary,project)
    finally:
        temporary.unlink(missing_ok=True)


def gui(build, renderer):
    import tkinter as tk
    from tkinter import ttk, filedialog, simpledialog, messagebox
    host=binary(build)
    window=tk.Tk();window.title('Kairo • Specialized Project Workbench');window.geometry('920x680')
    window.minsize(620,440);window.columnconfigure(0,weight=1);window.rowconfigure(2,weight=1)
    title=tk.StringVar(value='No project open');status=tk.StringVar(value='Create or open a strategy, story or tower-defense project.')
    choices={label:key for key,(label,_) in TEMPLATES.items()}
    selection=tk.StringVar(value=next(iter(choices)))
    toolbar=ttk.Frame(window,padding=10);toolbar.grid(row=0,column=0,sticky='ew')
    ttk.Combobox(toolbar,textvariable=selection,values=list(choices),state='readonly',width=32).pack(side='left')
    ttk.Label(window,textvariable=title,padding=(10,0)).grid(row=1,column=0,sticky='w')
    editor=tk.Text(window,wrap='none',font=('Courier',11),undo=True)
    editor.grid(row=2,column=0,sticky='nsew',padx=10,pady=8)
    footer=ttk.Frame(window,padding=10);footer.grid(row=3,column=0,sticky='ew')
    ttk.Label(window,textvariable=status,wraplength=850,padding=10).grid(row=4,column=0,sticky='ew')
    worker=ThreadPoolExecutor(max_workers=1);state={'project':None,'baseline':None,'future':None}
    buttons=[]
    def load(path):
        baseline=read(path)
        state.update(project=path,baseline=baseline)
        editor.delete('1.0','end');editor.insert('1.0',baseline.decode('ascii'))
        title.set(str(path));status.set('Edit the authored document, then Validate & Save.')
    def submit(function,success):
        if state['future'] is not None:
            return
        for button in buttons:button.state(['disabled'])
        editor.configure(state='disabled')
        future=worker.submit(function);state['future']=future
        def poll():
            if not future.done():window.after(60,poll);return
            state['future']=None;editor.configure(state='normal')
            for button in buttons:button.state(['!disabled'])
            try:success(future.result())
            except (OSError,ValueError,subprocess.SubprocessError) as error:status.set(str(error))
        window.after(60,poll)
    def new():
        parent=filedialog.askdirectory(parent=window)
        if not parent:return
        name=simpledialog.askstring('Project name','Name the new project',parent=window)
        if name:
            key=choices[selection.get()]
            submit(lambda:create(key,parent,name,host),load)
    def opening():
        path=filedialog.askopenfilename(parent=window,filetypes=[('Kairo Lab','*.klab')])
        if path:
            try:
                selected=Path(path)
                read(selected)
                load(selected.resolve(strict=True))
            except (ValueError,OSError) as error:status.set(str(error))
    def save():
        project=state['project']
        if project is None:return
        try:data=editor.get('1.0','end-1c').encode('ascii')
        except UnicodeError:status.set('Use ASCII document text');return
        baseline=state['baseline']
        def saved(_):
            state['baseline']=data;status.set('Native replay validated; saved.')
        submit(lambda:publish(host,project,baseline,data),saved)
    def launch(action):
        project=state['project']
        if project is None:return
        if editor.get('1.0','end-1c')!=state['baseline'].decode('ascii'):
            status.set('Validate & Save before running the project.');return
        if action=='play' and not messagebox.askyesno('Play project','Launch native game?',parent=window):return
        def task():
            validate(host,project)
            args=command(host,project,renderer,action)
            with tempfile.TemporaryFile() as log:
                result=subprocess.run(args,cwd=project.parent,stdout=log,stderr=subprocess.STDOUT,
                                      timeout=180 if action=='smoke' else None)
                log.seek(0,2);log.seek(max(0,log.tell()-4096))
                output=log.read().decode('utf-8','replace')
            if result.returncode or (action=='smoke' and 'Native game lab objective and image-change gate passed' not in output):
                raise ValueError('Native run failed: '+output)
            return 'Native smoke passed.' if action=='smoke' else 'Game closed.'
        submit(task,status.set)
    for frame,label,fn in ((toolbar,'New',new),(toolbar,'Open…',opening),(footer,'Validate & Save',save),
                           (footer,'Native Smoke',lambda:launch('smoke')),(footer,'Play',lambda:launch('play'))):
        button=ttk.Button(frame,text=label,command=fn);button.pack(side='left',padx=4);buttons.append(button)
    def close():
        if state['future'] is not None:status.set('Close the running game or wait for the active operation.');return
        worker.shutdown(wait=False);window.destroy()
    window.protocol('WM_DELETE_WINDOW',close);window.mainloop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,required=True)
    parser.add_argument('--renderer',default='auto',choices=('auto','metal','vulkan'))
    args=parser.parse_args()
    try:gui(args.build,args.renderer)
    except (OSError,ValueError) as error:parser.exit(1,str(error)+'\n')
