"""Attribute builders for OpenROAD-flow-scripts Bazel rules."""

load(
    "@config//:global_config.bzl",
    "CONFIG_FAKERAM",
    "CONFIG_MAKE",
    "CONFIG_MAKEFILE",
    "CONFIG_MAKEFILE_YOSYS",
    "CONFIG_OPENROAD",
    "CONFIG_OPENSTA",
    "CONFIG_PDK",
    "CONFIG_YOSYS",
    "CONFIG_YOSYS_ABC",
    "CONFIG_YOSYS_PLUGINS",
    "CONFIG_YOSYS_SHARE",
)
load(
    "//private:providers.bzl",
    "LoggingInfo",
    "OrfsDepInfo",
    "OrfsInfo",
    "PdkInfo",
    "TopInfo",
)

def flow_provides():
    return [
        DefaultInfo,
        OutputGroupInfo,
        OrfsDepInfo,
        OrfsInfo,
        LoggingInfo,
        PdkInfo,
        TopInfo,
    ]

def orfs_attrs():
    return {
        "arguments": attr.string_dict(
            doc = "Dictionary of additional flow arguments.",
            default = {},
        ),
        "later_stage_arguments": attr.string_dict(
            doc = "The literal arguments the stages after this one are " +
                  "configured with. A deployed tree carries one stage's " +
                  "variables; these let ORFS_DEPLOY_ANY_STAGE=1 run a " +
                  "later stage's target with what the build would have " +
                  "given it instead of the platform's defaults. Only " +
                  "literal values: a path resolves against the build and " +
                  "a value an earlier stage produces does not exist yet.",
            default = {},
        ),
        "data": attr.label_list(
            doc = "List of additional flow data.",
            allow_files = True,
            default = [],
        ),
        "extra_arguments": attr.label_list(
            doc = "List of .json argument files to merge into stage config.",
            allow_files = [".json"],
            default = [],
        ),
        "extra_configs": attr.label_list(
            doc = "List of additional flow configuration files.",
            allow_files = True,
            default = [],
        ),
        "tools": attr.label_list(
            doc = "List of tool binaries.",
            allow_files = True,
            cfg = "exec",
            default = [],
        ),
        "variant": attr.string(
            doc = "Variant of the used flow.",
            default = "base",
        ),
        "_make": attr.label(
            doc = "make binary.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = CONFIG_MAKE,
        ),
        "_makefile": attr.label(
            doc = "Top level makefile.",
            allow_single_file = ["Makefile"],
            default = CONFIG_MAKEFILE,
        ),
        "_python": attr.label(
            doc = "Python wrapper.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = Label("@bazel-orfs//pythonwrapper:python3"),
        ),
        "_merge_arguments": attr.label(
            doc = "Python script for merging .json argument files into .mk config.",
            allow_single_file = True,
            default = Label("@bazel-orfs//private:merge_arguments.py"),
        ),
        "_package_stage": attr.label(
            doc = "Python script for creating portable stage tarballs.",
            allow_single_file = True,
            default = Label("@bazel-orfs//:package_stage.py"),
        ),
        "_log_timestamps": attr.label(
            doc = "Whether to prefix log lines with elapsed seconds.",
            default = Label("@bazel-orfs//:log_timestamps"),
        ),
        "_log_timestamps_script": attr.label(
            doc = "RUN_CMD replacement that stamps log lines.",
            allow_single_file = True,
            default = Label("@bazel-orfs//:log_timestamps.py"),
        ),
    }

