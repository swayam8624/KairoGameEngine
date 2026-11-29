#!/usr/bin/env python3
"""Encrypted private LAN invitations and native co-op supervision."""
import argparse
import base64
from contextlib import ExitStack
from dataclasses import dataclass, field
import ipaddress
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time

from kairo_multiplayer_workbench import binaries, clean_env, ready, stop
from kairo_lan_tls import Tunnel, identity, server_context

PRIVATE = tuple(ipaddress.IPv4Network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))


@dataclass(frozen=True)
class Invite:
    address: str
    port: int
    ticket: str = field(repr=False)
    certificate: bytes = field(repr=False)

    def __post_init__(self):
        address=ipaddress.IPv4Address(self.address)
        if str(address)!=self.address or not any(address in network for network in PRIVATE):
            raise ValueError('Use an explicit RFC1918 private IPv4 address')
        if type(self.port) is not int or not 1<=self.port<=65535:
            raise ValueError('Port must be 1–65535')
        if not isinstance(self.ticket,str) or not re.fullmatch(r'[0-9a-f]{64}',self.ticket):
            raise ValueError('Expected a 64-character lowercase hexadecimal seat ticket')
        if not isinstance(self.certificate,bytes) or not 1<=len(self.certificate)<=2048:
            raise ValueError('Invalid LAN invitation certificate')

    def encode(self):
        certificate=base64.b64encode(self.certificate).decode('ascii')
        return f'kairo-lan-v2:{self.address}:{self.port}:{self.ticket}:{certificate}'

    @classmethod
    def parse(cls,text):
        if len(text)>3000:raise ValueError('LAN invitation is too long')
        parts=text.strip().split(':')
        if len(parts)!=5 or parts[0]!='kairo-lan-v2' or not re.fullmatch(r'[1-9][0-9]{0,4}',parts[2]):
            raise ValueError('Invalid Kairo LAN invitation')
        return cls(parts[1],int(parts[2]),parts[3],base64.b64decode(parts[4],validate=True))


@dataclass(frozen=True)
class HostSeat:
    ticket: str = field(repr=False)
    key: bytes = field(repr=False)


def prepare(address,port):
    ticket=secrets.token_hex(32)
    Invite(address,port,ticket,b'\x00')  # Reject invalid endpoints before creating keys.
    certificate,key=identity()
    own=secrets.token_hex(32)
    if own==ticket:raise RuntimeError('Duplicate random seat credential')
    return Invite(address,port,ticket,certificate),HostSeat(own,key)


def play(build,invite,own=None,renderer='auto',cancel=None,notify=lambda _:None,headless=False):
    if renderer=='auto':renderer='metal' if sys.platform=='darwin' else 'vulkan'
    if renderer not in ('metal','vulkan'):raise ValueError('LAN requires Metal or Vulkan')
    if own is not None and (not isinstance(own,HostSeat) or not re.fullmatch(r'[0-9a-f]{64}',own.ticket) or own.ticket==invite.ticket):
        raise ValueError('Invalid host seat')
    server_binary,client_binary=binaries(build,headless)
    cancel=cancel or threading.Event()
    env=clean_env()
    server=None
    client=None
    with tempfile.TemporaryDirectory(prefix='kairo-lan-') as tmp, ExitStack() as stack:
        root=Path(tmp)
        try:
            if cancel.is_set():return 'LAN match cancelled.'
            if own is not None:
                with (root/'server.log').open('w',encoding='utf-8') as error:
                    server=subprocess.Popen([str(server_binary),'server'],
                        cwd=root,stdout=subprocess.PIPE,stderr=error,text=True,
                        env=dict(env,KAIRO_COOP_SEAT0=own.ticket,KAIRO_COOP_SEAT1=invite.ticket))
                port=ready(server,cancel)
                context=server_context(root,invite.certificate,own.key)
                stack.enter_context(Tunnel((invite.address,invite.port),('127.0.0.1',port),server_ssl=context))
                notify('Host listening. Other player may join now; admission expires after 25 seconds.')
            else:
                tunnel=stack.enter_context(Tunnel(('127.0.0.1',0),(invite.address,invite.port),certificate=invite.certificate))
                port=tunnel.port
            args=[str(client_binary),str(port),'--renderer',renderer]
            if headless:args=[str(client_binary),'client',str(port)]
            with (root/'client.log').open('w',encoding='utf-8') as output:
                client=subprocess.Popen(args,cwd=root,stdout=output,stderr=subprocess.STDOUT,
                    env=dict(env,KAIRO_COOP_TICKET=own.ticket if own is not None else invite.ticket))
            notify('Native client started. Use arrows to move, Space to wait, Escape to close.')
            while client.poll() is None:
                if cancel.wait(.1):return 'LAN match cancelled.'
                if server is not None and server.poll() not in (None,0):
                    raise RuntimeError('LAN authority failed or admission/turn timed out')
            if client.returncode:
                if own is None and tunnel.error is not None:
                    raise RuntimeError('Encrypted LAN connection or invitation verification failed') from tunnel.error
                raise RuntimeError('Native LAN client failed')
            if headless:
                lines=(root/'client.log').read_text(encoding='utf-8').splitlines()
                expected=[f'TURN {t} {1+t} 1 {1+t} 5 {int(t==6)}' for t in range(1,7)]
                if lines!=[f'SLOT {0 if own is not None else 1}',*expected]:
                    raise RuntimeError('LAN native snapshots differ')
                if server is not None:
                    out,_=server.communicate(timeout=10)
                    if server.returncode or out.strip()!='SERVER 6 7 1 7 5 1':
                        raise RuntimeError('LAN final authority state differs')
                return 'Native LAN snapshots verified.'
            return 'LAN match closed.'
        except InterruptedError:
            return 'LAN match cancelled.'
        finally:
            if client is not None:stop(client)
            if server is not None:
                stop(server)
                server.stdout.close()


