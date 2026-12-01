"""
This module extension provides rules for OpenROAD-flow-scripts build stages.

Tools are built from source: OpenROAD and OpenSTA from the @openroad
module, yosys from the Bazel Central Registry (@yosys), ABC from BCR
(@abc), and GNU Make from source (@gnumake).  The GDS merge runs on the
klayout Python module in the flow's Python; a klayout binary is only for
ORFS's Ruby DRC/LVS decks and the layout viewer, and defaults to the one
on PATH (@bazel-orfs//:klayout).

Users override individual tools via orfs.default() tag attributes.

To replace the bazel-built @gnumake//:make with a host-installed make
(e.g. on macOS where the LLVM toolchain isn't registered), use Bazel's
standard --override_repository=+orfs_repositories+gnumake=... flag in
user.bazelrc — see the docstring in //:gnumake.bzl for a copy-paste
overlay example.
"""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_archive")
load("//:config.bzl", "global_config")
load("//:gnumake.bzl", "gnumake")
load("//:load_json_file.bzl", "load_json_file")
load("//:orfs_source.bzl", "ORFS_PATCHES", "orfs_archive_args")

_ORFS_VARIABLES_YAML = Label("@orfs//flow:scripts/variables.yaml")

_source_tag = tag_class(
    attrs = {
        "commit": attr.string(
            doc = "ORFS commit to fetch. Required: there is no default, " +
                  "because the ORFS commit decides which designs, PDKs " +
                  "and flow scripts you build against.",
        ),
        "integrity": attr.string(
            doc = "Subresource Integrity string for the ORFS tarball, " +
                  "e.g. \"sha256-...\". Required. A failing fetch prints " +
                  "the observed value.",
        ),
        "urls": attr.string_list(
            doc = "Override where the tarball comes from. Defaults to " +
                  "the canonical ORFS GitHub archive for `commit`. Use " +
                  "for a mirror, an air-gapped cache, or a fork -- " +
                  "GitHub's /archive/<sha> on the canonical repo does " +
                  "not reliably serve a commit that exists only on a " +
                  "fork, even one that is an open PR's head.",
        ),
        "patches": attr.label_list(
            doc = "Site-specific ORFS patches, applied with -p1 after " +
                  "this repository's own. bazel-orfs patches ORFS here " +
                  "rather than as a bazel_dep so that patching works " +
                  "whoever is root; that reasoning says nothing about " +
                  "a consumer's own ORFS changes, which have nowhere " +
                  "else to go once ORFS is no longer overridable from " +
                  "the root module.",
        ),
        "patch_cmds": attr.string_list(
            doc = "Site-specific patch commands, run after this " +
                  "repository's own.",
        ),
    },
)

_default_tag = tag_class(
    attrs = {
        "klayout": attr.label(
            mandatory = False,
            cfg = "exec",
        ),
        "make": attr.label(
            mandatory = False,
            cfg = "exec",
            default = Label("@gnumake//:make"),
        ),
        "makefile": attr.label(
            mandatory = False,
            default = Label("@orfs//flow:makefile"),
        ),
        "makefile_yosys": attr.label(
            mandatory = False,
            default = Label("@orfs//flow:makefile_yosys"),
        ),
        # FakeRAM, which AUTO_MEMORIES shells out to for the generated
        # .lib/.lef views. ORFS vendors it at tools/FakeRAM2.0; the
        # standalone repository is archived.
        "fakeram": attr.label(
            mandatory = False,
            default = Label("@orfs//tools/FakeRAM2.0:all_files"),
        ),
        "openroad": attr.label(
            mandatory = False,
            cfg = "exec",
            default = Label("@openroad//:openroad"),
        ),
        "opensta": attr.label(
            mandatory = False,
            cfg = "exec",
            default = Label("@openroad//openroad/sta:opensta"),
        ),
        "pdk": attr.label(
            mandatory = False,
            default = Label("@orfs//flow:asap7"),
        ),
        "yosys": attr.label(
            mandatory = False,
            cfg = "exec",
            default = Label("@yosys//:yosys"),
        ),
        "variables_yaml": attr.label(
            mandatory = False,
            default = _ORFS_VARIABLES_YAML,
        ),
        "yosys_abc": attr.label(
            mandatory = False,
            cfg = "exec",
            default = Label("@abc//:abc_bin"),
        ),
        "yosys_share": attr.label(
            mandatory = False,
            default = Label("@yosys//:yosys_share"),
        ),
        "yosys_plugins": attr.label_list(
            mandatory = False,
            doc = "Extra .so plugin files to expose via YOSYS_PLUGIN_PATH " +
                  "during yosys actions. Use to load out-of-tree plugins " +
                  "(e.g. yosys-slang) without merging them into yosys_share.",
        ),
    },
)

