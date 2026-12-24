#!/usr/bin/env bash
# Long-lived Cloud Agent toolchains from docs/tools.md and review skills.
set -euo pipefail

cd /tmp

export DEBIAN_FRONTEND=noninteractive

KICAD_VERSION="10.0.9~ubuntu24.04.1"
NGSPICE_VERSION="42+ds-3build1"
JDK_VERSION="25.0.5.1+2-1~24.04.1"
POPPLER_VERSION="24.02.0-1ubuntu9.11"
JSONSCHEMA_VERSION="4.10.3-2ubuntu1"
REFERENCING_VERSION="0.31.0-1"
YAML_VERSION="6.0.1-2build2"
FREEROUTING_VERSION="2.6.0"
FREEROUTING_SHA256="dafccebde17577c6752e755eaba40504a6b37df03842b57be8b1bc9d17132445"
FREEROUTING_URL="https://github.com/freerouting/freerouting/releases/download/v${FREEROUTING_VERSION}/freerouting-cli-${FREEROUTING_VERSION}-linux-x64.tar.gz"
JAVA25_HOME="/usr/lib/jvm/java-25-openjdk-amd64"

sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  ca-certificates \
  curl \
  gnupg \
  software-properties-common

if ! grep -Rqs "kicad/kicad-10.0-releases" /etc/apt/sources.list.d; then
  sudo add-apt-repository --yes ppa:kicad/kicad-10.0-releases
  sudo apt-get update
fi

# Pin KiCad 10.0.9. Skip 3D models and docs; CLI, GUI, and libraries are enough.
sudo apt-get install -y --no-install-recommends \
  "kicad=${KICAD_VERSION}" \
  "kicad-symbols=${KICAD_VERSION}" \
  "kicad-footprints=${KICAD_VERSION}" \
  "kicad-templates=${KICAD_VERSION}" \
  "ngspice=${NGSPICE_VERSION}" \
  "openjdk-25-jdk-headless=${JDK_VERSION}" \
  "poppler-utils=${POPPLER_VERSION}" \
  "python3-jsonschema=${JSONSCHEMA_VERSION}" \
  "python3-referencing=${REFERENCING_VERSION}" \
  "python3-yaml=${YAML_VERSION}"

if ! command -v git >/dev/null 2>&1; then
  sudo apt-get install -y --no-install-recommends git
fi
if ! command -v gh >/dev/null 2>&1; then
  sudo apt-get install -y --no-install-recommends gh
fi

sudo update-alternatives --set java "${JAVA25_HOME}/bin/java"
if [ -x "${JAVA25_HOME}/bin/javac" ]; then
  sudo update-alternatives --set javac "${JAVA25_HOME}/bin/javac"
fi

need_freerouting=1
if command -v freerouting >/dev/null 2>&1; then
  if freerouting --help 2>&1 | grep -q "Freerouting CLI v${FREEROUTING_VERSION}"; then
    need_freerouting=0
  fi
fi

if [ "${need_freerouting}" -eq 1 ]; then
  tmpdir="$(mktemp -d)"
  curl -fsSL -o "${tmpdir}/freerouting-cli.tgz" "${FREEROUTING_URL}"
  echo "${FREEROUTING_SHA256}  ${tmpdir}/freerouting-cli.tgz" | sha256sum -c -
  tar -xzf "${tmpdir}/freerouting-cli.tgz" -C "${tmpdir}"
  sudo install -m 0755 "${tmpdir}/freerouting-cli" /usr/local/bin/freerouting
  rm -rf "${tmpdir}"
fi

# Headless kicad-cli needs the stock global library tables, which a fresh
# user profile does not create on its own.
kicad_cfg="${HOME}/.config/kicad/10.0"
mkdir -p "${kicad_cfg}"
cp /usr/share/kicad/template/fp-lib-table "${kicad_cfg}/fp-lib-table"
cp /usr/share/kicad/template/sym-lib-table "${kicad_cfg}/sym-lib-table"

sudo tee /etc/profile.d/kicad10-paths.sh >/dev/null <<'EOF'
export KICAD10_SYMBOL_DIR="${KICAD10_SYMBOL_DIR:-/usr/share/kicad/symbols}"
export KICAD10_FOOTPRINT_DIR="${KICAD10_FOOTPRINT_DIR:-/usr/share/kicad/footprints}"
export KICAD10_TEMPLATE_DIR="${KICAD10_TEMPLATE_DIR:-/usr/share/kicad/template}"
EOF
