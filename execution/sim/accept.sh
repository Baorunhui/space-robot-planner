#!/usr/bin/env bash
# Own short-lived workstation session only. Invoke from repo root after resource checks.
set -euo pipefail
umask 077
[[ $# == 3 && $3 == --confirm ]] || { echo 'usage: bash execution/sim/accept.sh bindings.json NEW_DIR --confirm'; exit 2; }
: "${GPU:?select one GPU}" "${ROS_DOMAIN_ID:?select an unused domain}" "${CURIOSITY_PORT:?choose a new port}"
[[ $GPU =~ ^[0-9]+$ && $ROS_DOMAIN_ID =~ ^[1-9][0-9]?$ && $CURIOSITY_PORT =~ ^[1-9][0-9]{3,4}$ ]]
[[ $ROS_DOMAIN_ID -le 99 && $CURIOSITY_PORT -le 65535 ]]
S=/mnt/dataset/omnilrs/martian_isaacsim
export MARTIAN_ROOT=$S
bindings=$(realpath -e "$1")
out=$(realpath -m "$2")
[[ $out == "$HOME/"* && ! -e $out && -f $bindings && -f execution/sim/live.py ]]
mkdir -p "$out"
pointer=/run/user/$UID/martian-rtx-$CURIOSITY_PORT
unit=martian-rtx-$CURIOSITY_PORT.service
if [[ -e $pointer ]] || systemctl --user is-active --quiet "$unit"; then
  echo 'Choose a new private port'; exit 1
fi
{
  date -Is
  nvidia-smi --query-gpu=index,memory.free,utilization.gpu --format=csv
  free -h
  df -h "$out"
  uptime
  cat /proc/pressure/{cpu,io,memory}
} | tee "$out/admission.log"
python3 -B - "$out" <<'PY'
import os, sys, shutil, subprocess
from pathlib import Path
domain = int(os.environ["ROS_DOMAIN_ID"])
port = int(os.environ["CURIOSITY_PORT"])
for proto in ("u", "t"):
    for line in subprocess.check_output(["ss", "-Hln"+proto], text=True).splitlines():
        p = int(line.split()[3].rsplit(":", 1)[1])
        if (proto == "u" and 7400 + domain*250 <= p < 7650 + domain*250) or p == port:
            sys.exit("port or DDS domain already in use")
free, util = map(int, subprocess.check_output(["nvidia-smi", "-i", os.environ["GPU"],
    "--query-gpu=memory.free,utilization.gpu", "--format=csv,noheader,nounits"], text=True).split(","))
if free < 20000 or util >= 40 or shutil.disk_usage(sys.argv[1]).free < 10*2**30:
    sys.exit("insufficient headroom")
cpu = float(Path("/proc/pressure/cpu").read_text().split()[1].split("=")[1])
if cpu > 25:
    sys.exit("high CPU pressure")
PY
HOME="$out" bash "$S/run.sh" start 180 | tee "$out/start.log"
run=$(cat "$pointer")
[[ $run == "$out"/mars-rtx-* && -O $run && $(cat "$run/domain") == "$ROS_DOMAIN_ID" ]]
cleanup() {
  if [[ $(cat "$pointer") == "$run" ]] && systemctl --user is-active --quiet "$unit"; then
    bash "$S/run.sh" shutdown || echo 'Check status and guard summary'
  fi
  if [[ -f $run/summary.json ]]; then cat "$run/summary.json"; fi
}
trap cleanup EXIT
for ((i=0; i<670; i++)); do
  [[ -f $run/ready ]] && break
  if ! systemctl --user is-active --quiet "$unit"; then tail "$run/console.log"; exit 1; fi
  sleep 1
done
[[ -f $run/ready && ! -e $run/stop ]]
export ROS_LOCALHOST_ONLY=1 ROS_LOG_DIR="$run/ros" PYTHONDONTWRITEBYTECODE=1
export CUDA_VISIBLE_DEVICES='' MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1 PYTHONUNBUFFERED=1
extra=()
if [[ ${MOVING_TEST:-0} == 1 ]]; then extra+=(--moving-test); fi
(
  ulimit -c 0
  ulimit -v 6291456
  exec nice -n 15 taskset -c "$(cat "$run/client_core")" timeout 130 bash "$S/scripts/ros_python.sh" -B \
    -m execution.sim.live --session "$run" --out "$out/result" --bindings "$bindings" --confirm "${extra[@]}"
) 2>&1 | tee "$out/client.log"
