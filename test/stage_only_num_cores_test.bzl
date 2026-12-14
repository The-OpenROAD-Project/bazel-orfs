"""analysistest: a stage's NUM_CORES reaches its own action only.

NUM_CORES set on one stage is in that stage's action environment, and in
none of the argument files the stage writes for the stages and runs after
it to read, so a stage's thread count re-keys nothing downstream.
"""

load("@bazel_skylib//lib:unittest.bzl", "analysistest", "asserts")

def _impl(ctx):
    env = analysistest.begin(ctx)
    actions = analysistest.target_actions(env)
    asserts.true(
        env,
        any([bool(a.env) and a.env.get("NUM_CORES") == ctx.attr.num_cores for a in actions]),
        "no action runs with NUM_CORES=%s" % ctx.attr.num_cores,
    )
    written = 0
    for action in actions:
        for f in action.outputs.to_list():
            if f.basename.endswith(".analysis.json"):
                written += 1
                asserts.false(
                    env,
                    "NUM_CORES" in json.decode(action.content),
                    "%s carries NUM_CORES" % f.basename,
                )
    asserts.true(env, written > 0, "no .analysis.json written")
    return analysistest.end(env)

stage_only_num_cores_test = analysistest.make(
    _impl,
    attrs = {"num_cores": attr.string()},
)
