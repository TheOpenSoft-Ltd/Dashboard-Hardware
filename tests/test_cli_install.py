"""CLI set-up traps: `pat-smart init` writes the key the radar worker reads (HOST), and
`pat-smart install` finds the pipx venv wherever this pipx version keeps it.

Needs the runtime dependencies (`uv sync`); skipped without them, so the plain-python
`build_workers.py --check` run (cryptography only) still passes. Nothing here calls sudo,
systemctl or pipx: subprocess.run and shutil.which are replaced, HOME is a temp dir.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    from click.testing import CliRunner

    from pat_smart.cli import main as cli_main

    HAVE_CLI_DEPS = True
except Exception:  # noqa: BLE001
    HAVE_CLI_DEPS = False

# init prompts, in order
INIT_PROMPTS = (
    "MQTT Host",
    "MQTT Port",
    "Device ID",
    "Station ID",
    "Station Name",
    "Mode",
    "Log Directory",
    "Heartbeat Interval",
    "Modbus USB Port",
    "Radar controller host",
    "Modbus Port",
    "MQTT Certificate",
    "MQTT Private Key",
    "MQTT CA",
    "Redis Host",
    "Redis Port",
)


def env_lines(text):
    """KEY=value lines of a .env text as a dict (comments skipped)."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key] = value
    return out


