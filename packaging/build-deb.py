#!/usr/bin/env python3
"""Build the small graphical setup package without building/changing HyperDrain."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'HyperDrain-Setup-amd64.deb'


def build():
    with tempfile.TemporaryDirectory(prefix='hyperdrain-deb-') as temporary:
        stage = Path(temporary)

        def write(name, text, mode=0o644):
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            target.chmod(mode)

        write('DEBIAN/control', '''Package: hyperdrain-setup
Version: 1.0.0
Architecture: amd64
Maintainer: HyperDrain <darkangle4022211-cpu@users.noreply.github.com>
Section: net
Priority: optional
Depends: python3 (>= 3.9), zenity, libfuse2t64 | libfuse2
Homepage: https://darkangle4022211-cpu.github.io/
Description: HyperDrain graphical desktop installer and launcher
 Adds HyperDrain to the applications menu. On first launch, a graphical
 setup downloads and verifies the latest official app for your account,
 then opens it automatically. An internet connection is required.
 HyperDrain keeps its existing automatic updater. No terminal is needed.
''')
        write('usr/bin/hyperdrain', '''#!/usr/bin/python3 -I
import sys
sys.path.insert(0, '/usr/lib/hyperdrain-setup')
from desktop_launcher import launch
sys.exit(launch(sys.argv[1:]))
''', 0o755)
        for source in (ROOT / 'install.py', ROOT / 'packaging/desktop_launcher.py'):
            target = stage / 'usr/lib/hyperdrain-setup' / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            target.chmod(0o644)
        write('usr/share/applications/hyperdrain.desktop', '''[Desktop Entry]
Type=Application
Name=HyperDrain
Comment=HyperDrain desktop downloader — graphical setup on first launch
Exec=/usr/bin/hyperdrain %U
TryExec=/usr/bin/hyperdrain
Icon=hyperdrain
Terminal=false
Categories=Network;FileTransfer;
StartupWMClass=hyperdrain
MimeType=x-scheme-handler/hyperdrain;
''')
        icon = stage / 'usr/share/icons/hicolor/512x512/apps/hyperdrain.png'
        icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / 'assets/icons/hyperdrain.png', icon)
        write('usr/share/doc/hyperdrain-setup/README', '''Open HyperDrain from your applications menu after approving installation.
First launch downloads and verifies the latest official Linux x64 AppImage.
The managed app lives in ~/.local/opt/hyperdrain and updates as your normal
desktop user. Setup never runs the app as root or downloads during package
installation. No post-install scripts or background services are installed.
Removing this package removes the system launcher. Per-user downloaded app,
settings and media are retained. See the website INSTALLATION.md for details.
''')
        subprocess.run(['dpkg-deb', '--root-owner-group', '-Zxz', '--build', str(stage), str(OUTPUT)], check=True)
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    OUTPUT.with_suffix('.deb.sha256').write_text(f'{digest}  {OUTPUT.name}\n')
    print(f'{OUTPUT.name}: {OUTPUT.stat().st_size:,} bytes, SHA-256 {digest}')


if __name__ == '__main__':
    build()
