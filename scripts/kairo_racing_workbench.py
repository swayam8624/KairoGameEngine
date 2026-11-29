#!/usr/bin/env python3
"""Create an editable first-party race and explicitly launch the native host."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from kairo_hub_core import ROOT, project_name, sample_files, descriptor

EXE = 'KairoRacingGame' + ('.exe' if os.name == 'nt' else '')


def binary(build):
    path = Path(build).resolve(strict=True) / 'Samples/KairoRacingGame' / EXE
    if not path.is_file() or path.is_symlink() or not os.access(path, os.X_OK):
        raise ValueError('Native racing host unavailable in the chosen build')
    return path


def command(host, project, action='play', renderer='auto'):
    if action not in ('validate','play','smoke') or renderer not in ('auto','metal','vulkan','d3d12','opengl'):
        raise ValueError('Unknown racing action or renderer')
    args = [str(host), str(descriptor(project)), '--renderer', renderer]
    if action == 'validate':
        args.append('--validate')
    elif action == 'smoke':
        args.append('--drive-smoke')
    return args


def run(host, project, action='validate', renderer='auto'):
    with tempfile.TemporaryFile() as log:
        result = subprocess.run(command(host, project, action, renderer), cwd=Path(project).parent,
                                stdout=log, stderr=subprocess.STDOUT,
                                timeout=None if action == 'play' else 120)
        log.seek(0,2)
        log.seek(max(0,log.tell()-8192))
        output=log.read().decode('utf-8','replace')
    required={'validate':('Native racing project validation passed.',),
              'smoke':('Native racing fixed-step movement passed.','KAIRO Racing native smoke passed'),
              'play':()}[action]
    if result.returncode or any(marker not in output for marker in required):
        raise ValueError('Native racing action failed: ' + output)
    return output


def create(parent, name, host, root=ROOT):
    parent=Path(parent).resolve(strict=True)
    source=Path(root).resolve(strict=True)/'Samples/CheckpointSprint'
    destination=parent/project_name(name)
    if destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError('Choose a project directory outside the source sample')
    files=sample_files(source)
    destination.mkdir()
    try:
        for file in files:
            target=destination/file.relative_to(source)
            target.parent.mkdir(parents=True,exist_ok=True)
            with file.open('rb') as stream,target.open('xb') as output:
                shutil.copyfileobj(stream,output)
        project=destination/'Project.kproject'
        text=project.read_text(encoding='utf-8')
        if text.count('name "Checkpoint Sprint"')!=1:
            raise ValueError('Unexpected starter descriptor')
        project.write_text(text.replace('name "Checkpoint Sprint"','name "'+project_name(name)+'"'),encoding='utf-8')
        # The editor's native project-owned Play contract requires this copy.
        target=destination/'Build/Development'/EXE
        target.parent.mkdir(parents=True)
        with Path(host).open('rb') as stream,target.open('xb') as output:
            shutil.copyfileobj(stream,output)
        target.chmod(0o755)
        run(host,project)
        return descriptor(project)
    except BaseException:
        shutil.rmtree(destination)
        raise


def gui(build,renderer):
    import tkinter as tk
    from tkinter import ttk,filedialog,simpledialog
    from kairo_hub_core import editor_command
    host=binary(build)
    window=tk.Tk()
    window.title('Kairo • Checkpoint Sprint')
    window.geometry('700x390')
    title=tk.StringVar(value='No project selected')
    status=tk.StringVar(value='Create an original checkpoint racing project or open an existing copy.')
    ttk.Label(window,text='CHECKPOINT SPRINT',font=('Helvetica',20,'bold'),padding=16).pack(anchor='w')
    ttk.Label(window,textvariable=title,wraplength=650,padding=12).pack(anchor='w')
    ttk.Label(window,text='W/S accelerate · A/D steer · Space brake · C camera · R reset',padding=12).pack(anchor='w')
    bar=ttk.Frame(window,padding=12);bar.pack(fill='x')
    ttk.Label(window,textvariable=status,wraplength=650,padding=12).pack(anchor='w')
    state={'project':None,'future':None}
    buttons=[]
    worker=ThreadPoolExecutor(max_workers=1)
    def submit(fn,success):
        if state['future'] is not None:return
        for button in buttons:button.state(['disabled'])
        future=worker.submit(fn);state['future']=future
        def poll():
            if not future.done():window.after(60,poll);return
            state['future']=None
            for button in buttons:button.state(['!disabled'])
            try:success(future.result())
            except (OSError,ValueError,subprocess.SubprocessError) as error:status.set(str(error))
        window.after(60,poll)
    def selected(path):
        state['project']=path;title.set(str(path));status.set('Native project ready.')
    def new():
        parent=filedialog.askdirectory(parent=window)
        if not parent:return
        name=simpledialog.askstring('Name','Name your race project',parent=window)
        if name:submit(lambda:create(parent,name,host),selected)
    def opening():
        path=filedialog.askopenfilename(parent=window,filetypes=[('Kairo project','*.kproject')])
        if path:
            def load():
                project=descriptor(path);run(host,project);return project
            submit(load,selected)
    def launch(action):
        project=state['project']
        if project is None:status.set('Create or open a race first.');return
        def task():
            if action=='edit':
                result=subprocess.run(editor_command(project,build,renderer),cwd=project.parent)
                if result.returncode:raise ValueError('Editor failed')
                return 'Editor closed.'
            run(host,project)
            run(host,project,action,renderer)
            return 'Native movement and capture passed.' if action=='smoke' else 'Race closed.'
        submit(task,status.set)
    for label,fn in [('New',new),('Open',opening),('Edit',lambda:launch('edit')),
                     ('Smoke',lambda:launch('smoke')),('Play',lambda:launch('play'))]:
        button=ttk.Button(bar,text=label,command=fn);button.pack(side='left',padx=4);buttons.append(button)
    def close():
        if state['future'] is not None:status.set('Close the running native tool before closing this workbench.');return
        worker.shutdown(wait=False);window.destroy()
    window.protocol('WM_DELETE_WINDOW',close);window.mainloop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,required=True)
    parser.add_argument('--renderer',default='auto',choices=('auto','metal','vulkan','d3d12','opengl'))
    args=parser.parse_args()
    try:gui(args.build,args.renderer)
    except (ValueError,OSError) as error:parser.exit(1,str(error)+'\n')
