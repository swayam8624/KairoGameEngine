#!/usr/bin/env python3
"""Launch two native graphical players in a protected local co-op match.

The C++ server remains the sole state authority. This supervisor does not
simulate gameplay, accept arbitrary commands or expose a network listener
beyond the existing loopback transport. A private temporary directory owns
the session listing, credentials and process logs for this one match.
"""
import argparse
import os
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import tempfile
import threading
import time

from kairo_matchmaking import Directory

NAMES=('KairoCoopLab','KairoCoopClient')
SUCCESS='Both graphical clients reached the same authoritative victory and changed actual native captures'
HEADLESS_SUCCESS='Both headless native clients agreed on all authoritative turns'


def binaries(build,headless=False):
    root=Path(build).resolve(strict=True)/'Runtime/KairoPlayer'
    paths=tuple(root/(name+('.exe' if os.name=='nt' else '')) for name in (NAMES[:1] if headless else NAMES))
    for path in paths:
        if path.is_symlink() or not path.is_file() or not os.access(path,os.X_OK):
            raise ValueError('Missing native multiplayer host: '+str(path))
    return (paths[0],paths[0]) if headless else paths


def clean_env():
    return {k:v for k,v in os.environ.items()
            if k not in ('KAIRO_COOP_SEAT0','KAIRO_COOP_SEAT1','KAIRO_COOP_TICKET')}


def ready(server,cancel):
    lines=queue.Queue(maxsize=1)
    threading.Thread(target=lambda:lines.put(server.stdout.readline()),daemon=True).start()
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        if cancel.is_set():raise InterruptedError('Match cancelled')
        try:line=lines.get(timeout=.1).split()
        except queue.Empty:continue
        if len(line)==2 and line[0]=='READY' and line[1].isdigit() and 1<=int(line[1])<=65535:
            return int(line[1])
        raise RuntimeError('Invalid native server announcement')
    raise TimeoutError('Native server did not announce its port')


def stop(process):
    if process.poll() is None:
        try:process.kill()
        except ProcessLookupError:pass
    process.wait(timeout=5)


def run(build,renderer='auto',smoke=False,cancel=None,notify=lambda _:None,headless=False):
    if headless and not smoke:raise ValueError('Headless mode is regression only')
    if renderer=='auto':renderer='metal' if sys.platform=='darwin' else 'vulkan'
    if renderer not in ('metal','vulkan'):raise ValueError('Multiplayer requires Metal or Vulkan')
    server_binary,client_binary=binaries(build,headless)
    cancel=cancel or threading.Event()
    env=clean_env()
    tickets=tuple(secrets.token_hex(32) for _ in range(2))
    with tempfile.TemporaryDirectory(prefix='kairo-local-match-') as temporary:
        root=Path(temporary)
        directory=Directory(root/'sessions.db')
        server=None
        clients=[]
        members=[]
        session=None
        paths=[root/f'player-{i+1}.log' for i in range(2)]
        server_error=root/'server.log'
        try:
            with server_error.open('w',encoding='utf-8') as log:
                server=subprocess.Popen([str(server_binary),'server'],cwd=root,
                    stdout=subprocess.PIPE,stderr=log,text=True,
                    env=dict(env,KAIRO_COOP_SEAT0=tickets[0],KAIRO_COOP_SEAT1=tickets[1]))
            port=ready(server,cancel)
            session=directory.create('Local-Coop',port,tickets=tickets,ttl=25)
            listing=directory.list()
            if len(listing)!=1 or listing[0]['id']!=session['id'] or not listing[0]['protected']:
                raise RuntimeError('Protected session discovery failed')
            for slot,path in enumerate(paths):
                if cancel.is_set():raise InterruptedError('Match cancelled')
                member=directory.join(session['id'],f'player-{slot+1}',require_protected=True)
                members.append(member)
                if member['seat']!=slot or member['port']!=port or member['token']!=tickets[slot]:
                    raise RuntimeError('Unexpected native seat assignment')
                args=[str(client_binary),str(port),'--renderer',renderer]
                if headless:args=[str(client_binary),'client',str(port)]
                elif smoke:args.append('--smoke')
                with path.open('w',encoding='utf-8') as output:
                    clients.append(subprocess.Popen(args,cwd=root,stdout=output,stderr=subprocess.STDOUT,
                        env=dict(env,KAIRO_COOP_TICKET=member['token'])))
            notify('Both native clients launched. Switch windows for each turn.')
            deadline=time.monotonic()+100 if smoke else None
            while True:
                if cancel.wait(.1):raise InterruptedError('Match cancelled')
                codes=[client.poll() for client in clients]
                if any(code not in (None,0) for code in codes):
                    raise RuntimeError('Native co-op client failed')
                if server.poll() not in (None,0):
                    raise RuntimeError('Authoritative server failed or a turn timed out')
                if smoke and deadline is not None and time.monotonic()>deadline:
                    raise TimeoutError('Native two-client smoke timed out')
                if smoke and all(code==0 for code in codes):break
                if not smoke and any(code==0 for code in codes):
                    # A closed player window ends this local supervised match.
                    # The other client must not be left indefinitely waiting.
                    return 'Local match closed.'
            out=server.stdout.read() if server.poll() is not None else server.communicate(timeout=10)[0]
            if server.returncode or out.strip()!='SERVER 6 7 1 7 5 1':
                raise RuntimeError('Authoritative final snapshot mismatch')
            prefix='' if headless else 'COOP '
            expected=[f'{prefix}TURN {t} {1+t} 1 {1+t} 5 {int(t==6)}' for t in range(1,7)]
            for slot,path in enumerate(paths):
                lines=[line for line in path.read_text(encoding='utf-8',errors='replace').splitlines()
                       if line.startswith(('SLOT ','TURN ') if headless else ('COOP ',))]
                tail=[] if headless else ['COOP CAPTURE PASS']
                if lines!=[f'{prefix}SLOT {slot}',*expected,*tail]:
                    raise RuntimeError('Native client snapshots or capture differ')
            return HEADLESS_SUCCESS if headless else SUCCESS
        except InterruptedError:
            return 'Local match cancelled.'
        except (OSError,RuntimeError,subprocess.SubprocessError) as error:
            diagnostics=[]
            for path in [server_error,*paths]:
                if path.exists():
                    with path.open('rb') as stream:
                        stream.seek(0,2);stream.seek(max(0,stream.tell()-4096))
                        diagnostics.append(path.name+': '+stream.read().decode('utf-8','replace'))
            raise RuntimeError(str(error)+'\n'+'\n'.join(diagnostics)) from error
        finally:
            for client in clients:stop(client)
            if server is not None:
                stop(server)
                server.stdout.close()
            for member in members:directory.leave(member['token'])
            if session is not None:directory.close(session['id'],session['owner'])


