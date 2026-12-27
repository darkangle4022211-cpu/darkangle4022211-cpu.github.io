import fcntl
import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_install import installer, FixtureSource, DATA

spec = importlib.util.spec_from_file_location('native_setup', Path(__file__).resolve().parents[1] / 'packaging/desktop_launcher.py')
native = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'install': installer}):
    spec.loader.exec_module(native)


class NativeSetupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='hyperdrain-native-test-')
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name) / 'Desktop User'
        self.home.mkdir()
        self.app = self.home / '.local/opt/hyperdrain/HyperDrain.AppImage'
        self.execute = Mock()
        for context in (patch.object(native.os, 'geteuid', return_value=1000),
                        patch.dict(os.environ, {'DISPLAY': ':test', 'XDG_DATA_HOME': str(self.home / 'data')}),
                        patch.object(native.shutil, 'which', return_value='/usr/bin/zenity'),
                        patch.object(native.ctypes.util, 'find_library', return_value='libfuse.so.2')):
            context.start()
            self.addCleanup(context.stop)
        self.addCleanup(patch.stopall)
        self.dialog = patch.object(native.subprocess, 'run').start()
        self.progress = patch.object(native.subprocess, 'Popen', return_value=Mock(stdin=io.StringIO())).start()

    def launch(self, source=None, arguments=None):
        return native.launch(arguments or [], home=self.home, source=source or FixtureSource(), execute=self.execute)

    def test_first_open_installs_then_launches_without_terminal_or_duplicate_menu(self):
        user_file = self.home / 'existing-video.mp4'
        user_file.write_text('keep')
        argument = 'hyperdrain://download?name=a b&literal=$(not-a-command)'
        self.assertEqual(self.launch(arguments=[argument]), 0)
        self.assertEqual(self.app.read_bytes(), DATA)
        self.execute.assert_called_once_with(str(self.app), [str(self.app), '--no-sandbox', '--disable-gpu-watchdog', argument])
        self.assertFalse((self.home / '.local/bin/hyperdrain').exists())
        self.assertFalse((self.home / 'data/applications/hyperdrain.desktop').exists())
        self.assertEqual(user_file.read_text(), 'keep')
        self.assertIn('--progress', self.progress.call_args.args[0])
        self.dialog.assert_not_called()

    def test_later_open_uses_updated_managed_app_without_network_or_setup(self):
        self.app.parent.mkdir(parents=True)
        self.app.write_bytes(b'an app updated by the existing updater')
        self.app.chmod(0o755)
        source = Mock()
        self.assertEqual(self.launch(source), 0)
        source.latest.assert_not_called()
        self.progress.assert_not_called()
        self.execute.assert_called_once()

    def test_network_failure_shows_graphical_error_and_never_launches_partial_app(self):
        source = Mock()
        source.latest.side_effect = RuntimeError('Network unavailable')
        self.assertEqual(self.launch(source), 1)
        self.assertFalse(self.app.exists())
        self.execute.assert_not_called()
        self.assertIn('--error', self.dialog.call_args.args[0])
        self.assertIn('Network unavailable', self.dialog.call_args.args[0][-1])

    def test_another_setup_is_not_started_when_first_launch_is_still_running(self):
        self.app.parent.mkdir(parents=True)
        with (self.app.parent / '.setup.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            source = Mock()
            self.assertEqual(self.launch(source), 0)
            source.latest.assert_not_called()
            self.execute.assert_not_called()
            self.assertIn('--info', self.dialog.call_args.args[0])

    def test_does_not_run_as_root_or_launch_symlink_target(self):
        with patch.object(native.os, 'geteuid', return_value=0):
            self.assertEqual(self.launch(), 1)
        self.assertFalse(self.app.parent.exists())
        self.app.parent.mkdir(parents=True)
        self.app.symlink_to('/usr/bin/true')
        self.assertEqual(self.launch(), 1)
        self.execute.assert_not_called()

    def test_failed_app_start_is_reported_graphically(self):
        self.execute.side_effect = OSError('Could not execute')
        self.assertEqual(self.launch(), 1)
        self.assertTrue(self.app.exists())
        self.assertIn('Could not execute', self.dialog.call_args.args[0][-1])


if __name__ == '__main__':
    unittest.main()
