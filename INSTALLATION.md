# Desktop setup

The website's **Install HyperDrain** links lead to the setup instructions. Users can copy and run the install command, approve setup once, then open HyperDrain from their applications menu. They can alternatively save `HyperDrain-Setup.sh` and run it with Bash. They do not need to select, chmod, or move an AppImage themselves.

Setup supports Linux x64 desktop accounts with Python 3 and AppImage/FUSE 2 compatibility. It does not request sudo, install system packages, enable autostart, stop running downloads, or launch the application during installation.

`install.sh` and `HyperDrain-Setup.sh` are identical small entry points to this site's `install.py`. The Python installer compares the public release and raw manifests, verifies the official release URL, exact file size, SHA-256, and AppImage header before installing. Downloads retry with validated byte ranges. Existing managed files are restored if the installation transaction fails.

The managed application lives in `~/.local/opt/hyperdrain/HyperDrain.AppImage`; its launcher is `~/.local/bin/hyperdrain`. The menu entry and icon use `XDG_DATA_HOME` when set. The existing desktop updater continues to update the managed AppImage. On reinstall, the previous application is retained as `HyperDrain.previous.AppImage`. Personal settings and downloaded media are not removed.

Validation: `python3 -m unittest discover -s tests -v` and `node --test tests/install-ui.test.cjs`. All installer tests use isolated temporary homes and disable desktop integration. A real release payload was also installed into an isolated home to verify the image, launcher, and extracted icon, without launching the application.
