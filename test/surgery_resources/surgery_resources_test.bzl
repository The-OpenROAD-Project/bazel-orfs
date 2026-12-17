"""analysistest: synthesis stages a SYNTH_VERILOG_SURGERY script's directory.

asap7/cva6's surgery.py reads its Verilog from surgery/, beside it. Only
the script was staged, so canonicalisation stopped with FileNotFoundError
on surgery/tc_sram_wrapper_cache_techno.upstream.sv. Every action that
reads the script must also have the files of that directory.
"""

load("@bazel_skylib//lib:unittest.bzl", "analysistest", "asserts")

def _impl(ctx):
    env = analysistest.begin(ctx)
    script = ctx.attr.script
    resources = ctx.attr.script[:-len(".py")] + "/"
    readers = 0
    for action in analysistest.target_actions(env):
        paths = [f.short_path for f in action.inputs.to_list()]
        if not [p for p in paths if p.endswith(script)]:
            continue
        readers += 1
        for want in ctx.attr.resources:
            asserts.true(
                env,
                [p for p in paths if p.endswith(resources + want)] != [],
                "%s reads %s without %s%s" % (action.mnemonic, script, resources, want),
            )
    asserts.true(env, readers > 0, "no action reads %s" % script)
    return analysistest.end(env)

surgery_resources_test = analysistest.make(
    _impl,
    attrs = {
        "resources": attr.string_list(
            doc = "Files the script reads from its directory.",
        ),
        "script": attr.string(
            doc = "The script's path, as it ends an input's short_path.",
        ),
    },
)