def gui(build,renderer):
    import tkinter as tk
    from tkinter import ttk,messagebox
    binaries(build)
    root=tk.Tk();root.title('Kairo • Trusted LAN Co-op');root.geometry('760x460')
    root.minsize(620,400)
    address=tk.StringVar();port=tk.StringVar(value='39500')
    invitation=tk.StringVar();status=tk.StringVar(value='Prepare an invitation, or paste one from the host.')
    state={'prepared':None,'worker':None,'cancel':None,'closing':False}
    messages=queue.Queue()
    ttk.Label(root,text='TRUSTED LAN CO-OP',font=('Helvetica',20,'bold'),padding=12).pack(anchor='w')
    ttk.Label(root,text='Encrypted private IPv4 only. Share invitations privately on a trusted network. Prepare and share before starting; join within 25 seconds.',wraplength=700,padding=12).pack(anchor='w')
    fields=ttk.Frame(root,padding=12);fields.pack(fill='x')
    ttk.Label(fields,text='Host private IPv4').pack(side='left')
    ttk.Entry(fields,textvariable=address,width=18).pack(side='left',padx=5)
    ttk.Label(fields,text='Port').pack(side='left')
    ttk.Entry(fields,textvariable=port,width=8).pack(side='left',padx=5)
    ttk.Label(root,text='Invitation (secret)',padding=(12,4)).pack(anchor='w')
    entry=ttk.Entry(root,textvariable=invitation,show='*');entry.pack(fill='x',padx=12)
    bar=ttk.Frame(root,padding=12);bar.pack(fill='x')
    ttk.Label(root,textvariable=status,wraplength=700,padding=12).pack(anchor='w')
    buttons=[]
    def prepare_invite():
        try:
            state['prepared']=prepare(address.get(),int(port.get()))
            invitation.set(state['prepared'][0].encode())
            status.set('Invitation prepared. Copy and share privately before starting host.')
        except (ValueError,OSError) as error:status.set(str(error))
    def copy():
        if state['prepared'] is None:status.set('Prepare a host invitation first.');return
        root.clipboard_clear();root.clipboard_append(state['prepared'][0].encode())
        status.set('Secret invitation copied; share only with the intended player.')
    def launch(host):
        if state['worker'] is not None:return
        try:
            if host:
                if state['prepared'] is None:raise ValueError('Prepare a fresh invitation first')
                invite,own=state['prepared']
                if invite.address!=address.get() or invite.port!=int(port.get()):
                    raise ValueError('Host endpoint changed; prepare a fresh invitation')
            else:invite,own=Invite.parse(invitation.get()),None
        except ValueError as error:status.set(str(error));return
        if not messagebox.askyesno('Trusted LAN','Start an encrypted match on your trusted private network?',parent=root):return
        # Never reuse an invitation on a new host process.
        state['prepared']=None
        invitation.set('')
        state['cancel']=threading.Event()
        for button in buttons:button.state(['disabled'])
        cancel_button.state(['!disabled'])
        def worker():
            try:result=play(build,invite,own,renderer,state['cancel'],lambda m:messages.put(('status',m)))
            except Exception as error:result=str(error)
            messages.put(('done',result))
        thread=threading.Thread(target=worker)
        state['worker']=thread;thread.start()
    def cancel():
        if state['cancel'] is not None:state['cancel'].set()
    def close():
        if state['worker'] is None:root.destroy()
        else:state['closing']=True;cancel()
    def poll():
        try:
            while True:
                kind,message=messages.get_nowait();status.set(message)
                if kind=='done':
                    state['worker'].join();state.update(worker=None,cancel=None)
                    for button in buttons:button.state(['!disabled'])
                    cancel_button.state(['disabled'])
                    if state['closing']:root.destroy();return
        except queue.Empty:pass
        root.after(80,poll)
    for label,fn in [('Prepare',prepare_invite),('Copy invite',copy),('Start host',lambda:launch(True)),('Join',lambda:launch(False))]:
        button=ttk.Button(bar,text=label,command=fn);button.pack(side='left',padx=3);buttons.append(button)
    cancel_button=ttk.Button(bar,text='Cancel',command=cancel);cancel_button.pack(side='left');cancel_button.state(['disabled'])
    root.protocol('WM_DELETE_WINDOW',close);root.after(80,poll);root.mainloop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,required=True)
    parser.add_argument('--renderer',default='auto',choices=('auto','metal','vulkan'))
    args=parser.parse_args()
    try:gui(args.build,args.renderer)
    except (ValueError,OSError,RuntimeError) as error:parser.exit(1,str(error)+'\n')
