#!/usr/bin/env bash
set -euo pipefail

REPO_OWNER="TheOpenSoft-Ltd"
REPO_NAME="Dashboard-Hardware"

# Default source: the current code of a git ref (branch, tag or commit), "main" unless told otherwise.
# The GitHub releases are far behind main, so a release is installed only when asked for (--version).
INSTALL_REF="${PAT_SMART_REF:-${INSTALL_REF:-main}}"
INSTALL_VERSION="${VERSION:-${INSTALL_VERSION:-}}"
AUTO_INSTALL="${AUTO_INSTALL:-true}"
OVERWRITE_WORKERS="${OVERWRITE_WORKERS:-false}"

OS_RELEASE_FILE="${OS_RELEASE_FILE:-/etc/os-release}"

usage() {
  cat <<USAGE
Usage: install.sh [OPTIONS]

Install PAT Smart and its workers from GitHub, for a bench or fresh build.
Fleet boards are normally built by copying a working board (README: "Building a board").

Options:
  --ref REF              Git branch, tag or commit to install (default: main;
                         env PAT_SMART_REF)
  --version VER          Install a published release instead (e.g. v0.1.0, or
                         "latest"); releases can be far behind main
  --overwrite-workers    Replace workers that the over-the-air updater manages
  --no-auto-install      Skip dependency installation
  -h, --help             Show help

Examples:
  curl -fsSL https://raw.githubusercontent.com/$REPO_OWNER/$REPO_NAME/main/scripts/install.sh | bash

  curl -fsSL https://raw.githubusercontent.com/$REPO_OWNER/$REPO_NAME/main/scripts/install.sh | bash -s -- --ref <commit>

  curl -fsSL https://raw.githubusercontent.com/$REPO_OWNER/$REPO_NAME/main/scripts/install.sh | bash -s -- --version v0.1.0

USAGE
}

log() {
  printf '[pat-smart] %s\n' "$*" >&2
}

error() {
  printf '[pat-smart][error] %s\n' "$*" >&2
  exit 1
}

print_notice() {
  log "NOTE: fleet boards are normally built by copying a working board, then installing"
  log "      libraries and VPN and testing; worker updates then arrive over the air."
  log "      This script is for a bench or fresh build. See README: \"Building a board\"."
}

detect_linux_distro() {

  [[ -f "$OS_RELEASE_FILE" ]] || error "Cannot detect Linux distribution"

  . "$OS_RELEASE_FILE"

  DISTRO_ID="$ID"
  DISTRO_VERSION="${VERSION_ID:-}"
}

install_dependencies_linux() {
  detect_linux_distro
  log "Detected Linux ($DISTRO_ID)"
  case "$DISTRO_ID" in
    ubuntu|debian|pop|linuxmint|elementary)
      UPDATE_CMD="sudo apt update"
      INSTALL_CMD="sudo apt install -y"
      PACKAGES=(
        python3
        python3-pip
        python3-venv
        git
        pipx
        redis-server
        ffmpeg
        curl
        tar
      )
      ;;
    fedora|rhel|centos|rocky|almalinux)
      UPDATE_CMD="sudo dnf check-update || true"
      INSTALL_CMD="sudo dnf install -y"
      PACKAGES=(
        python3
        python3-pip
        git
        pipx
        redis
        ffmpeg
        curl
        tar
      )
      ;;  
    arch|archarm|manjaro|endeavouros)
      UPDATE_CMD="sudo pacman -Sy"
      INSTALL_CMD="sudo pacman -S --noconfirm"
      PACKAGES=(
        python
        python-pip
        git
        python-pipx
        redis
        ffmpeg
        curl
        tar
      )
      ;;
    alpine)
      UPDATE_CMD="sudo apk update"
      INSTALL_CMD="sudo apk add"
      PACKAGES=(
        python3
        py3-pip
        git
        pipx
        redis
        ffmpeg
        curl
        tar
      )
      ;;
    *)
      error "Unsupported Linux distribution: $DISTRO_ID"
      ;;
  esac
  log "Installing dependencies..."
  eval "$UPDATE_CMD"
  $INSTALL_CMD "${PACKAGES[@]}"

  if command -v pipx >/dev/null 2>&1; then
    pipx ensurepath >/dev/null 2>&1 || true
  fi

  if command -v systemctl >/dev/null 2>&1; then

    sudo systemctl enable redis-server >/dev/null 2>&1 || true
    sudo systemctl start redis-server >/dev/null 2>&1 || true

  fi
  log "Dependencies installed successfully"
}

check_dependencies() {

  local missing=false

  command -v python3 >/dev/null 2>&1 || missing=true
  command -v git >/dev/null 2>&1 || missing=true
  command -v ffmpeg >/dev/null 2>&1 || missing=true
  command -v tar >/dev/null 2>&1 || missing=true

  if ! command -v pipx >/dev/null 2>&1; then
    missing=true
  fi

  if ! command -v redis-server >/dev/null 2>&1; then
    missing=true
  fi

  if [[ "$missing" == "true" ]]; then
    if [[ "$AUTO_INSTALL" == "true" ]]; then
      install_dependencies_linux
    else
      error "Missing required dependencies"
    fi
  fi  
  log "All dependencies available"
}

parse_args() {
  local ref_given=false version_given=false
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --ref)
        [[ $# -lt 2 ]] && error "--ref requires argument"
        INSTALL_REF="$2"
        ref_given=true
        shift 2
        ;;
      --version)
        [[ $# -lt 2 ]] && error "--version requires argument"
        INSTALL_VERSION="$2"
        version_given=true
        shift 2
        ;;
      --overwrite-workers)
        OVERWRITE_WORKERS="true"
        shift
        ;;
      --no-auto-install)
        AUTO_INSTALL="false"
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        error "Unknown option: $1"
        ;;
    esac
  done
  if [[ "$ref_given" == "true" && "$version_given" == "true" ]]; then
    error "Use either --ref or --version, not both"
  fi
  # an explicit --ref wins over a version taken from the environment
  if [[ "$ref_given" == "true" ]]; then
    INSTALL_VERSION=""
  fi
  [[ -n "$INSTALL_REF" ]] || error "Empty git ref"
}

