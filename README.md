# 🚀 PAT Smart CLI Installation Guide

### 📖 Overview

PAT Smart is a CLI-based monitoring and worker management tool for:

* MQTT
* Modbus TCP/RS485
* Redis
* RTSP/RTMP streaming
* Systemd service management
* IoT monitoring

The CLI provides:

* Installation
* Configuration
* Service management
* Diagnostics
* Log viewing
* Worker reloads

---

# ⚙️ Installation

> Fleet boards are normally built by copying a working board, not with this installer.
> Read [Building a board](#building-a-board) first.

### ⚡ Quick Install

Run:

```bash
curl -fsSL https://raw.githubusercontent.com/TheOpenSoft-Ltd/Dashboard-Hardware/main/scripts/install.sh | bash
```

This installer automatically installs:

* Python 3
* pipx
* Redis
* FFmpeg
* Git
* PAT Smart (the current code of the `main` branch)
* The workers, into `~/.config/pat-smart/workers/`

### 📦 Install a Specific Commit, Branch or Release

By default the installer takes the current code of `main`. Pin another git ref
(branch, tag or commit) with `--ref` or `PAT_SMART_REF`:

```bash
curl -fsSL https://raw.githubusercontent.com/TheOpenSoft-Ltd/Dashboard-Hardware/main/scripts/install.sh | bash -s -- --ref <commit>
```

Or install a published release with `--version`. The only release, `v0.1.0`, is far
behind `main`; use it only when that is what you want:

```bash
curl -fsSL https://raw.githubusercontent.com/TheOpenSoft-Ltd/Dashboard-Hardware/main/scripts/install.sh | bash -s -- --version v0.1.0
```

If `~/.config/pat-smart/workers/` already holds a set managed by the over-the-air
worker updater (it has a `WORKERS_VERSION` file), the installer leaves those workers
alone. Add `--overwrite-workers` only if you really mean to replace them.

# Manual Installation

### Install from a Source Checkout

```bash
pipx install ./Dashboard-Hardware
mkdir -p ~/.config/pat-smart/workers
cp Dashboard-Hardware/src/pat_smart/modules/workers/* ~/.config/pat-smart/workers/
```

`pat-smart install` stops with a clear message if the worker files are missing.

---

# Building a board

**Fleet boards are built by copying a working board**, then installing the libraries,
VPN and the rest of the provisioning, and testing.
After that, the fleet healer and the over-the-air worker updater keep it current:
worker updates are signed bundles published from this repo's `main` branch (`dist/`),
rolled out to a canary first, then to a percentage of the fleet. The installer in this
repo is **not** that process; use it for a bench board or a fresh build.

What `scripts/install.sh` + `pat-smart init` + `pat-smart install` do:

* install the system packages (Python 3, pipx, Redis, FFmpeg, Git)
* `pipx install` PAT Smart from a git ref (default `main`) or a release (`--version`)
* copy the workers into `~/.config/pat-smart/workers/` (not over a set the
  over-the-air updater manages)
* `init` writes `~/.config/pat-smart/.env`
* `install` writes, enables and starts the systemd units for the `MODE`

What they do **not** do (this comes from provisioning outside this repo and from the
fleet healer repo):

* MQTT client certificates and broker credentials
* VPN
* sudoers rules (the healer and the worker updater restart units through them)
* the fleet healer itself, and the over-the-air worker updater it runs
  (`ota/workers-selfupdate.sh` here is what it runs)
* station-specific settings such as `RTSP_URL` / `RTMP_URL`, `FLOW_SENSOR` and the
  `LDFM_*` keys

What the workers assume about the board:

* **User `admin`, home `/home/admin`.** `stream.sh` runs
  `/home/admin/.local/share/pipx/venvs/pat-smart/bin/python3`. When that file does not
  exist it falls back to `/usr/bin/python3`: the stream still runs, but without
  `paho-mqtt` in the system Python it reports no MQTT status. `pat-smart install` warns
  when this path is missing.
* **The pipx venv under `~/.local/share/pipx/venvs/pat-smart`.** Besides `stream.sh`,
  the over-the-air updater runs its self-test with that interpreter (falling back to
  `python3`). Older pipx (Debian 12) keeps venvs in `~/.local/pipx/venvs/` instead;
  `pat-smart install` finds either, but for `stream.sh` and the updater link it:

  ```bash
  mkdir -p ~/.local/share/pipx/venvs
  ln -s ~/.local/pipx/venvs/pat-smart ~/.local/share/pipx/venvs/pat-smart
  ```

* **`HOST` in `.env` on radar stations** (see Initial Setup below).

---

# Update PAT Smart

On a bench board, re-run the installer. Fleet boards get worker updates over the air;
re-running the installer there does not touch an updater-managed worker set.

```bash
curl -fsSL https://raw.githubusercontent.com/TheOpenSoft-Ltd/Dashboard-Hardware/main/scripts/install.sh | bash
```

---

# Uninstall

## 🧹 Remove PAT Smart Package

```bash
pipx uninstall pat-smart
```

## 🗂️ Remove Configuration

```bash
rm -rf ~/.config/pat-smart
```

## 📜 Remove Logs

```bash
rm -rf ~/.local/state/pat-smart
```

---

# 🛠️ Initial Setup

After installation:

```bash
pat-smart init
```

This command creates:

```text
~/.config/pat-smart/.env
```

The CLI will ask for:

* MQTT settings
* Device information
* Redis configuration
* Modbus configuration
* Certificates
* Operating mode

The radar worker reads its controller address from `HOST` (and always uses Modbus TCP
port 502). `init` writes the address you give as both `HOST` and `MODBUS_HOST`; left
empty, no `HOST` is written and the radar worker uses its built-in default address.
`pat-smart doctor` warns when `HOST` is missing on a radar station.

---

# Install Services

After initialization:

```bash
pat-smart install
```

This command:

* Finds the pat-smart pipx venv (asks pipx, then checks `~/.local/share/pipx/venvs/`
  and `~/.local/pipx/venvs/`, the older pipx location used on Debian 12)
* Checks that the worker files are in `~/.config/pat-smart/workers/`
* Creates systemd services that run the workers with that venv's Python
* Enables auto start
* Starts PAT Smart workers

---

# 🔄 Operating Modes

PAT Smart supports 3 modes.

## DROPLER

Runs:

* Dropler worker
* Stream worker

```bash
pat-smart mode DROPLER
```

---

## RADAR

Runs:

* Radar worker
* Stream worker

```bash
pat-smart mode RADAR
```

---

## FULL

Runs:

* Dropler worker
* Radar worker
* Stream worker

```bash
pat-smart mode FULL
```

---

## Flow sensor model (`FLOW_SENSOR`)

The Dropler worker drives one of two flow sensors, chosen in `.env` (workers v7):

| `FLOW_SENSOR` | Sensor | Notes |
|---|---|---|
| `JGDP` (default) | JGDP-F22D150 Doppler probe (in the water) | unchanged behaviour |
| `LDFM` | JET LDFM radar flowmeter (above the water) | velocity **and** water level from one unit |

Both are RS485 Modbus-RTU, 9600 8N1, address 1. The worker uses `MODBUS_USBPORT` when that device
exists; otherwise (workers v9) it auto-detects the first `/dev/ttyUSB*`, then the first `/dev/ttyACM*`
(the CM5 (IRIV) on-board port), and logs the port it chose. With more than one serial adapter on a
board, set `MODBUS_USBPORT` to the right one (its `/dev/serial/by-id/...` path is stable).

With `FLOW_SENSOR=LDFM` on a `MODE=DROPLER` station the worker also publishes the meter's water level
(as the level worker would) and reports the station as level + flow (`mode: FULL`); set
`LDFM_PUBLISH_LEVEL=0` to turn that off. Every status/heartbeat names the sensor (`sensor_model`), and the
LDFM heartbeat carries `sensor_info` (the meter's model code, version and settings).

LDFM settings, written to the meter at start-up only when set and different, then read back
(leave a key out to keep what the vendor's Bluetooth app set):

| Key | Meaning | Factory value (why it matters) |
|---|---|---|
| `LDFM_INSTALL_HEIGHT_CM` | radar to the pipe/channel bed, cm | 10000 = 100 m: **no water level** until set |
| `LDFM_SECTION_SHAPE` | `circle`, `rectangle`, `trapezoid` | rectangle |
| `LDFM_SECTION_P1_CM` | circle: diameter; rectangle: width; trapezoid: top width | 1 cm: **flow stays ~0** |
| `LDFM_SECTION_P2_CM` / `LDFM_SECTION_P3_CM` | trapezoid bottom width / height (rectangle height in P3) | 1 cm |
| `LDFM_DIRECTION_FILTER` | direction to DROP: `none`, `towards`, `away` | `away`: **flow reads 0** if the water runs away from the radar |
| `LDFM_SILT_MM` | silt on the bed, mm | 100 mm: flow reads low |

Any factory value still in place is logged as `LDFM WARNING` and listed in the heartbeat.

```bash
# example: radar 2.20 m above the bed of a 1.20 m round pipe, facing upstream, clean pipe
FLOW_SENSOR=LDFM
MODBUS_USBPORT=/dev/ttyACM0
LDFM_INSTALL_HEIGHT_CM=220
LDFM_SECTION_SHAPE=circle
LDFM_SECTION_P1_CM=120
LDFM_DIRECTION_FILTER=none
LDFM_SILT_MM=0
```

---

# Apply Mode Changes

After changing mode:

```bash
pat-smart reload
```

The reload command:

* Stops unused services
* Restarts required services
* Reloads systemd

---

# 📊 Service Status

Check service status:

```bash
pat-smart status
```

Example:

```text
📊 PAT SMART STATUS

┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━┓
┃ Service                    ┃ Active     ┃ Enabled    ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━┩
│ pat-smart-dropler.service  │ ✅ active  │ ✅ enabled │
│ pat-smart-stream.service   │ ✅ active  │ ✅ enabled │
└────────────────────────────┴────────────┴────────────┘
```

---

# 🩺 Diagnostics

Run full diagnostics:

```bash
pat-smart doctor
```

Checks:

* MQTT connectivity
* Redis connectivity
* Modbus permissions
* Radar controller address (`HOST`, warning only)
* Certificates
* Service status
* Filesystem access
* Configuration validation

Example:

```text
❌ Doctor found 2 error(s)
```

---

# 📜 Logs

## Show Logs

```bash
pat-smart logs
```

---

## Follow Logs

```bash
pat-smart logs -f
```

---

## Show Specific Service Logs

Dropler:

```bash
pat-smart logs dropler
```

Radar:

```bash
pat-smart logs radar
```

Stream:

```bash
pat-smart logs stream
```

---

# 🌍 Show Environment Configuration

```bash
pat-smart env
```

Displays current configuration values exactly as stored in `~/.config/pat-smart/.env`.

Values are **not** masked: do not paste the output anywhere public.

---

# 🔁 Reload Services

```bash
pat-smart reload
```

This command:

* Reloads systemd
* Stops unrelated services
* Restarts required workers

---

# 🗑️ Remove Services

```bash
pat-smart uninstall
```

---

# Remove Services and Data

```bash
pat-smart uninstall --purge
```

This removes:

* systemd services
* configuration
* logs

---

# 📁 Service Files

Systemd services are installed to:

```text
/etc/systemd/system/
```

Workers are stored at:

```text
~/.config/pat-smart/workers/
```

Logs are stored at:

```text
~/.local/state/pat-smart/logs/
```

---

# 🐧 Useful Linux Commands

## Journalctl

```bash
journalctl -u pat-smart-dropler.service
```

Follow logs:

```bash
journalctl -fu pat-smart-dropler.service
```

---

## Restart Service

```bash
sudo systemctl restart pat-smart-dropler.service
```

---

## Stop Service

```bash
sudo systemctl stop pat-smart-dropler.service
```

---

## Start Service

```bash
sudo systemctl start pat-smart-dropler.service
```

---

# 🚨 Troubleshooting

## pipx Not Found

Install:

```bash
sudo apt install -y pipx
```

Then:

```bash
pipx ensurepath
```

Reconnect SSH.

---

## Redis Connection Failed

Start Redis:

```bash
sudo systemctl enable redis-server
sudo systemctl start redis-server
```

---

## FFmpeg Missing

Install:

```bash
sudo apt install -y ffmpeg
```

---

## MQTT Connection Failed

Check:

```bash
pat-smart doctor
```

Verify:

* MQTT host
* MQTT port
* certificates
* firewall

---

# ✅ Recommended Deployment Flow

For a bench board or a fresh build. Fleet boards: see [Building a board](#building-a-board).

## 1. Install

```bash
curl -fsSL https://raw.githubusercontent.com/TheOpenSoft-Ltd/Dashboard-Hardware/main/scripts/install.sh | bash
```

---

## 2. Initialize Configuration

```bash
pat-smart init
```

---

## 3. Install Services

```bash
pat-smart install
```

---

## 4. Verify

```bash
pat-smart doctor
```

---

## 5. Check Status

```bash
pat-smart status
```

---

## 6. Follow Logs

```bash
pat-smart logs -f
```
