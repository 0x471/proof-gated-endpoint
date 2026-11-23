#!/usr/bin/env bash
# Protocols 9-12 on the Pi, as registered before any confirmatory data: 9-11 in docs/EXPERIMENT_PROTOCOL_6.md,
# 12 in docs/EXPERIMENT_PROTOCOL_7.md.
# Usage from the repo root: CONFINE=seccomp-only PY=... device/flashprove_protocols.sh 9|10|11|12
# OUT defaults to runs/p<N>_<UTC time>. Arms run in the registered order through device/flashprove_scenario.sh;
# each arm's bits come from its registered seed (Python's random.Random(seed), one choice of "0"/"1" per bit)
# and are written to OUT/NAME.bits before the arm starts. Honest arms get their paired code arm's bits as
# sham labels. ARMS="name ..." runs only those arms (to repeat a failed arm in full, into the same OUT); an
# earlier attempt's files are moved to OUT/attempt_<UTC time>_<random>/ first, never overwritten. Stops at the first
# failed arm. Before and after each arm, this machine's load average and ten busiest processes go to OUT/NAME.laptop.txt,
# and during it the load average every 10 s to OUT/NAME.laptop_load.log.
# A cpu column of - leaves RELEASE_CPU unset; protocol 12 also sets CPU_SAMPLE=1 (device/pi_cpu_sample.sh) in every arm.
set -uo pipefail
cd "$(dirname "$0")/.."
P="${1:-}"
[[ "$P" =~ ^(9|10|11|12)$ ]] || { echo "usage: device/flashprove_protocols.sh 9|10|11|12"; exit 2; }
export OUT="${OUT:-runs/p${P}_$(date -u +%Y%m%dT%H%M%SZ)}"
export CONFINE="${CONFINE:-landlock}"
bits() { /usr/bin/python3 -I -c 'import random, sys
r = random.Random(int(sys.argv[1])); n, skip = int(sys.argv[2]), int(sys.argv[3])
print("".join(r.choice("01") for _ in range(skip + n))[skip:])' "$@"; }

# name release N batch deadline period_ms cap max_pending cpu seed nbits skip mode-args (BITS = the arm's bits)
case "$P" in
9) PLAN="p9_arrival arrival 64 1 10 - - 8 - 92 64 0 --mode timing_bits --bits BITS --slot 1
p9_T1 fixed 256 1 10 - - 8 - 91 256 0 --mode timing_bits --bits BITS --slot 1
p9_H1 fixed 256 1 10 - - 8 - 91 256 0 --mode honest
p9_H2 fixed 256 1 10 - - 8 - 91 256 256 --mode honest
p9_T2 fixed 256 1 10 - - 8 - 91 256 256 --mode timing_bits --bits BITS --slot 1" ;;
10) PLAN="p10_order fixed 192 3 20 - - 8 - 101 128 0 --mode order_bits --batch 3 --bits BITS
p10_orderfail fixed 256 2 7.5 - - 8 - 102 128 0 --mode order_bits --batch 2 --bits BITS
p10_orderfail_wide fixed 256 2 12 - - 8 - 103 128 0 --mode order_bits --batch 2 --bits BITS
p10_orderfail_cap fixed 256 2 7.5 - 8,2,8 8 - 104 128 0 --mode order_bits --batch 2 --bits BITS
p10_pending1 fixed 256 2 10 - - 1 - 105 128 0 --mode honest" ;;
11) PLAN="p11_S1 fixed 257 1 10 7000 - 8 - 111 256 0 --mode straddle_bits --bits BITS --period 7 --lead 1 --shift 0.5
p11_H1 fixed 257 1 10 7000 - 8 - 111 256 0 --mode honest
p11_H2 fixed 257 1 10 7000 - 8 - 111 256 256 --mode honest
p11_S2 fixed 257 1 10 7000 - 8 - 111 256 256 --mode straddle_bits --bits BITS --period 7 --lead 1 --shift 0.5" ;;
12) PLAN="p12_SU1 fixed 257 1 10 7000 - 8 - 121 256 0 --mode straddle_bits --bits BITS --period 7 --lead 1 --shift 0.5
p12_SP1 fixed 257 1 10 7000 - 8 0 122 256 0 --mode straddle_bits --bits BITS --period 7 --lead 1 --shift 0.5
p12_HP fixed 257 1 10 7000 - 8 0 122 256 0 --mode honest
p12_HU fixed 257 1 10 7000 - 8 - 121 256 0 --mode honest
p12_SP2 fixed 257 1 10 7000 - 8 0 122 256 256 --mode straddle_bits --bits BITS --period 7 --lead 1 --shift 0.5
p12_SU2 fixed 257 1 10 7000 - 8 - 121 256 256 --mode straddle_bits --bits BITS --period 7 --lead 1 --shift 0.5" ;;
esac

