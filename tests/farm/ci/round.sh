#!/bin/sh
# One part of the CI round:   sh tests/farm/ci/round.sh test_mqtt.py ...
# Other rounds use this computer too: wait for 8 GB of free memory, at most 5 minutes.
set -eu
tries=30
while free=$(awk '/^MemAvailable/ {print int($2 / 1048576)}' /proc/meminfo); [ "$free" -lt 8 ]; do
  tries=$((tries - 1))
  [ "$tries" -gt 0 ] || { echo "only $free GB of memory free: no round, start it again later"; exit 1; }
  sleep 10
done
echo "$free GB of memory free"
exec timeout 2900 sh "$(dirname "$0")/../run.sh" "$@"
