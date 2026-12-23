"""The config.mk BUILD DSL: design() and files().

These macros are the whole BUILD body of an ORFS design package. They used
to live in ORFS as flow/designs/design.bzl, which meant the DSL evolved on
one side of the module boundary while the rules it drives evolved on the
other -- and the two drifted: ORFS kept passing a `blender` argument for
some time after bazel-orfs removed the parameter, so every @orfs design
package failed to load with

    Error: orfs_design() got unexpected keyword argument: blender

Owning the DSL here keeps it in step with orfs_design() by construction.
ORFS retains only a re-export, so its ~100 design BUILD files are
unchanged.

The DESIGNS dict cannot live here: it is generated per consumer from that
consumer's designs_dir. So design() takes it as an argument and the
generated @orfs_designs//:designs.bzl supplies it, exactly as that file
already does for orfs_design().
"""

load("@rules_python//python:defs.bzl", "py_binary")
load("//private:orfs_design.bzl", "SURGERY_RESOURCES_SUFFIX")
load("//private:rules.bzl", "orfs_run")
load("//private:stages.bzl", "split_user_variables")

# Per filegroup target: extensions included in the filegroup.
# config_mk_parser produces these target names from VERILOG_FILES
# wildcard patterns.
# VHDL travels in the "verilog" group: VERILOG_FILES is ORFS's name for
# every HDL source, and asap7/hello-vhdl lists a .vhd there.
_GROUPS = {
    "verilog": ["v", "sv", "vhd", "vhdl"],
    "include": ["v", "sv", "svh"],
    "lef": ["lef"],
    "lib": ["lib"],
    "gds": ["gds", "gds.gz"],
}

# Extensions exported as individual labels so per-file cross-package
# references resolve. Kept tight on purpose: globbing "*" silently exposes
# LICENSE/.gitignore/etc. as the public API surface. gds/gds.gz are inputs
# in hierarchical flows via ADDITIONAL_GDS.
_EXPORTED_EXTS = [
    "v",
    "sv",
    "svh",
    "vhd",
    "vhdl",
    "tcl",
    "sdc",
    "def",
    "cfg",
    "lef",
    "lib",
    "gds",
    "gds.gz",
    # SYNTH_VERILOG_SURGERY scripts, staged from a design's config.mk
    "py",
    # AUTO_MEMORIES_REGFILES specs, for tests that build one on its own
    "regfile",
    # ADDITIONAL_MEMORIES entries, named from a variant's config.mk
    # (asap7/cva6-regfile includes asap7/cva6's)
    "memories",
]

_EXPORTS_SENTINEL = "_orfs_design_exports_sentinel"

def export_design_files():
    """Publicly export per-file labels for cross-package references.

    config_mk_parser turns $(DESIGN_HOME)/... and $(PLATFORM_DIR)/...
    paths in a config.mk into per-file bazel labels like
    //flow/designs/<plat>/<other>:constraint.sdc. Those labels resolve
    only if the source package calls exports_files() on the individual
    files -- being part of a public filegroup is not sufficient.

    Idempotent: design() and files() both call this, and a BUILD file may
    legitimately call files() more than once (e.g. files("verilog") and
    files("lef") in the same package). A second native.exports_files over
    the same paths is a duplicate-target error, so a sentinel rule
    short-circuits subsequent calls within the same package.

    native.glob() and native.existing_rules() resolve against the calling
    BUILD file's package, not this file's, so moving the DSL between
    modules does not change which files are exported.
    """
    if _EXPORTS_SENTINEL in native.existing_rules():
        return
    exported = native.glob(
        ["*.{}".format(e) for e in _EXPORTED_EXTS],
        allow_empty = True,
    )
    if exported:
        native.exports_files(exported, visibility = ["//visibility:public"])

    # A SYNTH_VERILOG_SURGERY script reads its Verilog from the directory
    # beside it named after it, asap7/cva6's surgery.py from surgery/.
    # Each script gets <stem>_resources over that directory, empty when
    # there is none, so orfs_design() can stage it by label from any
    # package that names the script in its config.mk.
    for script in native.glob(["*.py"], allow_empty = True):
        stem = script[:-len(".py")]
        native.filegroup(
            name = stem + SURGERY_RESOURCES_SUFFIX,
            srcs = native.glob([stem + "/**"], allow_empty = True),
            visibility = ["//visibility:public"],
        )
    native.filegroup(
        name = _EXPORTS_SENTINEL,
        srcs = [],
        visibility = ["//visibility:private"],
    )

