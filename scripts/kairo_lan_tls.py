"""Authenticated private-network transport for the loopback co-op runtime."""

import asyncio
import hmac
import os
from pathlib import Path
import queue
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading

HOSTNAME = 'kairo-private-lan'


def identity():
    """Use the host's OpenSSL tool to create a short-lived per-invitation identity."""
    openssl = shutil.which('openssl')
    if not openssl and os.name == 'nt':
        git_openssl = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Git/usr/bin/openssl.exe'
        if git_openssl.is_file():
            openssl = str(git_openssl)
    if not openssl:
        raise RuntimeError('Encrypted LAN hosting requires the OpenSSL command-line tool.')
    with tempfile.TemporaryDirectory(prefix='kairo-lan-identity-') as directory:
        root = Path(directory)
        config, cert, key = (root / name for name in ('req.cnf', 'cert.pem', 'key.pem'))
        config.write_text(
            '[req]\nprompt = no\ndistinguished_name = subject\nx509_extensions = extensions\n'
            '[subject]\nCN = ' + HOSTNAME + '\n'
            '[extensions]\nsubjectAltName = DNS:' + HOSTNAME + '\n'
            'basicConstraints = critical,CA:TRUE\n'
            'keyUsage = critical,digitalSignature,keyCertSign\n'
            'extendedKeyUsage = serverAuth\n', encoding='ascii')
        result = subprocess.run(
            [openssl, 'req', '-new', '-x509', '-newkey', 'ec', '-pkeyopt',
             'ec_paramgen_curve:prime256v1', '-nodes', '-sha256', '-days', '1',
             '-config', str(config), '-keyout', str(key), '-out', str(cert)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=10, check=False)
        if result.returncode:
            raise RuntimeError('Could not create the private LAN TLS identity.')
        return ssl.PEM_cert_to_DER_cert(cert.read_text(encoding='ascii')), key.read_bytes()


def server_context(root, certificate, key):
    cert_file, key_file = root / 'lan-cert.pem', root / 'lan-key.pem'
    cert_file.write_text(ssl.DER_cert_to_PEM_cert(certificate), encoding='ascii')
    with os.fdopen(os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(key)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.load_cert_chain(cert_file, key_file)
    return context


def client_context(certificate):
    context = ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(certificate))
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    return context


async def pump(reader, writer):
    while data := await reader.read(16384):
        writer.write(data)
        await writer.drain()


class Tunnel:
    """Forward one co-op peer, closing both sides when the match disconnects."""

    def __init__(self, bind, target, *, server_ssl=None, certificate=None):
        self.bind, self.target = bind, target
        self.server_ssl, self.certificate = server_ssl, certificate
        self.client_ssl = client_context(certificate) if certificate is not None else None
        self.started = queue.Queue(maxsize=1)
        self.thread = threading.Thread(target=self._thread, name='kairo-lan-tls')
        self.tasks = set()
        self.error = None

    async def _bridge(self, reader, writer):
        if self.tasks:
            writer.close()
            return
        task = asyncio.current_task()
        self.tasks.add(task)
        peer = None
        relays = []
        try:
            options = {}
            if self.client_ssl is not None:
                options = dict(ssl=self.client_ssl, server_hostname=HOSTNAME,
                               ssl_handshake_timeout=5, ssl_shutdown_timeout=1)
            upstream, peer = await asyncio.wait_for(asyncio.open_connection(*self.target, **options), timeout=6)
            if self.certificate is not None:
                observed = peer.get_extra_info('ssl_object').getpeercert(binary_form=True)
                if not hmac.compare_digest(observed, self.certificate):
                    raise ssl.SSLError('TLS certificate differs from the invitation.')
            relays = [asyncio.create_task(pump(reader, peer)), asyncio.create_task(pump(upstream, writer))]
            completed, _ = await asyncio.wait(relays, return_when=asyncio.FIRST_COMPLETED)
            for relay in completed:
                relay.result()
        except (OSError, TimeoutError) as error:
            if self.client_ssl is not None:
                self.error = error
        finally:
            for relay in relays:
                relay.cancel()
            await asyncio.gather(*relays, return_exceptions=True)
            for stream in (writer, peer):
                if stream is not None:
                    stream.close()
            self.tasks.discard(task)

    async def _serve(self):
        self.loop = asyncio.get_running_loop()
        self.stop = asyncio.Event()
        options = dict(ssl=self.server_ssl, ssl_handshake_timeout=5,
                       ssl_shutdown_timeout=1) if self.server_ssl is not None else {}
        try:
            server = await asyncio.start_server(self._bridge, *self.bind, family=socket.AF_INET,
                                                backlog=4, **options)
        except OSError as error:
            self.started.put(error)
            return
        async with server:
            self.started.put(server.sockets[0].getsockname()[1])
            await self.stop.wait()
        active = tuple(self.tasks)
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)

    def _thread(self):
        asyncio.run(self._serve())

    def __enter__(self):
        self.thread.start()
        result = self.started.get(timeout=8)
        if isinstance(result, OSError):
            self.thread.join()
            raise result
        self.port = result
        return self

    def __exit__(self, *_):
        self.loop.call_soon_threadsafe(self.stop.set)
        self.thread.join()
