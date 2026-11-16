"""Run with python3 -m unittest discover -s internal/jupyter."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("lifecycle", Path(__file__).with_name("lifecycle.py"))
lifecycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lifecycle)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name) / "rpy/jupyter/exp"
        self.env = patch.dict(os.environ, {"XDG_STATE_HOME": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)

    def record(self):
        self.state.mkdir(parents=True)
        item = {"pid": os.getpid(), "identity": ["stale", "0"],
                "nonce": "abc", "root": self.temp.name}
        lifecycle.save(self.state / "server.json", item)
        return item

    def test_sensitive_record_permissions_and_redaction(self):
        self.record()
        self.assertEqual((self.state / "server.json").stat().st_mode & 0o077, 0)
        self.assertNotIn("secret", lifecycle.redact("http://localhost:8888/lab?token=secret token=secret"))

    def test_stop_stale_record_never_signals(self):
        self.record()
        with patch.object(lifecycle.signal, "pidfd_send_signal") as send:
            lifecycle.main("stop", "exp")
        send.assert_not_called()
        self.assertFalse((self.state / "server.json").exists())

    def test_missing_dependency(self):
        with patch.object(lifecycle.importlib.util, "find_spec", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "pip install jupyterlab"):
                lifecycle.main("start", "exp", no_browser=True)

    def test_connection_instructions_use_server_port(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            lifecycle.print_connection("http://127.0.0.1:45678/lab?token=test-token", "remote-alias", 9999)
        text = output.getvalue()
        self.assertIn("Token: test-token", text)
        self.assertIn("127.0.0.1:9999:127.0.0.1:45678", text)
        self.assertIn("-- remote-alias", text)
        self.assertIn("http://127.0.0.1:9999/lab?token=test-token", text)
        self.assertIn("ssh -fN", text)

    def test_notebook_fallback(self):
        class Process:
            pid = 123
        def available(name):
            return name == "notebook" or None
        with patch.object(lifecycle.importlib.util, "find_spec", side_effect=available), patch.object(
            lifecycle.subprocess, "Popen", return_value=Process()
        ), patch.object(lifecycle, "identity", return_value=None), patch.object(lifecycle, "stop_owned"):
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                lifecycle.main("start", "exp", no_browser=True)
        launch = json.loads((self.state / "launch.json").read_text())
        self.assertEqual(launch["app"], "notebook")

    def test_duplicate_start_reuses_record(self):
        self.record()
        with patch.object(lifecycle, "alive", return_value=True), patch.object(
            lifecycle, "ready", return_value="http://localhost/lab?token=secret"
        ), patch.object(lifecycle.subprocess, "Popen") as spawn:
            with contextlib.redirect_stdout(io.StringIO()):
                lifecycle.main("start", "exp", no_browser=True)
        spawn.assert_not_called()

    def test_startup_failure_removes_record(self):
        class Process:
            pid = 123
        with patch.object(lifecycle.importlib.util, "find_spec", return_value=True), patch.object(
            lifecycle.subprocess, "Popen", return_value=Process()
        ), patch.object(lifecycle, "identity", return_value=None), patch.object(
            lifecycle, "stop_owned"
        ) as stop:
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                lifecycle.main("start", "exp", no_browser=True)
        stop.assert_called_once()
        self.assertFalse((self.state / "server.json").exists())

    def test_stop_identity_rechecked_after_pidfd_open(self):
        item = self.record()
        with patch.object(lifecycle.os, "pidfd_open", return_value=99), patch.object(
            lifecycle.os, "close"
        ), patch.object(lifecycle.signal, "pidfd_send_signal") as send:
            lifecycle.stop_owned(item)
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