# Candidates run concurrently inside the single derive action, each with
# AF_THREADS threads, so one design occupies AF_JOBS * AF_THREADS cores.
# Empty means "let the driver use its own default" and keeps the value out
# of the action key.
#
# Size AF_JOBS by MEMORY, not by cores. Each candidate holds a full flow in
# RAM, and on a large design that peaks far higher than the core count
# suggests: a swerv_wrapper candidate peaks near 18 GB, so AF_JOBS = 8
# wants ~144 GB while using only 16 cores. That configuration ran four
# hours on a 122 GB machine and was then OOM-killed, losing the run --
# candidates reach their detailed-route peak at different times, so the
# ceiling is not hit until several coincide. Budget
# AF_JOBS <= (RAM - a few GB) / peak-RSS-per-candidate.
AF_JOBS = ""

AF_THREADS = ""

def _auto_floorplan(designs, config):
    """Generate the floorplan derivation and pinning targets.

    Deriving a floorplan means running the production flow several times
    over, so it is a job you run rather than something a build does:

        bazelisk build //flow/designs/asap7/gcd:gcd_auto_floorplan_data
        bazelisk run   //flow/designs/asap7/gcd:gcd_auto_floorplan_pin

    Split in two so the expensive half is paid once. _data races the
    candidates and writes auto_floorplan.json as a declared output, so
    bazel caches it: iterating on the pin never re-derives. _pin depends
    on _data, which is what stops it ever writing stale values -- bazel's
    dependency graph is the freshness check, so a changed netlist, SDC or
    toolchain re-derives before the pin sees it. Nothing lands in the
    source tree except the config.mk edit.

    Both are manual: no wildcard build should start a derivation.

    Args:
        designs: the per-consumer DESIGNS dict, bound by the generated
            @orfs_designs//:designs.bzl.
        config: the design's config.mk, the file the pin edits.
    """

    # The last two path components are the DESIGNS key ("asap7/gcd"),
    # whatever depth the consumer's designs_dir sits at.
    if not designs:
        return

    parts = native.package_name().split("/")
    if len(parts) < 2:
        return
    entry = designs.get(parts[-2] + "/" + parts[-1])
    if not entry:
        return
    name = entry["name"]

    # DESIGNS carries one merged argument dict, so a design with its own
    # config.mk variables -- the user_arguments list design() takes -- has
    # them mixed in here. orfs_run validates the two apart, so split on
    # the same predicate the guard uses.
    _af_known, _af_user = split_user_variables(entry["arguments"])

    orfs_run(
        name = name + "_auto_floorplan_data",
        src = ":" + name + "_synth",
        outs = ["auto_floorplan.json"],
        arguments = _af_known,
        # AF_* are read by auto_floorplan.tcl and its siblings, never by
        # ORFS, so they take the hatch rather than the spell-checked dict.
        user_arguments = _af_user | {
            "AF_EVIDENCE": "$(location auto_floorplan.json)",
            # The three scripts ship from here while SCRIPTS_DIR points at
            # ORFS's flow/scripts, so the driver cannot find its siblings
            # by directory the way it could when all three lived there.
            "AF_CANDIDATE_TCL": "$(location %s)" % Label("//:auto_floorplan_candidate.tcl"),
            "AF_FLOW_TCL": "$(location %s)" % Label("//:auto_floorplan_flow.tcl"),
        } | {
            # Provisioning. These have to be declared rather than passed
            # on the command line: orfs_run builds the action with a fixed
            # environment, so --action_env never reaches the driver. Raise
            # AF_JOBS for a big design derived on its own -- the phases are
            # serialised, so a ladder that does not fit in one batch per
            # phase pays a full candidate's wall time for every extra one.
            k: v
            for k, v in [
                ("AF_JOBS", AF_JOBS),
                ("AF_THREADS", AF_THREADS),
            ]
            if v
        },
        data = [
            Label("//:auto_floorplan_candidate.tcl"),
            Label("//:auto_floorplan_flow.tcl"),
        ],
        script = Label("//:auto_floorplan.tcl"),
        # The candidates run the flow from floorplan to finish, so every
        # stage's variables have to reach them.
        stages = [
            "floorplan",
            "place",
            "cts",
            "grt",
            "route",
            "final",
        ],
        tags = ["manual"],
    )
    py_binary(
        name = name + "_auto_floorplan_pin",
        srcs = [Label("//:pin_auto_floorplan.py")],
        main = Label("//:pin_auto_floorplan.py"),
        args = [
            "$(location :auto_floorplan.json)",
            native.package_name() + "/" + config,
        ],
        data = [":auto_floorplan.json"],
        tags = ["manual"],
    )

