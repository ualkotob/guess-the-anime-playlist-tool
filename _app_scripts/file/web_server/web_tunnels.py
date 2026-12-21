"""web_tunnels.py — ngrok / cloudflared tunnel discovery and launch helpers.

Split out of web_server.py: this module owns the public-URL exposure layer
(finding the tunnel programs and launching them as subprocesses).
The named-tunnel launchers are pure with respect to web_server's state — they return
``(process, public_url)`` and let web_server own the process refs / public_url,
rather than reaching back into that module's globals. A quick tunnel's address only
arrives once cloudflared prints it, so ``QuickTunnel`` reports it through a callback.
"""

import http.client
import json
import os
import random
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.request

from core.app_logging import log_warning


def _program_dir():
    return os.path.dirname(os.path.abspath(sys.argv[0]))


# ---------------------------------------------------------------------------
# Tunnel programs
# ---------------------------------------------------------------------------
def find_ngrok_cmd():
    """Return the ngrok command string if found, else None."""
    for candidate in [
        os.path.join(_program_dir(), 'ngrok.exe'),
        os.path.join(os.path.dirname(sys.executable), 'ngrok.exe'),
    ]:
        if os.path.isfile(candidate):
            return candidate
    return shutil.which('ngrok')


def find_cloudflared_cmd():
    """Return the cloudflared command string if found, else None."""
    for candidate in [
        os.path.join(_program_dir(), 'cloudflared.exe'),
        os.path.join(os.path.dirname(sys.executable), 'cloudflared.exe'),
    ]:
        if os.path.isfile(candidate):
            return candidate
    return shutil.which('cloudflared')


NGROK_CMD = find_ngrok_cmd()   # None if not found
CLOUDFLARED_CMD = find_cloudflared_cmd()   # None if not found; download_cloudflared() sets it


def ngrok_available():
    return NGROK_CMD is not None


def cloudflared_available():
    return CLOUDFLARED_CMD is not None


# Cloudflare's own Windows build, from its GitHub releases.
CLOUDFLARED_DOWNLOAD_URL = (
    'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe'
)
CLOUDFLARED_DOWNLOAD_PAGE = 'https://github.com/cloudflare/cloudflared/releases/latest'


def download_cloudflared(progress=None):
    """Download cloudflared next to this program and use it from now on; returns its path.

    ``progress(fraction)`` is called on this thread as the file arrives. Raises if the download fails,
    leaving no partial file behind.
    """
    global CLOUDFLARED_CMD
    import requests

    dest = os.path.join(_program_dir(), 'cloudflared.exe')
    partial = dest + '.part'
    try:
        with requests.get(CLOUDFLARED_DOWNLOAD_URL, stream=True, timeout=60) as response:
            response.raise_for_status()
            total = int(response.headers.get('content-length') or 0)
            received = 0
            with open(partial, 'wb') as file:
                for chunk in response.iter_content(chunk_size=1 << 16):
                    file.write(chunk)
                    received += len(chunk)
                    if progress and total:
                        progress(received / total)
        if total and received != total:
            raise OSError(f'The download stopped early ({received} of {total} bytes).')
        os.replace(partial, dest)
    except BaseException:
        try:
            os.remove(partial)
        except OSError:
            pass
        raise
    CLOUDFLARED_CMD = dest
    return dest


