"""analysistest: synthesis makes up no metrics json.

logs/1_synth.json is what flow.sh's `openroad -metrics` writes in
do-1_synth, for the yosys engine and for OpenROAD-SYN alike. When it is
missing, the run did not finish the way the metrics say it did; an
action that writes `{}` in its place hands generate_metadata a synthesis
with no synth__* metrics, and the metadata check is then run against
nothing. The action that should have written it fails instead.
"""

load("@bazel_skylib//lib:unittest.bzl", "analysistest", "asserts")

def _impl(ctx):
    env = analysistest.begin(ctx)
    writers = []
    for action in analysistest.target_actions(env):
        outputs = [f.basename for f in action.outputs.to_list()]
        if "1_synth.json" in outputs:
            writers.append(action)
        for arg in action.argv or []:
            asserts.false(
                env,
                "echo '{}'" in arg,
                "%s makes up a metrics json: %s" % (action.mnemonic, arg),
            )
        if "1_synth.json" in outputs and action.content != None:
            asserts.true(env, False, "%s writes 1_synth.json itself" % action.mnemonic)
    asserts.equals(env, 1, len(writers), "actions declaring 1_synth.json")
    return analysistest.end(env)

synth_metrics_not_fabricated_test = analysistest.make(_impl)
