#!/usr/bin/env python3
"""Install the official Linux AppImage as a managed desktop application."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

REPO = 'darkangle4022211-cpu/hyperdrain-releases'
SITE = 'https://darkangle4022211-cpu.github.io'


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+\.\d+\.\d+', value):
        raise ValueError('Invalid release version.')
    return tuple(map(int, value.split('.')))


def trusted_url(url):
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or '').lower()
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Installer sources must use official HTTPS addresses.')
    if host != 'github.com' and not host.endswith('.githubusercontent.com') and host != 'raw.githubusercontent.com':
        raise ValueError('Untrusted installer download address.')
    return url


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        trusted_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ReleaseSource:
    def __init__(self):
        self.opener = urllib.request.build_opener(SafeRedirect())

    def open(self, url, headers=None):
        trusted_url(url)
        values = {'User-Agent': 'HyperDrain-Setup/1.0', 'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity'}
        values.update(headers or {})
        return self.opener.open(urllib.request.Request(url, headers=values), timeout=30)

    def latest(self):
        stamp = str(time.time_ns())
        urls = [f'https://github.com/{REPO}/releases/latest/download/update.json?setup={stamp}',
                f'https://raw.githubusercontent.com/{REPO}/main/update.json?setup={stamp}']
        def read(url):
            with self.open(url) as response:
                data = response.read(256 * 1024 + 1)
            if len(data) > 256 * 1024:
                raise ValueError('Release metadata is too large.')
            result = json.loads(data)
            validate_release(result)
            return result
        candidates = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for future in [pool.submit(read, url) for url in urls]:
                try:
                    candidates.append(future.result())
                except Exception:
                    pass
        if not candidates:
            raise RuntimeError('Could not retrieve verified release information. Check your connection and try again.')
        return max(candidates, key=lambda item: version(item['version']))

    def download(self, asset, dest, status):
        for attempt in range(4):
            offset = dest.stat().st_size if dest.exists() else 0
            try:
                with self.open(asset['url'], {'Range': f'bytes={offset}-'} if offset else {}) as response:
                    append = offset > 0 and response.status == 206
                    if append:
                        match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                        if not match or int(match[1]) != offset or int(match[3]) != asset['size']:
                            raise ValueError('The server returned an invalid resume range.')
                    elif response.status != 200:
                        raise RuntimeError('Unexpected download response.')
                    received = offset if append else 0
                    with dest.open('ab' if append else 'wb') as output:
                        while True:
                            block = response.read(1024 * 1024)
                            if not block:
                                break
                            received += len(block)
                            if received > asset['size']:
                                raise ValueError('The download exceeds its expected size.')
                            output.write(block)
                            status(f'Installing HyperDrain: downloading {received * 100 // asset["size"]}%')
                        output.flush()
                        os.fsync(output.fileno())
                if dest.stat().st_size != asset['size']:
                    raise RuntimeError('The download was interrupted.')
                return
            except Exception:
                if attempt == 3:
                    raise
                status('Connection interrupted. Retrying setup…')
                time.sleep(attempt + 1)


def validate_release(manifest):
    v = manifest.get('version')
    version(v)
    asset = manifest.get('platforms', {}).get('linux-appimage-x64', {})
    filename = f'HyperDrain-{v}.AppImage'
    if asset.get('filename') != filename or asset.get('url') != f'https://github.com/{REPO}/releases/download/v{v}/{filename}':
        raise ValueError('This release does not contain an official Linux installer payload.')
    trusted_url(asset['url'])
    if not re.fullmatch('[0-9a-fA-F]{64}', str(asset.get('sha256', ''))):
        raise ValueError('The release is missing its SHA-256 checksum.')
    if type(asset.get('size')) is not int or not 5 * 1024 * 1024 <= asset['size'] <= 5 * 1024**3:
        raise ValueError('Invalid application download size.')
    return asset


def checksum(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def desktop_quote(path):
    text = str(path).replace('%', '%%')
    for character in ('\\', '"', '`', '$'):
        text = text.replace(character, '\\' + character)
    return '"' + text + '"'


def atomic_copy(source, dest, mode):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        raise RuntimeError(f'Refusing to replace a symbolic link: {dest}')
    fd, temporary = tempfile.mkstemp(prefix='.hyperdrain-setup-', dir=str(dest.parent))
    try:
        with os.fdopen(fd, 'wb') as output, source.open('rb') as stream:
            shutil.copyfileobj(stream, output)
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, dest)
    finally:
        Path(temporary).unlink(missing_ok=True)


def install(source=None, home=None, data_home=None, status=print, integrate=True, extract_icon=True, desktop_entries=True):
    if platform.system() != 'Linux' or platform.machine().lower() not in ('x86_64', 'amd64'):
        raise RuntimeError('HyperDrain setup currently supports Linux x64 PCs only.')
    source = source or ReleaseSource()
    home = Path(home or Path.home())
    data = Path(data_home or os.environ.get('XDG_DATA_HOME') or home / '.local/share')
    managed = home / '.local/opt/hyperdrain'
    executable = managed / 'HyperDrain.AppImage'
    launcher = home / '.local/bin/hyperdrain'
    desktop = data / 'applications/hyperdrain.desktop'
    icon = data / 'icons/hicolor/512x512/apps/hyperdrain.png'
    status('Preparing HyperDrain installation…')
    manifest = source.latest()
    asset = validate_release(manifest)
    if shutil.disk_usage(next(p for p in [managed.parent, *managed.parent.parents] if p.exists())).free < asset['size'] * 3 + (executable.stat().st_size * 3 if executable.exists() else 0) + 64 * 1024 * 1024:
        raise RuntimeError('There is not enough free disk space to install HyperDrain safely.')
    managed.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.hyperdrain-setup-', dir=str(managed.parent)) as temporary:
        stage = Path(temporary)
        payload = stage / 'HyperDrain.AppImage'
        source.download(asset, payload, status)
        if payload.stat().st_size != asset['size'] or checksum(payload).lower() != asset['sha256'].lower():
            raise RuntimeError('Download verification failed. Your existing installation has not been changed.')
        with payload.open('rb') as stream:
            header = stream.read(12)
        if header[:4] != b'\x7fELF' or header[8:11] != b'AI\x02':
            raise RuntimeError('The downloaded file is not a valid AppImage.')
        payload.chmod(0o755)
        icon_name = 'folder-download'
        staged_icon = None
        if extract_icon:
            status('Preparing the application icon…')
            try:
                subprocess.run([str(payload), '--appimage-extract', 'resources/app.asar.unpacked/assets/hyperdrain.png'],
                               cwd=str(stage), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=True)
                candidate = stage / 'squashfs-root/resources/app.asar.unpacked/assets/hyperdrain.png'
                if candidate.is_file():
                    staged_icon = candidate
                    icon_name = str(icon)
            except (OSError, subprocess.SubprocessError):
                pass
        # The managed payload remains compatible with HyperDrain's existing updater.
        wrapper = stage / 'hyperdrain'
        wrapper.write_text('#!/usr/bin/env bash\nset -e\nunset ELECTRON_RUN_AS_NODE NODE_OPTIONS LD_PRELOAD LD_AUDIT\n'
                           + 'exec ' + shlex.quote(str(executable)) + ' --no-sandbox --disable-gpu-watchdog "$@"\n')
        entry = stage / 'hyperdrain.desktop'
        entry.write_text('[Desktop Entry]\nType=Application\nName=HyperDrain\nComment=HyperDrain desktop downloader\n'
                         + 'Exec=' + desktop_quote(launcher) + ' %U\nIcon=' + icon_name
                         + '\nTerminal=false\nCategories=Network;FileTransfer;\nStartupWMClass=hyperdrain\nMimeType=x-scheme-handler/hyperdrain;\n')
        record = stage / 'installation.json'
        record.write_text(json.dumps({'version': manifest['version'], 'sha256': asset['sha256'], 'source': asset['url']}, indent=2) + '\n')
        changes = [(payload, executable, 0o755), (record, managed / 'installation.json', 0o644)]
        if desktop_entries:
            changes.extend([(wrapper, launcher, 0o755), (entry, desktop, 0o644)])
        if staged_icon:
            changes.append((staged_icon, icon, 0o644))
        snapshots, committed = [], []
        for index, (_, target, _) in enumerate(changes):
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise RuntimeError(f'Please move the existing non-file launcher before setup: {target}')
            backup = stage / f'backup-{index}' if target.exists() else None
            if backup:
                try:
                    os.link(target, backup)
                except OSError:
                    shutil.copy2(target, backup)
            snapshots.append((target, backup))
        if snapshots[0][1]:
            previous = managed / 'HyperDrain.previous.AppImage'
            if previous.is_symlink() or (previous.exists() and not previous.is_file()):
                raise RuntimeError('The previous application backup is not a regular file.')
            old_previous = stage / 'old-previous' if previous.exists() else None
            if old_previous:
                try:
                    os.link(previous, old_previous)
                except OSError:
                    shutil.copy2(previous, old_previous)
            changes.append((snapshots[0][1], previous, 0o755))
            snapshots.append((previous, old_previous))
        status('Adding HyperDrain to your applications…')
        try:
            for staged, target, mode in changes:
                atomic_copy(staged, target, mode)
                committed.append(target)
        except Exception:
            for target, backup in reversed(snapshots):
                if target not in committed:
                    continue
                if backup:
                    atomic_copy(backup, target, backup.stat().st_mode & 0o777)
                else:
                    target.unlink(missing_ok=True)
            raise
    if integrate and desktop_entries:
        for command in (['update-desktop-database', str(desktop.parent)],
                        ['xdg-mime', 'default', 'hyperdrain.desktop', 'x-scheme-handler/hyperdrain']):
            if shutil.which(command[0]):
                try:
                    subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
                except (OSError, subprocess.SubprocessError):
                    pass
    status(f'HyperDrain {manifest["version"]} is installed. Open HyperDrain from your applications menu. If it is already running, close it normally first.')
    return executable


class Interface:
    def __init__(self, graphical):
        self.graphical = graphical
        self.progress = None
        self.last = 0

    def status(self, message):
        now = time.monotonic()
        if now - self.last < 0.4 and 'downloading' in message:
            return
        self.last = now
        if self.progress:
            try:
                self.progress.stdin.write('#' + message + '\n')
                self.progress.stdin.flush()
            except (OSError, BrokenPipeError):
                pass
        else:
            print(message, flush=True)

    def finish(self):
        progress, self.progress = self.progress, None
        if progress:
            try:
                progress.stdin.write('100\n')
                progress.stdin.close()
                progress.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                progress.terminate()
                try:
                    progress.wait(timeout=5)
                except subprocess.SubprocessError:
                    pass


def main():
    parser = argparse.ArgumentParser(description='Install HyperDrain for your desktop user.')
    parser.add_argument('--yes', action='store_true', help='Approve installation without a confirmation prompt.')
    parser.add_argument('--no-gui', action='store_true', help='Use terminal messages only.')
    args = parser.parse_args()
    gui = not args.no_gui and not sys.stdout.isatty() and bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')) and bool(shutil.which('zenity'))
    ui = Interface(gui)
    try:
        if platform.system() != 'Linux' or platform.machine().lower() not in ('x86_64', 'amd64'):
            raise RuntimeError('HyperDrain setup currently supports Linux x64 PCs only.')
        if os.geteuid() == 0:
            raise RuntimeError('Run HyperDrain setup as your normal desktop user, without sudo.')
        import ctypes.util
        if not ctypes.util.find_library('fuse'):
            raise RuntimeError('This Linux desktop needs FUSE 2 compatibility support to run HyperDrain. Install it from your Linux software manager, then run setup again.')
        if not args.yes:
            message = 'Install HyperDrain for your user account? Setup downloads and verifies the app, then adds it to your applications menu. Running downloads and personal files are preserved.'
            if gui:
                if subprocess.run(['zenity', '--question', '--title=Install HyperDrain', '--text=' + message]).returncode:
                    return 0
            else:
                try:
                    with open('/dev/tty', 'r+') as tty:
                        tty.write(message + '\nContinue? [y/N] '); tty.flush()
                        if tty.readline().strip().lower() not in ('y', 'yes'):
                            return 0
                except OSError:
                    raise RuntimeError('Open setup in a terminal to approve installation, or use --yes.')
        if gui:
            ui.progress = subprocess.Popen(['zenity', '--progress', '--title=Installing HyperDrain', '--text=Preparing setup…', '--pulsate', '--auto-close', '--no-cancel'], stdin=subprocess.PIPE, text=True)
        install(status=ui.status)
        ui.finish()
        if gui:
            subprocess.run(['zenity', '--info', '--title=HyperDrain installed', '--text=Open HyperDrain from your applications menu.'])
        return 0
    except Exception as error:
        ui.finish()
        message = str(error)
        if gui:
            subprocess.run(['zenity', '--error', '--title=HyperDrain setup', '--text=' + message])
        else:
            print('Setup could not finish: ' + message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