class _HomeCase(unittest.TestCase):
    """A temp HOME with CONFIG_DIR / ENV_FILE of the CLI pointed into it."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="pat-smart-cli-")
        self.home = Path(self._tmp.name)
        self.config_dir = self.home / ".config" / "pat-smart"
        self.env_file = self.config_dir / ".env"
        patches = [
            mock.patch.object(cli_main, "CONFIG_DIR", self.config_dir),
            mock.patch.object(cli_main, "ENV_FILE", self.env_file),
            mock.patch.object(Path, "home", classmethod(lambda cls: self.home)),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("PIPX_HOME", None)
        self.addCleanup(self._tmp.cleanup)

    def make_venv(self, venvs_dir):
        python = Path(venvs_dir) / "pat-smart" / "bin" / "python3"
        python.parent.mkdir(parents=True)
        python.write_text("", encoding="utf-8")
        return python


@unittest.skipUnless(HAVE_CLI_DEPS, "needs the pat-smart runtime dependencies (uv sync)")
class InitWritesRadarHost(_HomeCase):
    def run_init(self, radar_host):
        answers = {"Radar controller host": radar_host}
        stdin = "".join(answers.get(p, "") + "\n" for p in INIT_PROMPTS)
        result = CliRunner().invoke(cli_main.cli, ["init"], input=stdin)
        self.assertEqual(result.exit_code, 0, result.output)
        return self.env_file.read_text(encoding="utf-8")

    def test_host_given_writes_HOST_and_MODBUS_HOST(self):
        values = env_lines(self.run_init("192.0.2.10"))
        self.assertEqual(values["HOST"], "192.0.2.10")  # what the radar worker reads
        self.assertEqual(values["MODBUS_HOST"], "192.0.2.10")
        self.assertEqual(values["MODBUS_PORT"], "502")
        self.assertEqual(values["MODBUS_USBPORT"], "/dev/ttyUSB0")

    def test_no_host_leaves_HOST_out(self):
        # an empty HOST= would blank the radar worker's address; absent = its own default
        text = self.run_init("")
        values = env_lines(text)
        self.assertNotIn("HOST", values)
        self.assertNotIn("MODBUS_HOST", values)
        self.assertIn("radar worker reads HOST", text)

    def test_env_file_lines_are_plain_key_value(self):
        # systemd EnvironmentFile= does not strip trailing comments: none may follow a value
        for line in self.run_init("192.0.2.10").splitlines():
            if line and not line.startswith("#"):
                self.assertNotIn("#", line, line)

    def test_doctor_reads_HOST_from_env_file(self):
        self.run_init("192.0.2.10")
        self.assertEqual(cli_main._read_env_file()["HOST"], "192.0.2.10")


@unittest.skipUnless(HAVE_CLI_DEPS, "needs the pat-smart runtime dependencies (uv sync)")
class DoctorRadarHost(_HomeCase):
    def run_doctor(self, env_text, mode="RADAR"):
        self.config_dir.mkdir(parents=True)
        self.env_file.write_text(env_text, encoding="utf-8")
        settings = mock.Mock(
            MODE=mode, MQTT_HOST="localhost", MQTT_PORT=1883,
            MODBUS_USBPORT=str(self.home / "no-tty"), LOG_DIR=str(self.home / "logs"),
            MQTT_CERT="", MQTT_PRIVATE_KEY="", MQTT_CA="",
        )
        inactive = subprocess.CompletedProcess([], 3, stdout="inactive\n", stderr="")
        with mock.patch.object(cli_main, "_load_config", return_value=settings), \
                mock.patch.object(cli_main.socket, "create_connection", side_effect=OSError("offline")), \
                mock.patch.object(cli_main.redis, "Redis", side_effect=OSError("offline")), \
                mock.patch.object(cli_main.subprocess, "run", return_value=inactive):
            result = CliRunner().invoke(cli_main.cli, ["doctor"])
        return result.output

    def test_old_init_file_without_HOST_is_flagged(self):
        out = self.run_doctor("MODE=RADAR\nMODBUS_HOST=192.0.2.10\n")
        self.assertIn("HOST not set", out)
        self.assertIn("MODBUS_HOST=192.0.2.10", out)

    def test_HOST_set_is_ok(self):
        out = self.run_doctor("MODE=RADAR\nHOST=192.0.2.10\nMODBUS_HOST=192.0.2.10\n")
        self.assertIn("HOST=192.0.2.10", out)
        self.assertNotIn("HOST not set", out)

    def test_dropler_station_has_no_radar_row(self):
        out = self.run_doctor("MODE=DROPLER\n", mode="DROPLER")
        self.assertNotIn("Radar host", out)


@unittest.skipUnless(HAVE_CLI_DEPS, "needs the pat-smart runtime dependencies (uv sync)")
class FindPipxVenv(_HomeCase):
    def no_pipx(self):
        return mock.patch.object(cli_main.shutil, "which", return_value=None)

    def test_new_pipx_layout(self):
        python = self.make_venv(self.home / ".local" / "share" / "pipx" / "venvs")
        with self.no_pipx():
            found, _ = cli_main._find_venv_python()
        self.assertEqual(found, python)

    def test_old_pipx_layout_debian12(self):
        python = self.make_venv(self.home / ".local" / "pipx" / "venvs")
        with self.no_pipx():
            found, _ = cli_main._find_venv_python()
        self.assertEqual(found, python)

    def test_pipx_answer_comes_first(self):
        self.make_venv(self.home / ".local" / "share" / "pipx" / "venvs")
        custom = self.home / "custom-pipx" / "venvs"
        python = self.make_venv(custom)

        def fake_run(cmd, **kwargs):
            self.assertEqual(cmd[1:], ["environment", "--value", "PIPX_LOCAL_VENVS"])
            return subprocess.CompletedProcess(cmd, 0, stdout=str(custom) + "\n", stderr="")

        with mock.patch.object(cli_main.shutil, "which", return_value="/usr/bin/pipx"), \
                mock.patch.object(cli_main.subprocess, "run", side_effect=fake_run):
            found, _ = cli_main._find_venv_python()
        self.assertEqual(found, python)

    def test_pipx_without_environment_value_falls_back(self):
        python = self.make_venv(self.home / ".local" / "pipx" / "venvs")
        failed = subprocess.CompletedProcess([], 2, stdout="", stderr="unrecognized arguments")
        with mock.patch.object(cli_main.shutil, "which", return_value="/usr/bin/pipx"), \
                mock.patch.object(cli_main.subprocess, "run", return_value=failed):
            found, _ = cli_main._find_venv_python()
        self.assertEqual(found, python)

    def test_pipx_home_env(self):
        python = self.make_venv(self.home / "elsewhere" / "venvs")
        os.environ["PIPX_HOME"] = str(self.home / "elsewhere")
        with self.no_pipx():
            found, _ = cli_main._find_venv_python()
        self.assertEqual(found, python)

    def test_not_installed_lists_both_layouts(self):
        with self.no_pipx():
            found, checked = cli_main._find_venv_python()
        self.assertIsNone(found)
        self.assertIn(self.home / ".local" / "share" / "pipx" / "venvs" / "pat-smart" / "bin" / "python3", checked)
        self.assertIn(self.home / ".local" / "pipx" / "venvs" / "pat-smart" / "bin" / "python3", checked)


@unittest.skipUnless(HAVE_CLI_DEPS, "needs the pat-smart runtime dependencies (uv sync)")
class InstallWritesUnits(_HomeCase):
    def setUp(self):
        super().setUp()
        self.config_dir.mkdir(parents=True)
        self.env_file.write_text("MODE=RADAR\nHOST=192.0.2.10\n", encoding="utf-8")
        self.units = {}
        self.calls = []

    def fake_run(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        if cmd[:2] == ["sudo", "mv"]:
            self.units[Path(cmd[3]).name] = Path(cmd[2]).read_text(encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    def invoke_install(self):
        settings = mock.Mock(MODE="RADAR")
        with mock.patch.object(cli_main, "_load_config", return_value=settings), \
                mock.patch.object(cli_main.shutil, "which", return_value=None), \
                mock.patch.object(cli_main.subprocess, "run", side_effect=self.fake_run):
            return CliRunner().invoke(cli_main.cli, ["install"])

    def write_workers(self, *names):
        workers = self.config_dir / "workers"
        workers.mkdir(parents=True, exist_ok=True)
        for name in names:
            (workers / name).write_text("", encoding="utf-8")

    def test_units_use_the_venv_that_exists(self):
        python = self.make_venv(self.home / ".local" / "pipx" / "venvs")  # Debian 12 pipx
        self.write_workers("radar.py", "stream.sh", "stream_supervisor.py")
        result = self.invoke_install()
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(set(self.units), {"pat-smart-radar.service", "pat-smart-stream.service"})
        self.assertIn("ExecStart=%s " % python, self.units["pat-smart-radar.service"])
        self.assertNotIn(os.path.join(".local", "share", "pipx"), self.units["pat-smart-radar.service"])

    def test_warns_when_stream_sh_interpreter_is_absent(self):
        self.make_venv(self.home / ".local" / "pipx" / "venvs")
        self.write_workers("radar.py", "stream_supervisor.py")
        missing = self.home / "no-such-venv" / "bin" / "python3"
        (self.config_dir / "workers" / "stream.sh").write_text(
            "#!/bin/bash\nVENV_PY=%s\n" % missing, encoding="utf-8")
        result = self.invoke_install()
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("does not exist", result.output)

    def test_no_venv_stops_before_any_sudo(self):
        self.write_workers("radar.py", "stream.sh", "stream_supervisor.py")
        result = self.invoke_install()
        self.assertEqual(result.exit_code, 1)
        self.assertIn("not found", result.output)
        self.assertEqual([c for c in self.calls if c[0] == "sudo"], [])

    def test_missing_workers_stop_before_any_sudo(self):
        self.make_venv(self.home / ".local" / "share" / "pipx" / "venvs")
        self.write_workers("radar.py")
        result = self.invoke_install()
        self.assertEqual(result.exit_code, 1)
        self.assertIn("stream.sh", result.output)
        self.assertEqual([c for c in self.calls if c[0] == "sudo"], [])


if __name__ == "__main__":
    unittest.main()
