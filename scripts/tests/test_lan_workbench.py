"""Exercise the real native server and two native clients on a private interface."""
import ipaddress
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from kairo_lan_workbench import Invite, PRIVATE, prepare, play
from kairo_multiplayer_workbench import binaries, clean_env

BUILD=Path(sys.argv.pop(1)).resolve(strict=True)

def private_interface():
    # Select only an address actually assigned to this host. UDP connect here
    # performs local route selection; no application datagrams are transmitted.
    candidates=set()
    try:
        candidates.update(x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET))
    except OSError:pass
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(('10.255.255.254',9))
            candidates.add(probe.getsockname()[0])
        except OSError:pass
    for address in sorted(candidates):
        if not any(ipaddress.IPv4Address(address) in network for network in PRIVATE):continue
        with socket.socket() as listener:
            try:
                listener.bind((address,0))
                return address,listener.getsockname()[1]
            except OSError:pass
    raise RuntimeError('Native LAN qualification requires a private interface')

class NativeLANTests(unittest.TestCase):
    def test_invitation_policy(self):
        invitation,own=prepare('192.168.1.10',39500)
        self.assertEqual(Invite.parse(invitation.encode()),invitation)
        self.assertNotEqual(own.ticket,invitation.ticket)
        for endpoint in ['127.0.0.1','0.0.0.0','8.8.8.8','172.32.0.1','192.168.01.1','localhost','::1']:
            with self.subTest(endpoint=endpoint),self.assertRaises(ValueError):
                prepare(endpoint,39500)
        for port in [0,65536,True]:
            with self.assertRaises(ValueError):prepare('10.0.0.1',port)
        with self.assertRaises(ValueError):Invite.parse('kairo-lan-v1:10.0.0.1:39500:bad')

    def test_native_address_and_ticket_rejection(self):
        server,_=binaries(BUILD,True)
        clean=clean_env()
        for args in [('lan-server','0.0.0.0','39500'),
                     ('lan-server','8.8.8.8','39500'),
                     ('lan-server','192.168.1.10','39500'),
                     ('client','39500','10.0.0.1'),
                     ('client','39500','8.8.8.8')]:
            result=subprocess.run([str(server),*args],env=clean,capture_output=True,text=True,timeout=8)
            self.assertNotEqual(result.returncode,0)
            self.assertNotIn('READY',result.stdout)

    def test_actual_private_interface_authority(self):
        address,port=private_interface()
        invite,own=prepare(address,port)
        listening=threading.Event()
        cancel=threading.Event()
        with ThreadPoolExecutor(max_workers=2) as pool:
            host=pool.submit(play,BUILD,invite,own,'auto',cancel,
                             lambda msg:listening.set() if msg.startswith('Host listening') else None,True)
            try:
                self.assertTrue(listening.wait(12),'LAN server never announced readiness')
                with socket.create_connection((address,port),timeout=5) as clear:
                    clear.sendall(b'plaintext test message\n')
                    try:
                        self.assertEqual(clear.recv(32),b'')
                    except ConnectionResetError:
                        pass
                other,_=prepare(address,port)
                wrong=replace(invite,certificate=other.certificate)
                with self.assertRaisesRegex(RuntimeError,'invitation verification failed'):
                    pool.submit(play,BUILD,wrong,None,'auto',cancel,lambda _:None,True).result(timeout=12)
                remote=pool.submit(play,BUILD,invite,None,'auto',cancel,lambda _:None,True)
                self.assertEqual(remote.result(timeout=45),'Native LAN snapshots verified.')
                self.assertEqual(host.result(timeout=45),'Native LAN snapshots verified.')
            finally:cancel.set()
        print('Actual private IPv4 TLS session: plaintext and wrong certificates rejected; both clients verified all six turns.')

if __name__=='__main__':unittest.main()