def design(
        orfs_design,
        designs = None,
        config = "config.mk",
        user_arguments = [],
        user_sources = [],
        local_arguments = [],
        user_stages = {},
        visibility = ["//visibility:public"],
        extra = None,
        block_abstract_stage = None,
        quick_pins = False,
        canon_blackbox_macros = [],
        block_mock_area = None,
        verilog_slices = None):
    """Standard BUILD body for a design package.

    Args:
        orfs_design: the DESIGNS-bound orfs_design() from the generated
            @orfs_designs//:designs.bzl. Passed in rather than loaded
            because DESIGNS is per-consumer.
        designs: that same per-consumer DESIGNS dict, read by the
            floorplan derivation targets. Optional: omitting it simply
            skips those targets, so a caller written against the older
            two-argument signature keeps working and this addition stays
            additive.
        config: The config.mk file that drives this design.
        user_arguments: config.mk var names that are project-specific
            (read by the design's own .tcl/.mk, not by ORFS) and should
            bypass the variables.yaml validator.
        user_sources: config.mk var names that are project-specific
            source-typed (path-label) hooks read only by the design's own
            .tcl/.mk; the file is still staged into the sandbox but the
            var name skips variables.yaml validation.
        local_arguments: config.mk var names that are pure make-only
            helpers (used only via $(VAR) expansion within the same
            config.mk, never read by ORFS or by user .tcl/.mk). Dropped
            entirely before orfs_flow() is invoked.
        user_stages: which stages read each user variable, e.g.
            {"MY_HOOK": ["floorplan"]}; forwarded to orfs_design(). An
            unlisted user variable reaches every stage, so editing it
            re-runs synthesis too.
        visibility: visibility of the generated flow targets. Public by
            default: a design package exists to be built, and a consumer
            in another module cannot put <design>_final under a
            build_test without it. Command-line targets ignore visibility,
            so this only matters for dependency edges.
        extra: optional callable forwarded to orfs_design(); invoked with
            the fully-processed design data so a package can declare
            variants of its own flow (a placement-seed ensemble, say)
            from the same parsed config.mk rather than a second copy of
            it.
        block_abstract_stage: which stage each BLOCKS= sub-macro is
            abstracted from; None is ORFS's own 6_final, "place" is the
            fast mock abstract. Forwarded to orfs_design().
        quick_pins: skip `global_placement -skip_io` at the top and place
            pins directly; RTL exploration only. Forwarded to orfs_design().
        canon_blackbox_macros: module names blackboxed at canonicalization
            so partition synthesis does not wait on their place-and-route.
            Forwarded to orfs_design().
        block_mock_area: a factor or "pins" (or a dict per block) that
            gives the parent a mocked, smaller outline of each BLOCKS=
            macro, pins fitted; timing and power stay the block's own.
            Turnaround only. Forwarded to orfs_design().
        verilog_slices: forwarded to orfs_design(); see orfs_flow().
    """
    export_design_files()
    orfs_design(
        config = config,
        user_arguments = user_arguments,
        user_sources = user_sources,
        local_arguments = local_arguments,
        user_stages = user_stages,
        visibility = visibility,
        extra = extra,
        block_abstract_stage = block_abstract_stage,
        quick_pins = quick_pins,
        canon_blackbox_macros = canon_blackbox_macros,
        verilog_slices = verilog_slices,
        block_mock_area = block_mock_area,
    )
    _auto_floorplan(designs, config)

def files(group, extra_srcs = None):
    """Named filegroup over conventional extensions.

    Also exports the same files individually so per-file labels (e.g.
    //flow/designs/src/gcd:gcd.v) resolve from sibling packages;
    config_mk_parser emits such labels for $(DESIGN_HOME)/src/<name>/<file>
    references.

    Args:
        group: one of the keys of _GROUPS.
        extra_srcs: additional sources to include beyond the glob.
    """
    if group not in _GROUPS:
        fail("files(): unknown group %r; expected one of %s" % (
            group,
            sorted(_GROUPS.keys()),
        ))
    srcs = native.glob(
        ["*.{}".format(e) for e in _GROUPS[group]],
        allow_empty = True,
    ) + (extra_srcs or [])
    native.filegroup(
        name = group,
        srcs = srcs,
        visibility = ["//visibility:public"],
    )
    export_design_files()

# Exposed for the generated designs.bzl and for tests.
GROUPS = _GROUPS

EXPORTED_EXTS = _EXPORTED_EXTS
