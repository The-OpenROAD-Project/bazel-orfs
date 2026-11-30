"""Provider declarations for OpenROAD-flow-scripts Bazel rules."""

OrfsInfo = provider(
    "The outputs of a OpenROAD-flow-scripts stage.",
    fields = [
        "stage",
        "config",
        "variant",
        "odb",
        "sdc",
        "gds",
        "lef",
        "lib",
        "lib_pre_layout",
        "additional_gds",
        "additional_lefs",
        "additional_libs",
        "additional_libs_pre_layout",
        # {path of an additional_libs_pre_layout file: its pins-only stub},
        # made by synthesis and read in its place by the stages that do
        # no timing (orfs_flow macro_lib_stubs). None where nothing made
        # them.
        "lib_stubs",
        # AUTO_MEMORIES: results/memories.json plus the directory of
        # generated .lib/.lef macro views. Produced during
        # canonicalization and read out of the results dir by every
        # later stage's Tcl, so unlike the other fields here these are
        # flow *outputs* being carried forward rather than inputs
        # collected from deps. Empty for the vast majority of designs.
        "memories",
        "arguments",
    ],
)
PdkInfo = provider(
    "A process design kit.",
    fields = [
        "name",
        "files",
        "config",
        "libs",
        # The platform as the OpenROAD stages read it: the files above
        # mirrored, every liberty file in binary (.blib) form under its
        # own name, and the mirrored config.mk. Synthesis reads the text.
        "openroad_files",
        "openroad_config",
    ],
)
TopInfo = provider(
    "The name of the netlist top module.",
    fields = ["module_top"],
)

OrfsDepInfo = provider(
    "The name of the netlist top module.",
    fields = [
        "make",
        "config",
        "renames",
        "files",
        "runfiles",
    ],
)

LoggingInfo = provider(
    "Logs and reports for current and previous stages",
    fields = [
        # The directory the flow's logs accumulate in, exec-root relative.
        # A consuming orfs_run cannot derive it: it depends on the package
        # and variant of the flow, not of the consumer.
        "log_dir",
        "logs",
        "reports",
        "drcs",
        "jsons",
    ],
)
