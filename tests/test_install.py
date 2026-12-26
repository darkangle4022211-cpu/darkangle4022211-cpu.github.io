import importlib.util
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('hyperdrain_installer', Path(__file__).resolve().parents[1] / 'install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

DATA = b'\x7fELF\x00\x00\x00\x00AI\x02\x00' + b'x' * (5 * 1024 * 1024)


def manifest(data=DATA, release='1.3.3'):
    name = f'HyperDrain-{release}.AppImage'
    return {'version': release, 'platforms': {'linux-appimage-x64': {
        'filename': name, 'url': f'https://github.com/{installer.REPO}/releases/download/v{release}/{name}',
        'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}}}


class FixtureSource:
    def __init__(self, data=DATA, metadata=None):
        self.data = data
        self.metadata = metadata or manifest(data)

    def latest(self):
        return self.metadata

    def download(self, asset, dest, status):
        dest.write_bytes(self.data)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='hyperdrain-setup-test-')
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name) / 'Home With Spaces'
        self.home.mkdir()
        self.data = self.home / 'data'

    def install(self, source=None):
        return installer.install(source=source or FixtureSource(), home=self.home, data_home=self.data,
                                 integrate=False, extract_icon=False, status=lambda message: None)

    def test_desktop_install_and_managed_app_with_spaces(self):
        app = self.install()
        self.assertEqual(app.read_bytes(), DATA)
        self.assertTrue(app.stat().st_mode & 0o111)
        desktop = (self.data / 'applications/hyperdrain.desktop').read_text()
        self.assertIn('Name=HyperDrain', desktop)
        self.assertIn('Exec="' + str(self.home / '.local/bin/hyperdrain') + '" %U', desktop)
        wrapper = (self.home / '.local/bin/hyperdrain').read_text()
        self.assertIn(str(app), wrapper)
        self.assertIn('"$@"', wrapper)
        self.assertFalse((self.home / '.config/autostart/hyperdrain.desktop').exists())

    def test_launcher_forwards_protocol_arguments_without_shell_expansion(self):
        app = self.install()
        capture = self.home / 'arguments'
        app.write_text('#!/bin/sh\nprintf \'%s\\n\' "$@" > ' + installer.shlex.quote(str(capture)) + '\n')
        app.chmod(0o755)
        import subprocess
        argument = 'hyperdrain://wake?name=hello world&literal=$(no-command)'
        subprocess.run([str(self.home / '.local/bin/hyperdrain'), argument], check=True)
        self.assertEqual(capture.read_text().splitlines(), ['--no-sandbox', '--disable-gpu-watchdog', argument])

    def test_bad_checksum_preserves_existing_installation_and_user_data(self):
        app = self.install()
        desktop = self.data / 'applications/hyperdrain.desktop'
        original = desktop.read_bytes()
        user_file = self.home / 'existing-download.mkv'
        user_file.write_bytes(b'leave this alone')
        metadata = manifest()
        metadata['platforms']['linux-appimage-x64']['sha256'] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'verification failed'):
            self.install(FixtureSource(metadata=metadata))
        self.assertEqual(app.read_bytes(), DATA)
        self.assertEqual(desktop.read_bytes(), original)
        self.assertEqual(user_file.read_bytes(), b'leave this alone')

    def test_upgrade_keeps_previous_application(self):
        self.install()
        data = DATA[:-1] + b'y'
        app = self.install(FixtureSource(data, manifest(data, '1.3.4')))
        self.assertEqual(app.read_bytes(), data)
        self.assertEqual((app.parent / 'HyperDrain.previous.AppImage').read_bytes(), DATA)
        self.assertEqual(json.loads((app.parent / 'installation.json').read_text())['version'], '1.3.4')

    def test_failed_launcher_transaction_restores_old_app(self):
        app = self.install()
        original_desktop = (self.data / 'applications/hyperdrain.desktop').read_bytes()
        atomic_copy = installer.atomic_copy
        failed = False
        def failing_copy(source, dest, mode):
            nonlocal failed
            if dest.name == 'hyperdrain.desktop' and not failed:
                failed = True
                raise PermissionError('simulated launcher failure')
            return atomic_copy(source, dest, mode)
        data = DATA[:-1] + b'y'
        with patch.object(installer, 'atomic_copy', side_effect=failing_copy):
            with self.assertRaises(PermissionError):
                self.install(FixtureSource(data, manifest(data, '1.3.4')))
        self.assertEqual(app.read_bytes(), DATA)
        self.assertEqual((self.data / 'applications/hyperdrain.desktop').read_bytes(), original_desktop)

    def test_rejects_wrong_checksum_metadata_and_untrusted_hosts(self):
        for url in ('http://github.com/a', 'https://evil.example/payload', 'https://github.com.evil.example/a', 'https://user:password@github.com/a'):
            with self.assertRaises(ValueError):
                installer.trusted_url(url)
        metadata = manifest()
        metadata['platforms']['linux-appimage-x64']['url'] = 'https://github.com/someone-else/app'
        with self.assertRaises(ValueError):
            installer.validate_release(metadata)
        self.assertFalse((self.home / '.local/opt/hyperdrain/HyperDrain.AppImage').exists())

    def test_rejects_wrong_architecture_before_writing(self):
        with patch.object(installer.platform, 'machine', return_value='aarch64'):
            with self.assertRaisesRegex(RuntimeError, 'Linux x64'):
                self.install()
        self.assertFalse((self.home / '.local').exists())

    def test_refuses_replacing_symbolic_link(self):
        bin_dir = self.home / '.local/bin'
        bin_dir.mkdir(parents=True)
        personal = self.home / 'personal-file'
        personal.write_text('preserve')
        (bin_dir / 'hyperdrain').symlink_to(personal)
        with self.assertRaisesRegex(RuntimeError, 'non-file'):
            self.install()
        self.assertEqual(personal.read_text(), 'preserve')

    def test_resume_reuses_received_bytes(self):
        asset = manifest()['platforms']['linux-appimage-x64']
        destination = self.home / 'partial'
        calls = []
        class Response(io.BytesIO):
            def __init__(self, data, status, headers, fail=False):
                super().__init__(data)
                self.status, self.headers, self.fail, self.reads = status, headers, fail, 0
            def read(self, length=-1):
                self.reads += 1
                if self.fail and self.reads == 2:
                    raise OSError('interrupted')
                return super().read(length)
        def open_response(url, headers):
            calls.append(headers)
            if len(calls) == 1:
                return Response(DATA, 200, {}, True)
            offset = int(headers['Range'].split('=')[1].split('-')[0])
            return Response(DATA[offset:], 206, {'Content-Range': f'bytes {offset}-{len(DATA)-1}/{len(DATA)}'})
        source = installer.ReleaseSource()
        with patch.object(source, 'open', side_effect=open_response), patch.object(installer.time, 'sleep'):
            source.download(asset, destination, lambda message: None)
        self.assertEqual(destination.read_bytes(), DATA)
        self.assertEqual(calls[1]['Range'], 'bytes=1048576-')

    def test_latest_chooses_newer_feed_when_one_is_stale(self):
        source = installer.ReleaseSource()
        def read(url, headers=None):
            data = manifest(release='1.3.3' if 'raw.githubusercontent' in url else '1.3.2')
            return io.BytesIO(json.dumps(data).encode())
        with patch.object(source, 'open', side_effect=read):
            self.assertEqual(source.latest()['version'], '1.3.3')


if __name__ == '__main__':
    unittest.main()