def _orfs_repositories_impl(module_ctx):
    # ORFS itself, fetched and patched here rather than declared as a
    # bazel_dep. `patches` on archive_override/git_override is honoured
    # only from the root module, so a module dependency would put the
    # patching on whoever is root -- OpenROAD would have to carry ORFS
    # patches, and bazel-orfs could not patch ORFS at all when it is not
    # root. A module extension runs either way. The root module chooses
    # the version with orfs.source() and carries no patches.
    #
    # modules[0] is the root module, matching how orfs.default() below
    # already resolves.
    # No default pin. The ORFS commit decides which designs, PDKs and
    # flow scripts you build against, so inheriting one silently from
    # whatever bazel-orfs happened to be developed against is worse than
    # being told to choose. There is then exactly one place to look for
    # the version, and one place for //:bump to rewrite.
    sources = module_ctx.modules[0].tags.source
    if len(sources) != 1:
        fail(
            "expected exactly one orfs.source() tag in the root module, " +
            "got {}. Add to MODULE.bazel:\n".format(len(sources)) +
            '    orfs = use_extension("@bazel-orfs//:extension.bzl", ' +
            '"orfs_repositories")\n' +
            '    orfs.source(commit = "<sha>", integrity = "sha256-...")\n' +
            "and keep it current with `bazelisk run @bazel-orfs//:bump`.",
        )
    source = sources[0]
    for attr in ("commit", "integrity"):
        if not getattr(source, attr):
            fail("orfs.source() needs {} =".format(attr))

    http_archive(
        name = "orfs",
        **orfs_archive_args(
            source.commit,
            source.integrity,
            source.urls,
            source.patches,
            source.patch_cmds,
        )
    )

    # GNU Make built from source
    gnumake(name = "gnumake")

    for default in module_ctx.modules[0].tags.default:
        global_config(
            name = "config",
            klayout = default.klayout if default.klayout else "@bazel-orfs//:klayout",
            make = default.make,
            makefile = default.makefile,
            makefile_yosys = default.makefile_yosys,
            fakeram = default.fakeram,
            openroad = default.openroad,
            opensta = default.opensta,
            pdk = default.pdk,
            yosys = default.yosys,
            yosys_abc = default.yosys_abc,
            yosys_share = default.yosys_share,
            yosys_plugins = default.yosys_plugins,
        )

        # The file alone, unless the root module points elsewhere, the
        # tarball comes from a mirror or fork, or patch_cmds may edit it.
        own_yaml = (
            default.variables_yaml == _ORFS_VARIABLES_YAML and
            not source.urls and
            not source.patch_cmds
        )
        load_json_file(
            name = "orfs_variable_metadata",
            commit = source.commit if own_yaml else "",
            patches = ORFS_PATCHES + source.patches if own_yaml else [],
            src = default.variables_yaml,
        )

orfs_repositories = module_extension(
    implementation = _orfs_repositories_impl,
    tag_classes = {
        "default": _default_tag,
        "source": _source_tag,
    },
)