def gui(build,renderer):
    import tkinter as tk
    from tkinter import ttk
    binaries(build)
    window=tk.Tk();window.title('Kairo • Local Multiplayer');window.geometry('740x400')
    window.minsize(560,320)
    status=tk.StringVar(value='Start a protected local match or run the native regression.')
    ttk.Label(window,text='CO-OP RELAY',font=('Helvetica',20,'bold'),padding=16).pack(anchor='w')
    ttk.Label(window,text='Two players, two windows, one authoritative game.\nUse arrows to move or Space to wait. Each player submits one turn.\nSwitch between P1 and P2 windows; reach both goal cells to win.\nThe server waits up to 30 seconds for each input. Esc closes a player.',
              wraplength=680,padding=16).pack(anchor='w')
    ttk.Label(window,text='Local device only • Metal / Vulkan • No Internet matchmaking',
              padding=12).pack(anchor='w')
    bar=ttk.Frame(window,padding=12);bar.pack(fill='x')
    ttk.Label(window,textvariable=status,wraplength=680,padding=12).pack(anchor='w')
    messages=queue.Queue()
    state={'thread':None,'cancel':None,'closing':False}
    def start(smoke):
        if state['thread'] is not None:return
        state['cancel']=threading.Event()
        def worker():
            try:messages.put(('done',run(build,renderer,smoke,state['cancel'],lambda m:messages.put(('status',m)))))
            except Exception as error:messages.put(('done',str(error)[-3000:]))
        thread=threading.Thread(target=worker)
        state['thread']=thread
        play.state(['disabled']);test.state(['disabled']);cancel.state(['!disabled'])
        status.set('Starting local authoritative server…');thread.start()
    def request_cancel():
        if state['cancel'] is not None:state['cancel'].set()
    def poll():
        try:
            while True:
                kind,message=messages.get_nowait()
                status.set(message)
                if kind=='done':
                    state['thread'].join();state.update(thread=None,cancel=None)
                    play.state(['!disabled']);test.state(['!disabled']);cancel.state(['disabled'])
                    if state['closing']:window.destroy();return
        except queue.Empty:pass
        window.after(80,poll)
    def close():
        if state['thread'] is None:window.destroy()
        else:
            state['closing']=True;request_cancel();status.set('Closing all local game processes…')
    play=ttk.Button(bar,text='Play local match',command=lambda:start(False));play.pack(side='left',padx=4)
    test=ttk.Button(bar,text='Native regression',command=lambda:start(True));test.pack(side='left',padx=4)
    cancel=ttk.Button(bar,text='Cancel match',command=request_cancel);cancel.pack(side='left',padx=4);cancel.state(['disabled'])
    window.protocol('WM_DELETE_WINDOW',close);window.after(80,poll);window.mainloop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',required=True,type=Path)
    parser.add_argument('--renderer',default='auto',choices=('auto','metal','vulkan'))
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--headless-regression',action='store_true')
    args=parser.parse_args()
    try:
        if args.headless_regression:print(run(args.build,args.renderer,True,headless=True))
        elif args.smoke:print(run(args.build,args.renderer,True))
        else:gui(args.build,args.renderer)
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as error:
        parser.exit(1,str(error)+'\n')