# ---------------------------------------------------------------------------
# Tunnel launch
# ---------------------------------------------------------------------------
def start_ngrok(domain, port):
    """Launch an ngrok tunnel for ``domain`` → ``port``.

    Returns ``(process, public_url)`` on success, or ``(None, None)`` if the
    ngrok binary could not be found (server stays local-only).
    """
    # Strip any protocol prefix the user may have pasted into config
    domain = domain.removeprefix('https://').removeprefix('http://').rstrip('/')
    # Resolve ngrok: prefer the exe dir (works inside a frozen .exe) then fall back to PATH
    try:
        process = subprocess.Popen(
            [NGROK_CMD, 'http', '--domain', domain, str(port)],  # NGROK_CMD resolved at import
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        public_url = f'https://{domain}'
        print(f'[Web Server] Live at: {public_url}')
        return process, public_url
    except FileNotFoundError:
        print('[Web Server] ngrok.exe not found in PATH or exe directory. Server is local-only.')
        return None, None


def start_cloudflared(token, public_url_str):
    """Launch a named Cloudflare tunnel using ``token``.

    Returns ``(process, public_url)`` on success, or ``(None, None)`` if the
    cloudflared binary could not be found (server stays local-only).
    """
    url = public_url_str.strip().rstrip('/')
    if url and not url.startswith('http'):
        url = 'https://' + url
    try:
        process = subprocess.Popen(
            [CLOUDFLARED_CMD, 'tunnel', 'run', '--token', token],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        print(f'[Web Server] Live at: {url}')
        return process, url
    except FileNotFoundError:
        print('[Web Server] cloudflared not found in PATH or exe directory. Server is local-only.')
        return None, None


# The address cloudflared prints, made of hyphenated words; its error lines can name https://api.trycloudflare.com.
QUICK_TUNNEL_ADDRESS = re.compile(r'https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com')
_LOG_TIME = re.compile(r'^\d{4}-\d\d-\d\dT\S+\s+')


class SourceDns:
    """Asks the DNS servers in charge of trycloudflare.com whether they have a name: True once all that answer
    do, False if any doesn't, None if none can be asked (some networks redirect or block DNS).

    A normal lookup, or opening the link, before the name is everywhere gets "no such name", which is then
    remembered: by DNS for up to a minute, and by Cloudflare's web servers for 30 seconds (error 530). These
    servers don't remember, so they can be asked as often as needed.
    """

    def __init__(self):
        self._servers = []

    def _find_servers(self):
        with urllib.request.urlopen('https://dns.google/resolve?name=trycloudflare.com&type=NS', timeout=5) as response:
            names = [answer['data'].rstrip('.') for answer in json.loads(response.read()).get('Answer', [])]
        return sorted({found[4][0] for name in names
                       for found in socket.getaddrinfo(name, 53, socket.AF_INET, socket.SOCK_DGRAM)})

    @staticmethod
    def _ask(server, host):
        name = b''.join(bytes([len(part)]) + part.encode('ascii') for part in host.split('.')) + b'\0'
        number = random.randrange(1 << 16)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
            connection.settimeout(1)
            connection.sendto(struct.pack('>6H', number, 0, 1, 0, 0, 0) + name + struct.pack('>2H', 1, 1), (server, 53))
            reply_number, flags, _, answers = struct.unpack('>4H', connection.recv(2048)[:8])
        # Only trust the server itself (authoritative), and only "here it is" or "no such name".
        if reply_number != number or not flags & 0x0400 or flags & 0xF not in (0, 3):
            return None
        return answers > 0

    def __call__(self, host):
        found = []
        try:
            self._servers = self._servers or self._find_servers()
            for server in self._servers:
                try:
                    found.append(self._ask(server, host))
                except (OSError, struct.error):
                    pass
        except (OSError, ValueError, KeyError, AttributeError):
            return None
        found = [has for has in found if has is not None]
        return all(found) if found else None


def tunnel_answers(host):
    """Whether Cloudflare passes requests for ``host`` on to this PC. None if Cloudflare can't be reached.

    Only ask once SourceDns has the name. This connects to the address of trycloudflare.com, so this PC never
    looks the new name up.
    """
    connection = http.client.HTTPSConnection(host, timeout=5)
    try:
        plain = socket.create_connection(('trycloudflare.com', 443), timeout=5)
        try:
            connection.sock = ssl.create_default_context().wrap_socket(plain, server_hostname=host)
        except BaseException:
            plain.close()
            raise
        connection.request('HEAD', '/', headers={'User-Agent': 'Mozilla/5.0'})
        return connection.getresponse().status < 500
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def _explain(error):
    """Put a plain sentence before the cloudflared errors that mean Cloudflare didn't hand out a tunnel."""
    message = error.lower()
    if 'status 429' in message or 'too many requests' in message:
        return f'Cloudflare is limiting quick tunnel requests. Wait at least 15 minutes before trying again.\n{error}'
    # Some cloudflared versions parse the ID even when Cloudflare answered with an error and no tunnel.
    if 'failed to parse quick tunnel id' in message:
        return f"Cloudflare didn't give out a tunnel. Wait at least 15 minutes before trying again.\n{error}"
    return error


class QuickTunnel:
    """A Cloudflare quick tunnel to ``port``: no account or setup, and a new random trycloudflare.com
    address each time.

    cloudflared prints the address before it works, and opening it too early keeps it broken for a while.
    So it's handed out (``address`` set) only once Cloudflare's DNS has steadily had it for a few seconds.
    Checking that it answers comes after that: ``confirmed`` is None meanwhile, then True or False. A
    connected tunnel is never closed, whatever the check says.

    A tunnel that can't start isn't retried: every try asks Cloudflare for another tunnel, and it limits
    those. ``failed`` then says why. If a tunnel that worked closes, a new one replaces it, with a new
    address. ``status`` describes the progress for the Player Link window.
    ``on_change(tunnel)`` is called from the tunnel's own threads whenever ``address`` or ``failed`` changes, not ``confirmed``.
    """
    CONNECT_WAIT = 120.0        # seconds to get connected; cloudflared needs a while to fall back from UDP to TCP
    DNS_EVERY = 0.5
    DNS_STEADY = 10             # times in a row SourceDns must have the name: its servers catch up one by one
    DNS_WAIT = 40.0             # seconds before handing out the link anyway
    SETTLE = 20.0               # the wait instead, when those servers can't be asked
    RECHECK = 35.0              # after a check that came too early, for Cloudflare to forget it
    REPLACE_DELAYS = (5.0, 60.0)    # before each new tunnel when working ones keep closing
    STEADY = 300.0              # a tunnel that lasted this long starts those delays over

    def __init__(self, port, on_change, command=None, answers=tunnel_answers, dns_has=None):
        self.command = command or [
            CLOUDFLARED_CMD, 'tunnel', '--no-autoupdate', '--url', f'http://127.0.0.1:{port}',
        ]
        self.on_change = on_change
        self.answers = answers
        self.dns_has = dns_has or SourceDns()
        self.address = None
        self.confirmed = None
        self.failed = ''
        self.status = 'Starting the quick tunnel.'
        self._process = None
        self._stopped = threading.Event()
        self._lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._run, name='quick-tunnel', daemon=True).start()

    def stop(self):
        self._stopped.set()
        process = self._process
        if process is not None:
            try:
                process.terminate()
            except OSError:
                pass

    def _run(self):
        closed = 0
        while True:
            started = time.monotonic()
            error = self._run_once()
            if self._stopped.is_set():
                return
            with self._lock:
                worked, self.address, self.confirmed = self.address, None, None
            log_warning('Quick tunnel %s: %s', 'closed' if worked else 'could not start', error)
            if time.monotonic() - started >= self.STEADY:
                closed = 0
            if not worked or closed >= len(self.REPLACE_DELAYS):
                self.failed = self.status = _explain(error)
                self.on_change(self)
                return
            self.status = 'The quick tunnel closed. Starting a new one, with a new link.'
            self.on_change(self)
            self._stopped.wait(self.REPLACE_DELAYS[closed])
            if self._stopped.is_set():
                return
            closed += 1

    def _run_once(self):
        """Run cloudflared until it exits. Return its last error, or why it was closed."""
        if not self.command[0]:
            return 'cloudflared could not be found.'
        try:
            process = subprocess.Popen(
                self.command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                text=True, encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except OSError as error:
            return str(error)
        self._process = process
        if self._stopped.is_set():      # stop() came while it was launching
            process.terminate()
        self.status = 'Asking Cloudflare for a link.'
        connected, gave_up = threading.Event(), threading.Event()

        def give_up():
            if not connected.is_set() and process.poll() is None:
                gave_up.set()
                try:
                    process.kill()
                except OSError:
                    pass

        timer = threading.Timer(self.CONNECT_WAIT, give_up)
        timer.daemon = True
        timer.start()
        last_line = last_error = ''
        address, registered = None, False
        try:
            for line in process.stderr:     # cloudflared logs here; keep reading so the pipe never fills
                line = _LOG_TIME.sub('', line.strip())
                if not line:
                    continue
                last_line = line
                if line.startswith(('ERR ', 'FTL ')):
                    last_error = line
                registered = registered or 'Registered tunnel connection' in line
                match = QUICK_TUNNEL_ADDRESS.search(line)
                if match and address is None:
                    address = match.group(0)
                    self.status = 'Cloudflare gave out a link. Connecting to it.'
                if address and registered and not connected.is_set():
                    connected.set()
                    timer.cancel()
                    last_error = ''         # what went wrong before it connected no longer matters
                    self.status = 'Connected to Cloudflare. The link will show here in about 10 seconds.'
                    threading.Thread(target=self._hand_out, args=(address, process),
                                     name='quick-tunnel-check', daemon=True).start()
        finally:
            timer.cancel()
            exit_code = process.wait()
            self._process = None
        if gave_up.is_set():
            reason = ("cloudflared couldn't connect to Cloudflare. A firewall may be blocking it." if address
                      else "Cloudflare didn't give out a link in time.")
            return f'{reason}\n{last_error}' if last_error else reason
        return last_error or last_line or f'cloudflared closed with code {exit_code}.'

    def _still_running(self, process):
        return not self._stopped.is_set() and process.poll() is None

    def _wait_for_dns(self, host, process):
        started = time.monotonic()
        steady = unasked = 0
        while steady < self.DNS_STEADY and time.monotonic() - started < self.DNS_WAIT and self._still_running(process):
            has = self.dns_has(host)
            steady = steady + 1 if has else 0
            unasked = unasked + 1 if has is None else 0
            if unasked >= 3:
                self._stopped.wait(max(0, self.SETTLE - (time.monotonic() - started)))
                return
            self._stopped.wait(self.DNS_EVERY)

    def _hand_out(self, address, process):
        """Set ``address`` once it's safe to open, then check that it answers (on its own thread, so
        cloudflared's log keeps being read)."""
        host = address.removeprefix('https://')
        self._wait_for_dns(host, process)
        with self._lock:        # not after _run has seen cloudflared end
            if not self._still_running(process):
                return
            self.address = address
        self.on_change(self)
        answer = self.answers(host)
        if answer is False and self._still_running(process):
            self._stopped.wait(self.RECHECK)
            answer = self._still_running(process) and self.answers(host)
        with self._lock:
            if not self._still_running(process):
                return
            self.confirmed = bool(answer)
        if not answer:
            log_warning('Quick tunnel connected, but the check through Cloudflare failed (%s).', answer)
