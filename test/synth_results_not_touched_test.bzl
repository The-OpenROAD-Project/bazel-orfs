"""analysistest: no synthesis action touches a result it is meant to write.

An action's `touch` of a declared output makes an empty file where make
wrote none, and the build goes on with it: a keep checkpoint, a
partition's netlist or a canonicalized RTLIL that yosys never wrote
reaches the next action as an empty file and fails there, or worse,
does not. Only logs and reports, which a step may legitimately not
write, get an empty placeholder (generation_commands); a missing result
fails the action that should have written it.
"""

load("@bazel_skylib//lib:unittest.bzl", "analysistest", "asserts")

def _touched(command):
    """The paths every `touch` in a shell command line names."""
    paths = []
    for part in command.split("&&"):
        words = part.strip().split(" ")
        if words and words[0] == "touch":
            paths.extend([w for w in words[1:] if w])
    return paths

def _impl(ctx):
    env = analysistest.begin(ctx)
    synth_actions = 0
    for action in analysistest.target_actions(env):
        if not action.argv:
            continue
        touched = []
        for arg in action.argv:
            touched.extend(_touched(arg))
        if any(["/results/" in o.path for o in action.outputs.to_list()]):
            synth_actions += 1
        for path in touched:
            asserts.false(
                env,
                "/results/" in path,
                "%s touches the result %s: a result make did not write must fail the action" % (action.mnemonic, path),
            )
    asserts.true(env, synth_actions > 0, "no action writes a result")
    return analysistest.end(env)

synth_results_not_touched_test = analysistest.make(_impl)
