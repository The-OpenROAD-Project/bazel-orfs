#!/bin/sh
# The repair-scope campaign: every arm of every design through global
# route, the floorplan, cts and grt logs fetched, then collected into
# docs/studies/repair-scope/results.json. Resumable: a finished arm is a
# cache hit. All arms run the same way (the remote executor configured
# in ~/.bazelrc, or locally with --remote_executor=), so their stage
# times compare. Extra arguments go to bazelisk build.
set -u
cd "$(dirname "$0")/../.."
targets=$(bazelisk query 'attr(name, "_(ctl|pe|pe_r2r)_(floorplan|cts|grt|grt_report)$", //test/repair_noise:all)' 2>/dev/null)
echo "campaign: $(echo "$targets" | wc -l) targets, start $(date -u +%FT%TZ)"
# shellcheck disable=SC2086
bazelisk build --keep_going --output_groups=logs,default "$@" $targets
echo "campaign: build exit $?, $(date -u +%FT%TZ)"
python3 -I test/repair_noise/repair_scope.py collect
python3 -I test/repair_noise/repair_scope.py report
