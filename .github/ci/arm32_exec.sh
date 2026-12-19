#!/usr/bin/env bash
# Make 32-bit ARM (armeabi-v7a) executables runnable on this arm64 runner.
#
# Some machines behind GitHub's ubuntu-24.04-arm label run AArch32 code
# natively and some do not: there every armeabi-v7a test fails at launch with
# "Exec format error" (ENOEXEC). This script runs one test binary as a probe.
# If the kernel refuses it, the script installs qemu-user-static and registers
# it with binfmt_misc, so CTest and the Python harnesses that start the
# binaries run them under emulation unchanged. The tests are statically
# linked, so qemu needs no Android sysroot.
#
# Usage: arm32_exec.sh <probe-executable>
# Prints "mode=native" or "mode=qemu" (also to $GITHUB_OUTPUT when set) and
# fails if the probe still cannot be executed.
set -euo pipefail

probe=${1:?usage: arm32_exec.sh <probe-executable>}

# Exit 0 if the kernel refuses to execute the file (ENOEXEC), 1 if it starts.
# The probe's own exit status does not matter: only whether it can start.
refused() {
  python3 - "$1" <<'PY'
import errno, subprocess, sys
try:
    subprocess.run([sys.argv[1]], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=60)
except OSError as error:
    sys.exit(0 if error.errno == errno.ENOEXEC else 2)
sys.exit(1)
PY
}

report() {
  echo "mode=$1"
  if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "mode=$1" >> "$GITHUB_OUTPUT"; fi
}

grep -m1 -i -E '^(CPU part|model name)' /proc/cpuinfo || true

if ! refused "$probe"; then
  report native
  exit 0
fi

echo "::notice title=armeabi-v7a under qemu::This runner cannot execute 32-bit ARM natively; the armeabi-v7a tests run under qemu-user."
sudo apt-get update -qq
sudo apt-get install -y -qq qemu-user-static >/dev/null

binfmt=${BINFMT_DIR:-/proc/sys/fs/binfmt_misc}  # overridable for tests
if [ ! -e "$binfmt/register" ]; then
  sudo mount -t binfmt_misc binfmt_misc "$binfmt"
fi
# Debian's packaging may skip arm on arm64 hosts (it assumes native support),
# so register the 32-bit ARM ELF interpreter here when it is missing. F: the
# kernel opens qemu at registration, so it works for any process afterwards.
if [ ! -e "$binfmt/qemu-arm" ]; then
  magic='\x7fELF\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\x28\x00'
  mask='\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff'
  printf ':qemu-arm:M::%s:%s:/usr/bin/qemu-arm-static:F\n' "$magic" "$mask" \
    | sudo tee "$binfmt/register" >/dev/null
fi
head -n 2 "$binfmt/qemu-arm" || true

if refused "$probe"; then
  echo "::error::32-bit ARM executables still cannot run after registering qemu-arm" >&2
  exit 1
fi
report qemu
