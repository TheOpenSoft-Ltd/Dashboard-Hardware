# Agent Guidelines for pat-smart (Dashboard-Hardware)

## Project Overview

pat-smart is a Python TUI application for monitoring MQTT and MODBUS devices. It uses the Textual framework for the UI, pydantic for configuration, and supports MQTT/Modbus communication.

- **Python**: 3.11+
- **Package Manager**: uv
- **Entry Point**: `pat-smart` command (defined in pyproject.toml)

---

## Build & Run Commands

### Install Dependencies
```bash
uv sync
```

### Run Application
```bash
pat-smart
```

### Run in Development Mode
```bash
# Using uv run with textual CLI
uv run textual run --dev pat_smart.__main__:run
```

### Run Dev Console (for debugging)
```bash
# Terminal 1: Start dev console
uv run textual console

# Terminal 2: Run app in dev mode
uv run textual run --dev pat_smart.__main__:run
```

### Serve App in Browser
```bash
uv run textual serve pat_smart.__main__:run
```

### CLI Commands
`pat-smart` with no command opens the TUI. The commands (see `src/pat_smart/cli/main.py`):

| Command | What it does |
|---|---|
| `pat-smart init` | write `~/.config/pat-smart/.env` (prompts) |
| `pat-smart install` | find the pipx venv, write + enable + start the systemd units for `MODE` |
| `pat-smart mode DROPLER\|RADAR\|FULL` | change `MODE` in `.env` |
| `pat-smart reload` | daemon-reload, stop units not in `MODE`, restart the rest |
| `pat-smart status` | active / enabled state of the units |
| `pat-smart logs [dropler\|radar\|stream] [-f] [-n N]` | journalctl of the units |
| `pat-smart env` | print `.env` (values are not masked) |
| `pat-smart doctor` | check config, MQTT, Redis, Modbus port, radar `HOST`, units, log dir, certificates |
| `pat-smart uninstall [--purge]` | remove the units (and config + logs with `--purge`) |

There is no `sandbox` or `check-connection` command; the sandbox code in
`modules/sandbox/` is not wired to the CLI.

### Run Tests
```bash
# all tests (stdlib unittest)
uv run python -m unittest discover -s tests -p "test_*.py" -v

# one module / one test
uv run python -m unittest tests.test_cli_install -v
uv run python -m unittest tests.test_cli_install.FindPipxVenv.test_old_pipx_layout_debian12 -v

# the workers bundle check CI runs: stages the OTA bundle, runs ota/selftest.py and ALL tests
python build_workers.py --check
```

---

## Code Style Guidelines

### Formatting Tools
- **black**: Code formatter (line-length: 88, configured in pyproject.toml)
- **isort**: Import sorter (profile: black)

```bash
# Format all code
black src/ tests/

# Sort imports
isort src/ tests/
```

### Type Hints
- Use Python 3.11+ type hints (`|` union types, not `Union`)
- Add return type annotations to all functions/methods
- Use `# type: ignore` sparingly

### Naming Conventions
- **Classes**: PascalCase (`MQTTClient`, `MainScreen`)
- **Functions/Methods**: snake_case (`connect()`, `_heartbeat_loop`)
- **Constants**: UPPER_SNAKE_CASE (`STATUS_INTERVAL`)
- **Files**: snake_case (`mqtt_client.py`, `data_sensor.py`)

### Import Organization
Order (isort handles this automatically):
1. Standard library
2. Third-party packages
3. Local application imports

Example:
```python
import json
import socket
import threading

import paho.mqtt.client as mqtt
from pydantic import ValidationError
from textual.app import App

from pat_smart.common.enum import SensorStatusType
from pat_smart.config import Settings
```

### Error Handling
- Use specific exception types (e.g., `ConnectionRefusedError`, `socket.timeout`)
- Avoid bare `except:` clauses
- Use try/except blocks for expected error conditions
- Log errors appropriately using the project's logging utility

### Project Structure
```
src/pat_smart/
├── __main__.py          # Entry point
├── app.py               # Main Textual app
├── config.py            # Pydantic settings
├── style.css            # TUI styles
├── cli/
│   └── main.py          # CLI commands
├── common/
│   ├── enum.py          # Enumerations
│   └── constants.py     # Constants
├── modules/
│   ├── sandbox/         # Sandbox runner/worker (not wired to the CLI)
│   └── workers/         # Station workers: radar.py, dropler.py, stream.sh, stream_supervisor.py
├── services/
│   ├── file/            # File service
│   ├── mqtt/            # MQTT client
│   └── redis/           # Redis client
├── utils/
│   ├── generator.py     # Utilities
│   └── logger.py        # Logging
└── widgets/             # Textual widgets (body/, header/)

build_workers.py         # stage / check / sign the worker OTA bundle
ota/                     # selftest.py + WORKERS_VERSION (go into the bundle); workers-selfupdate.sh / workers-rollback.sh (the updater)
dist/                    # the SIGNED worker bundle the fleet pulls from main (do not edit by hand)
scripts/install.sh       # bench / fresh-build installer (not the fleet build process, see README)
tests/                   # unittest suites
```

### Workers and the over-the-air bundle
The files in `src/pat_smart/modules/workers/` run on every station. Boards pull them from
`dist/` on `main` as a signed bundle (canary first, then a percentage). A change to a worker
needs `ota/WORKERS_VERSION` bumped and a signed release built with `build_workers.py`; the
signing key never reaches GitHub. Changes to the CLI, `scripts/` or docs do not reach boards.

### Configuration
- Use Pydantic `BaseSettings` with `SettingsConfigDict` for environment-based config
- Store sensitive config in `.env` file
- Use type annotations for all settings fields

### Concurrency
- Use `threading` for background tasks (e.g., heartbeat)
- Use `threading.Event` for thread synchronization
- Set daemon=True for background threads

---

## Testing

Tests are stdlib `unittest` modules in `tests/` (`test_*.py`); see "Run Tests" above.

- `test_build_workers.py`, `test_workers_selfupdate.py`: the OTA bundle and the updater script
- `test_radar_current.py`, `test_dropler_ldfm.py`, `test_station_status.py`,
  `test_stream_supervisor.py`: the workers, run up to their main loop with the network
  libraries stubbed (the way `ota/selftest.py` does it)
- `test_cli_install.py`: `init` / `install` set-up; needs the runtime dependencies
  (`uv sync`) and skips without them

On CI, `python build_workers.py --check` runs every test with a Python that has only
`cryptography` installed, so a new test must not fail to import without the other
dependencies (skip instead).

---

## Dependencies

Key dependencies (from pyproject.toml):
- `paho-mqtt` - MQTT client
- `pymodbus` - Modbus client
- `pydantic` / `pydantic-settings` - Configuration
- `textual` - TUI framework
- `redis` - Redis client
- `python-dotenv` - `.env` loading in the workers
- `rich-click` - CLI framework
- `typer` - CLI framework

---

## Notes

- The application uses TLS for MQTT connections (configured in mqtt/client.py)
- LWT (Last Will and Testament) is configured for sensor status
- The project uses a virtual environment (`.venv/`) managed by uv
- Configuration is loaded from `~/.config/pat-smart/.env` (written by `pat-smart init`); the
  systemd units pass it to the workers with `EnvironmentFile=`
- The radar worker reads its controller address from `HOST`, not `MODBUS_HOST`