def flow_attrs():
    return {
        "_deploy_template": attr.label(
            default = Label("@bazel-orfs//:deploy.tpl"),
            allow_single_file = True,
        ),
        "_klayout": attr.label(
            doc = "Klayout binary.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = Label("@bazel-orfs//:klayout_tool"),
        ),
        "_make_template": attr.label(
            default = Label("@bazel-orfs//:make.tpl"),
            allow_single_file = True,
        ),
        "openroad": attr.label(
            doc = "OpenROAD binary. Override to use a custom or locally-built openroad.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = CONFIG_OPENROAD,
        ),
        "_odb_debug_gui": attr.label(
            doc = "What `gui_<stage>` runs: the odb-debug daemon behind gui.sh.",
            default = Label("//tools/odb_debug:gui"),
        ),
        "opensta": attr.label(
            doc = "OpenSTA binary. Override to use a custom or locally-built opensta.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = CONFIG_OPENSTA,
        ),
    } | orfs_attrs()

def yosys_only_attrs():
    return {
        "_abc": attr.label(
            doc = "Abc binary.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = CONFIG_YOSYS_ABC,
        ),
        "_makefile_yosys": attr.label(
            doc = "Top level makefile yosys.",
            allow_single_file = ["Makefile"],
            default = CONFIG_MAKEFILE_YOSYS,
        ),
        "_fakeram": attr.label(
            doc = "FakeRAM tree, staged only when AUTO_MEMORIES=1.",
            allow_files = True,
            default = CONFIG_FAKERAM,
        ),
        "yosys": attr.label(
            doc = "Yosys binary. Override to use a custom or locally-built yosys.",
            executable = True,
            allow_files = True,
            cfg = "exec",
            default = CONFIG_YOSYS,
        ),
        "_yosys_share": attr.label(
            doc = "Yosys share directory (plugins, etc.).",
            cfg = "exec",
            default = CONFIG_YOSYS_SHARE,
        ),
        "_yosys_plugins": attr.label_list(
            doc = "Extra .so plugin files exposed via YOSYS_PLUGIN_PATH.",
            allow_files = True,
            cfg = "exec",
            default = CONFIG_YOSYS_PLUGINS,
        ),
        "_tcl_library": attr.label(
            doc = "Tcl's script library (init.tcl), read by yosys' Tcl at start-up through TCL_LIBRARY.",
            cfg = "exec",
            default = "@tcl_lang//:tcl_core",
        ),
    }

def renamed_inputs_attr():
    return {
        "renamed_inputs": attr.string_keyed_label_dict(
            default = {},
        ),
    }

