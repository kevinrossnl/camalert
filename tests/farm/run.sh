#!/bin/sh
# Every test of the Enigma2 plugin in enigma2 itself, in one command:   sh tests/farm/run.sh [options of pytest]
#
#   DVB_TESTFARM            folder or address (pip) of the test farm; not needed when it is installed already
#   CAMALERT_FARM_IMAGE     an image of a receiver (zip for a usb stick, or its rootfs.tar.bz2); without it the tests
#                           of the package are skipped
#   CAMALERT_FARM_OUT       folder for the report (default tests/farm/out)
#   CAMALERT_FARM_CPUS      processors for enigma2 (default 3; the pretended cameras use one more)
#   CAMALERT_FARM_NAME      what the names of images and containers start with (default camalert-farm)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${CAMALERT_FARM_OUT:-$here/out}
name=${CAMALERT_FARM_NAME:-camalert-farm}
python=${PYTHON:-python3}
mkdir -p "$out"
if [ -n "${DVB_TESTFARM:-}" ]; then
  [ -x "$out/venv/bin/python" ] || "$python" -m venv "$out/venv"
  python=$out/venv/bin/python
  "$python" -m pip install --quiet "$DVB_TESTFARM" pillow
fi
{
  echo "devices:"
  echo "  pc:"
  echo "    kind: pc"
  echo "    impact: reversible"
  echo "    settings: {name: $name-pc, cpus: ${CAMALERT_FARM_CPUS:-3}}"
  if [ -n "${CAMALERT_FARM_IMAGE:-}" ]; then
    echo "  image:"
    echo "    kind: image"
    echo "    impact: reversible"
    echo "    settings: {name: $name-image, cpus: ${CAMALERT_FARM_CPUS:-3}, file: \"$CAMALERT_FARM_IMAGE\"}"
  fi
} > "$out/devices.yaml"
cd "$here"
export CAMALERT_FARM_NAME="$name"
exec "$python" -m pytest -c pytest.ini --dut-config "$out/devices.yaml" --dut-impact=reversible \
  --dut-report "$out/report" --junitxml="$out/junit.xml" "$@"
