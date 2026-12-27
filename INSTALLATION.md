# Graphical desktop installation

The website's **Install HyperDrain** buttons download the small `HyperDrain-Setup-amd64.deb` native installer. On an Ubuntu / Debian x64 desktop, open it with **Software Install**, **App Center**, or the desktop's graphical package installer, click **Install**, and approve the system's password prompt. Then open **HyperDrain** from the applications menu. First launch shows download/verification progress and opens the latest official app automatically. There are no terminal commands, executable-permission steps, or manual AppImage handling.

A browser cannot install native software by itself. Opening the downloaded setup file and approving it in the OS is required. This installer needs a desktop that supports local Debian packages; it is not a Windows, macOS, or universal Linux installer.

## Native package

`python3 packaging/build-deb.py` builds the small setup package and its checksum. The package declares Python 3, Zenity, and FUSE 2 compatibility as dependencies, which the software manager resolves. It contains a launcher, desktop entry, icon, and the Python installer. It has no maintainer scripts, services, autostart, root downloads, or application code changes. Package installation itself does not contact GitHub or start the app.

`/usr/bin/hyperdrain` uses Python's isolated mode and loads only the bundled setup modules from `/usr/lib/hyperdrain-setup`. On first user launch, it downloads the latest app into `~/.local/opt/hyperdrain/HyperDrain.AppImage`. A lock prevents duplicate setup downloads. Errors are shown graphically; reopening HyperDrain retries. Later launches use the installed app directly without a release lookup or reinstallation. Native setup creates no competing per-user desktop entry. The managed AppImage remains writable by its user and compatible with HyperDrain's existing automatic updater.

The software manager can remove `hyperdrain-setup`, which removes its system launcher and menu entry. Per-user application files, settings, and downloaded media are retained. Existing manually installed HyperDrain copies and any menu entries they created are not changed by this package.

## Download verification

The bundled `install.py` compares the public release and raw manifests, verifies the official release URL, exact file size, SHA-256, and AppImage header before committing the app. Downloads retry using validated byte ranges. Existing managed files are restored if the installation transaction fails. On reinstall, the previous managed app is retained as `HyperDrain.previous.AppImage`. Setup does not stop running downloads or remove personal files.

The older `install.sh` / `HyperDrain-Setup.sh` entry points remain compatible for existing links; the website's installation flow uses the graphical Debian setup instead.

## Validation

Run `python3 -m unittest discover -s tests -v` and `node --test tests/install-ui.test.cjs`. Tests use isolated temporary homes, no real desktop integration, and mocked GUI windows. Inspect the generated package with `dpkg-deb --info` / `--contents` and validate its extracted desktop entry with `desktop-file-validate`. These checks do not install the package on the developer's PC.