get_latest_release() {
  local api_url="https://api.github.com/repos/$REPO_OWNER/$REPO_NAME/releases/latest"
  local body
  body="$(curl -fsSL "$api_url")" || return 1
  sed -En 's/.*"tag_name": "([^"]+)".*/\1/p' <<<"$body"
}

# Sets SOURCE_DESC and SOURCE_URL (a source archive with pyproject.toml in its top directory).
resolve_source() {
  if [[ -n "$INSTALL_VERSION" ]]; then
    local version="$INSTALL_VERSION"
    if [[ "$version" == "latest" ]]; then
      log "Fetching latest release tag..."
      version="$(get_latest_release)" || error "Could not read the latest release"
      [[ -n "$version" ]] || error "Could not read the latest release tag"
      log "Latest release: $version (releases can be far behind main; --ref main installs the current code)"
    fi
    local version_tag="$version"
    [[ "$version_tag" =~ ^v ]] || version_tag="v$version_tag"
    SOURCE_DESC="release $version_tag"
    SOURCE_URL="https://github.com/$REPO_OWNER/$REPO_NAME/releases/download/$version_tag/pat_smart-${version_tag#v}.tar.gz"
  else
    SOURCE_DESC="git ref $INSTALL_REF"
    SOURCE_URL="https://github.com/$REPO_OWNER/$REPO_NAME/archive/$INSTALL_REF.tar.gz"
  fi
}

# Downloads and unpacks SOURCE_URL into WORK_DIR; sets SRC_DIR.
fetch_source() {
  local archive="$WORK_DIR/source.tar.gz"
  log "Downloading $SOURCE_DESC..."
  curl -fsSL -o "$archive" "$SOURCE_URL" || error "Download failed: $SOURCE_URL"

  mkdir -p "$WORK_DIR/src"
  tar -xzf "$archive" -C "$WORK_DIR/src" || error "Could not unpack $archive"

  local dirs=("$WORK_DIR/src"/*/)
  [[ ${#dirs[@]} -eq 1 && -f "${dirs[0]}pyproject.toml" ]] \
    || error "Unexpected archive layout (no pyproject.toml): $SOURCE_URL"
  SRC_DIR="${dirs[0]%/}"
}

install_package() {
  local src_dir="$1"
  local installed

  # read the list first: `pipx list | grep -q` can fail under pipefail (SIGPIPE)
  installed="$(pipx list 2>/dev/null || true)"
  if grep -q "pat-smart" <<<"$installed"; then
    log "Removing old PAT Smart version..."
    pipx uninstall pat-smart >/dev/null 2>&1 || true
  fi

  log "Installing PAT Smart ($SOURCE_DESC)..."
  pipx install "$src_dir" >&2 || error "pipx install failed"

  local venvs
  venvs="$(pipx environment --value PIPX_LOCAL_VENVS 2>/dev/null || true)"
  if [[ -n "$venvs" ]]; then
    log "pat-smart venv: $venvs/pat-smart"
  fi
}

copy_workers() {
  local worker_src="$1/src/pat_smart/modules/workers"
  local worker_dest="$HOME/.config/pat-smart/workers"

  [[ -d "$worker_src" ]] || error "No workers in the downloaded source: $worker_src"

  # WORKERS_VERSION is written only by the over-the-air worker updater: that board's workers are
  # managed (signed, with rollback) and a plain copy over them would bypass it.
  if [[ -f "$worker_dest/WORKERS_VERSION" && "$OVERWRITE_WORKERS" != "true" ]]; then
    log "Workers NOT copied: $worker_dest is managed by the over-the-air updater"
    log "  (WORKERS_VERSION $(tr -dc '0-9' < "$worker_dest/WORKERS_VERSION")). Use --overwrite-workers to replace them."
    return 0
  fi

  mkdir -p "$worker_dest"
  cp -r "$worker_src"/* "$worker_dest/"
  log "Workers copied to:"
  log "  $worker_dest"
}

main() {
  parse_args "$@"
  print_notice

  log "Checking dependencies..."
  check_dependencies

  resolve_source
  log "Source: $SOURCE_DESC"

  WORK_DIR="$(mktemp -d)"
  trap 'rm -rf "${WORK_DIR:-}"' EXIT

  # cleanup local conflicting installs
  rm -f "$HOME/.local/bin/pat-smart" 2>/dev/null || true

  fetch_source
  install_package "$SRC_DIR"
  copy_workers "$SRC_DIR"
  cat <<EOF

✅ PAT Smart installation complete ($SOURCE_DESC)

Next steps:
  pat-smart init
  pat-smart install
  pat-smart doctor

Not done by this script (see README "Building a board"): MQTT certificates,
VPN, sudoers, the fleet healer and the over-the-air worker updater.

Workers:
  ~/.config/pat-smart/workers/

Logs:
  ~/.local/state/pat-smart/logs/

Update (bench board; fleet boards get worker updates over the air):
  curl -fsSL https://raw.githubusercontent.com/$REPO_OWNER/$REPO_NAME/main/scripts/install.sh | bash

Uninstall:
  pipx uninstall pat-smart
  rm -rf ~/.config/pat-smart

EOF
}
if [[ "${BASH_SOURCE[0]-$0}" == "$0" ]]; then
  main "$@"
fi