def synth_attrs():
    return {
        "deps": attr.label_list(
            default = [],
            providers = [OrfsInfo, TopInfo],
        ),
        "_lib_stub": attr.label(
            doc = "Writes the pins-only stub of a macro's liberty.",
            allow_single_file = True,
            default = Label("@bazel-orfs//tools/lib_stub:lib_stub.py"),
        ),
        "kept_macros": attr.string_list_dict(
            default = {},
            doc = "Per-kept-module macro allowlist. Keys are kept-module " +
                  "names (a subset of SYNTH_KEEP_MODULES); values are " +
                  "short names of macros in `deps` that the kept module " +
                  "instantiates (transitively, stopping at descendant " +
                  "kept modules). Active only when kept_macros_enabled. " +
                  "Empty dict ({}) opts into a pre-synth validation that " +
                  "prints the correct dict and errors. Non-empty dict " +
                  "scopes each parallel partition's macro inputs to the " +
                  "union of macros for its assigned modules.",
        ),
        "partition_arguments": attr.string_dict(
            default = {},
            doc = "Synthesis settings for one kept module's partition: " +
                  "kept-module name (in SYNTH_KEEP_MODULES) -> JSON object " +
                  "of ORFS variables. The orfs_flow()/orfs_synth() " +
                  "partition_arguments dict-of-dicts, encoded.",
        ),
        "canon_blackbox_macros": attr.string_list(
            default = [],
            doc = "Module names (subset of `deps`) to blackbox at the global " +
                  "canonicalize via slang --blackboxed-module, instead of " +
                  "reading their liberty. Use for hardened logic macros whose " +
                  "only liberty is a post-PnR abstract (e.g. SHARED_LOGIC): " +
                  "blackboxing them by name takes the interface from the " +
                  "design Verilog and keeps the bare module name (so OpenROAD's " +
                  "LEF-master lookup still matches), so canonicalize no longer " +
                  "depends on their place-and-route. Leave memory macros out — " +
                  "they have cheap pre-layout liberty and blackboxing them by " +
                  "name would elaborate their bodies into every partition slice.",
        ),
        "verilog_slices": attr.string(
            default = "auto",
            values = ["auto", "true", "false"],
            doc = "Cut the Verilog into one source per kept module " +
                  "(verilog_slice.py: the module, the modules under it, and " +
                  "port-only stubs of the kept modules and macros under it) and " +
                  "canonicalize each partition from its own slice instead " +
                  "of from the global canonicalize. A partition then " +
                  "neither waits on the global canonicalize nor reruns for " +
                  "an edit outside its slice. \"auto\" (the macros' " +
                  "verilog_slices = None) slices whenever SYNTH_KEEP_MODULES " +
                  "is pinned, yosys synthesises and neither " +
                  "SYNTH_VERILOG_SURGERY nor VERILOG_TOP_PARAMS, which act on " +
                  "the whole design, is set; \"true\" refuses those two at " +
                  "analysis; \"false\" " +
                  "(verilog_slices = False) canonicalizes every partition " +
                  "out of the whole design. The sources must have nothing " +
                  "between module definitions but comments, as CIRCT " +
                  "firtool writes them; the slicer fails the build on " +
                  "anything else.",
        ),
        "kept_macros_enabled": attr.bool(
            default = False,
            doc = "Set automatically by the orfs_flow() wrapper when the " +
                  "user passes kept_macros=. Distinguishes 'unset' " +
                  "(False, default → all macros to all partitions, no " +
                  "validation) from 'empty dict opt-in' (True with " +
                  "kept_macros={}).",
        ),
        "module_top": attr.string(mandatory = True),
        "pdk": attr.label(
            doc = "Process design kit.",
            default = CONFIG_PDK,
            providers = [PdkInfo],
        ),
        "verilog_files": attr.label_list(
            allow_files = [
                ".v",
                ".sv",
                ".svh",
                ".rtlil",
                # VHDL, read by a frontend that takes it (verific):
                # ORFS's VERILOG_FILES names every HDL source.
                ".vhd",
                ".vhdl",
            ],
            allow_rules = [],
            providers = [DefaultInfo],
        ),
    }

def fork_attrs():
    """The fork/join idiom files shipped to every run script.

    Scripts opt in with `source $::env(ORFS_FORK_TCL)`; the two files cost
    nothing when unused. See fork/fork.tcl.
    """
    return {
        "_fork_lib": attr.label(
            default = "//fork:liborfsfork.so",
            allow_single_file = True,
        ),
        "_fork_tcl": attr.label(
            default = "//fork:fork.tcl",
            allow_single_file = True,
        ),
    }

def openroad_only_attrs():
    return {
        "src": attr.label(
            providers = [DefaultInfo],
        ),
        "macros_check": attr.label_list(
            providers = [OrfsInfo],
            doc = "The flow's macros, set by orfs_flow on the first stage " +
                  "after a previous_stage. A stage takes its macros from " +
                  "src, so they must be the ones src carries; the stage " +
                  "fails when they are not.",
        ),
    }

def yosys_attrs():
    # flow_attrs() is not used by synthesis, but by bazel run foo_synth to
    # open synthesis results in OpenROAD
    return flow_attrs() | yosys_only_attrs()

def openroad_attrs():
    return flow_attrs() | openroad_only_attrs() | {
        "substeps": attr.bool(
            default = False,
            doc = "When True, capture intermediate substep .odb files as " +
                  "additional action outputs in per-substep output groups. " +
                  "Enables shared cache of substep intermediates for " +
                  "debugging via //:dirty.",
        ),
    }
