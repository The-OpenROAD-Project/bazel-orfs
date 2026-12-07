"""ORFS's config.mk corpus as one package, for config_mk_parser_test.

config_mk_parser reads a design's config.mk, the .mk files it includes
(block.mk, designs/src/mock-alu/defaults.mk, another design's config.mk)
and the platform's config.mk. In @orfs those sit in a package per design,
and a glob does not cross a package boundary, so no one target holds
them all. This repository links every .mk file of @orfs//flow/designs and
of each flow/platforms/<platform> into one tree, laid out as in ORFS
(flow/designs/..., flow/platforms/...), with a filegroup over it. A test
that names it as data reads the corpus through its runfiles, locally and
under remote execution alike.
"""

def _impl(rctx):
    flow = rctx.path(rctx.attr.flow).dirname
    rctx.watch_tree(str(flow) + "/designs")
    found = []
    for args in [
        [str(flow) + "/designs", "-name", "*.mk", "-type", "f"],
        [str(flow) + "/platforms", "-maxdepth", "2", "-name", "*.mk", "-type", "f"],
    ]:
        result = rctx.execute(["find"] + args)
        if result.return_code:
            fail("find %s failed: %s" % (args[0], result.stderr))
        found.extend([line for line in result.stdout.split("\n") if line])
    if not found:
        fail("no .mk files under %s" % flow)
    prefix = str(flow) + "/"
    for path in found:
        rctx.symlink(path, "flow/" + path[len(prefix):])

    # The tree's root, for a test to find it by rlocationpath.
    rctx.file("flow/designs/ROOT", "")
    rctx.file("BUILD.bazel", """filegroup(
    name = "config_mk",
    srcs = glob(["flow/**"]),
    visibility = ["//visibility:public"],
)

exports_files(["flow/designs/ROOT"])
""")

orfs_config_mk = repository_rule(
    implementation = _impl,
    attrs = {
        "flow": attr.label(
            mandatory = True,
            doc = "A file in ORFS's flow/ directory, @orfs//flow:BUILD.",
        ),
    },
)