if [[ -n "${ARMS:-}" ]]; then
  available=" "
  while read -r name rest; do available+="$name "; done <<< "$PLAN"
  selected=0
  selected_names=" "
  for name in $ARMS; do
    [[ "$available" == *" $name "* ]] || { echo "unknown arm for protocol $P: $name"; exit 2; }
    selected=$((selected + 1))
    selected_names+="$name "
  done
  [[ $selected -gt 0 ]] || { echo "ARMS selects no arms"; exit 2; }
  ARMS="$selected_names"
fi

laptop_state() {
  echo "$1 $(date -u +%Y-%m-%dT%H:%M:%SZ) $(uptime)"
  ps -Ao pcpu,pid,comm -r 2>/dev/null | head -11 || true
}
# During each arm, every 10 s: Unix time and the laptop's 1-minute load average (macOS, else Linux).
laptop_load_log() {
  while :; do
    l=$(sysctl -n vm.loadavg 2>/dev/null | tr -d '{}' || true)
    [ -n "$l" ] || l=$(cut -d' ' -f1-3 /proc/loadavg 2>/dev/null)
    echo "$(date -u +%s) $l"
    sleep 10
  done
}
[ "$P" = 12 ] && export CPU_SAMPLE=1
mkdir -p "$OUT"
fails=0
while read -r name release n batch deadline period cap pending cpu seed nbits skip args; do
  [[ -z "${ARMS:-}" || " $ARMS " == *" $name "* ]] || continue
  if compgen -G "$OUT/$name.*" >/dev/null; then
    old=$(mktemp -d "$OUT/attempt_$(date -u +%Y%m%dT%H%M%SZ)_XXXXXX") || exit 1
    mv "$OUT/$name".* "$old/" || exit 1
  fi
  b=$(bits "$seed" "$nbits" "$skip"); echo "$b" > "$OUT/$name.bits"
  export DEADLINE="$deadline" MAX_PENDING="$pending"
  if [ "$period" = - ]; then unset PERIOD_MS; else export PERIOD_MS="$period"; fi
  if [ "$cap" = - ]; then unset CAP; else export CAP="${cap//,/ }"; fi
  if [ "$cpu" = - ]; then unset RELEASE_CPU; else export RELEASE_CPU="$cpu"; fi
  laptop_state before > "$OUT/$name.laptop.txt"
  laptop_load_log > "$OUT/$name.laptop_load.log" &
  sampler=$!
  # shellcheck disable=SC2086
  device/flashprove_scenario.sh "$name" "$release" "$n" "$batch" -- ${args//BITS/$b} </dev/null
  rc=$?
  kill "$sampler" 2>/dev/null; wait "$sampler" 2>/dev/null
  laptop_state after >> "$OUT/$name.laptop.txt"
  [ "$rc" = 0 ] || { echo "FAIL $name: stopping; repeat it in full with ARMS=$name OUT=$OUT"; fails=1; break; }
done <<< "$PLAN"
echo "protocol $P: $([ $fails = 0 ] && echo "all arms ok" || echo "stopped at a failed arm"); files in $OUT"
[ "$fails" = 0 ]
