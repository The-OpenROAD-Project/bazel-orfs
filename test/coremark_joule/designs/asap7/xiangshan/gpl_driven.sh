#!/bin/sh
# gpl_driven.sh PART LOG OUT: whether a part's global placement (LOG, its
# 3_3_place_gp.log) ran with both its drivers; the counts go to OUT, and a
# part without either fails.
#
# Neither driver says so in the exit status when it does not run. The
# timing-driven driver prints GPL-0100 ("Timing-driven iteration N/M")
# at each net reweight, virtual or not. The routability-driven driver
# prints GPL-0041 ("Routability step N at overflow O: weighted congestion
# ...") at each step of its schedule, also when the congestion is under
# the target and no cell is inflated. A placement converges only past the
# schedule's first overflow, so routability on means one step at least,
# unless every step is below the target overflow (GPL-0437) and none runs.
set -eu
part=$1
log=$2
out=$3
if [ ! -r "$log" ]; then
  echo "$part: no global placement log $log" >&2
  exit 1
fi
timing=$(grep -c 'GPL-0100\] Timing-driven iteration' "$log" || true)
routability=$(grep -c 'GPL-0041\] Routability step' "$log" || true)
echo "$part: $timing timing-driven iterations, $routability routability steps" | tee "$out"
if [ "$timing" -gt 0 ] && [ "$routability" -gt 0 ]; then
  exit 0
fi
echo "$part: global placement ran without one of its drivers" >&2
exit 1
