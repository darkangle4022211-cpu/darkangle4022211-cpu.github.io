#!/usr/bin/python3
"""Graphical first launch for the native Linux setup package; never runs as root."""
import ctypes.util
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys

import install as installer


def launch(arguments, home=None, source=None, execute=os.execv):
    home = Path(home or Path.home())
    executable = home / '.local/opt/hyperdrain/HyperDrain.AppImage'
    ui = installer.Interface(graphical=True)
    try:
        if os.geteuid() == 0:
            raise RuntimeError('Open HyperDrain from your normal desktop account.')
        if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')) or not shutil.which('zenity'):
            raise RuntimeError('Open HyperDrain from your graphical applications menu.')
        if not ctypes.util.find_library('fuse'):
            raise RuntimeError('FUSE 2 support is missing. Open your software manager and repair the HyperDrain setup package.')
        if not executable.exists():
            executable.parent.mkdir(parents=True, exist_ok=True)
            lock_path = executable.parent / '.setup.lock'
            with os.fdopen(os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'w') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    subprocess.run(['zenity', '--info', '--no-markup', '--title=HyperDrain',
                                    '--text=HyperDrain setup is already running. Please wait for its progress window.'], check=False)
                    return 0
                # Another launch may have finished while we were acquiring the lock.
                if not executable.exists():
                    ui.progress = subprocess.Popen(['zenity', '--progress', '--title=Installing HyperDrain',
                        '--text=Downloading and verifying the latest HyperDrain. The app will open automatically.',
                        '--pulsate', '--auto-close', '--no-cancel'], stdin=subprocess.PIPE, text=True)
                    installer.install(source=source, home=home, status=ui.status,
                                      integrate=False, extract_icon=False, desktop_entries=False)
                    ui.finish()
        if executable.is_symlink() or not executable.is_file() or not os.access(executable, os.X_OK):
            raise RuntimeError('The managed HyperDrain application is not executable. Please reinstall with HyperDrain setup.')
        for key in ('ELECTRON_RUN_AS_NODE', 'NODE_OPTIONS', 'LD_PRELOAD', 'LD_AUDIT'):
            os.environ.pop(key, None)
        execute(str(executable), [str(executable), '--no-sandbox', '--disable-gpu-watchdog', *arguments])
        return 0
    except Exception as error:
        ui.finish()
        message = 'HyperDrain could not open: ' + str(error) + '\n\nOpen HyperDrain again to retry. Your downloads and settings have been kept.'
        if shutil.which('zenity') and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            subprocess.run(['zenity', '--error', '--no-markup', '--title=HyperDrain setup', '--text=' + message], check=False)
        else:
            print(message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(launch(sys.argv[1:]))
