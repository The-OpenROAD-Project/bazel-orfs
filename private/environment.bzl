"""Environment, input, and configuration helper functions for OpenROAD-flow-scripts rules."""

load(
    "//private:providers.bzl",
    "LoggingInfo",
    "OrfsDepInfo",
    "OrfsInfo",
    "PdkInfo",
    "TopInfo",
)
load("//private:settings.bzl", "OrfsFlagInfo")
load("//private:stages.bzl", "dropped_variables")
load("//private:utils.bzl", "file_path", "flatten")

def odb_arguments(ctx, short = False):
    if ctx.attr.src[OrfsInfo].odb:
        odb = ctx.attr.src[OrfsInfo].odb
        return {"ODB_FILE": file_path(odb, short)}
    return {}

def sdc_arguments(ctx, short = False):
    if ctx.attr.src[OrfsInfo].sdc:
        sdc = ctx.attr.src[OrfsInfo].sdc
        return {"SDC_FILE": file_path(sdc, short)}
    return {}

def work_home_relative(ctx):
    """WORK_HOME relative to the root of a runfiles or deployed tree.

    An external repository's files live under `external/<repo>/` in
    bazel's exec root, in its runfiles layout, and in the tree deploy.tpl
    lays out for `bazelisk run`. So a target in, say,
    @orfs//flow/designs/asap7/gcd has to look for its results under
    external/orfs+/flow/designs/asap7/gcd -- under the main repo's own
    package path there is nothing of that design at all.

    Args:
      ctx: The rule context.

    Returns:
      A path string relative to the tree root, with no leading "./".
    """
    return "/".join([
        part
        for part in [_workspace_prefix(ctx), ctx.label.package]
        if part
    ])

def _work_home(ctx):
    # For external repo targets, declared files are placed under
    # bin/external/<repo>/<package>, but genfiles_dir.path is just bin/.
    # Use the declared file path of a known output to derive the correct prefix.
    parts = [ctx.genfiles_dir.path]
    rel = work_home_relative(ctx)
    if rel:
        parts.append(rel)
    return "/".join(parts)

def orfs_environment(ctx):
    return {
        "HOME": _work_home(ctx),
        "PYTHON_EXE": ctx.executable._python.path,
        "STDBUF_CMD": "",
        "WORK_HOME": _work_home(ctx),
    }

def _executable_path(attr):
    return attr[DefaultInfo].files_to_run.executable.path

def _klayout_attr(ctx):
    """Resolve which klayout binary the action should invoke.

    Honors a rule's public `klayout` attr (orfs_gds defines one) when set,
    otherwise falls back to the private `_klayout`, which is //:klayout_tool.
    """
    pub = getattr(ctx.attr, "klayout", None)
    return pub if pub else ctx.attr._klayout

def flow_environment(ctx):
    return {
        "FLOW_HOME": ctx.file._makefile.dirname,
        "KLAYOUT_CMD": _executable_path(_klayout_attr(ctx)),
        "OPENROAD_EXE": _executable_path(ctx.attr.openroad),
        "OPENSTA_EXE": _executable_path(ctx.attr.opensta),
    } | orfs_environment(ctx)

def yosys_environment(ctx):
    """Returns the environment dictionary for Yosys.

    Args:
      ctx: The rule context.

    Returns:
      A dictionary representing the Yosys environment.
    """
    env = {
        "ABC": ctx.executable._abc.path,
        "FLOW_HOME": ctx.file._makefile_yosys.dirname,
        "YOSYS_EXE": ctx.executable.yosys.path,
        # yosys' abc pass runs its ABC invocations on a thread pool and the
        # resulting netlist depends on their completion order, so synthesis
        # is not reproducible with more than one thread:
        # https://github.com/YosysHQ/yosys/issues/6170
        # Modules are already synthesised as separate Bazel actions, so the
        # in-process threads add no parallelism here.
        "YOSYS_MAX_THREADS": "1",
    } | orfs_environment(ctx)

    # yosys links Tcl without its script library, so Tcl_Init finds no
    # init.tcl and every yosys run warned "Tcl_Init() call failed".
    if ctx.files._tcl_library:
        env["TCL_LIBRARY"] = ctx.files._tcl_library[0].path.split("/library/", 1)[0] + "/library"

    # Tell yosys where to find out-of-tree plugins (e.g. yosys-slang)
    # via YOSYS_PLUGIN_PATH. BCR yosys discovers plugins via
    # /proc/self/exe and won't find plugins that live outside its own
    # share/ tree without this hint.
    plugin_dirs = []
    for f in ctx.files._yosys_plugins:
        if f.dirname not in plugin_dirs:
            plugin_dirs.append(f.dirname)
    if plugin_dirs:
        env["YOSYS_PLUGIN_PATH"] = ":".join(plugin_dirs)
    elif len(ctx.files._yosys_share) == 1:
        # Backwards-compat: a single tree-artifact yosys_share with a
        # plugins/ subdir still works.
        env["YOSYS_PLUGIN_PATH"] = ctx.files._yosys_share[0].path + "/plugins"
    return env

def config_environment(config):
    return {"DESIGN_CONFIG": config.path}

def _runfiles(attrs):
    return depset(
        [tool[DefaultInfo].files_to_run.executable for tool in attrs],
        transitive = flatten(
            [
                [
                    tool[DefaultInfo].default_runfiles.files,
                    tool[DefaultInfo].default_runfiles.symlinks,
                ]
                for tool in attrs
            ],
        ),
    )

def log_timestamps_enabled(ctx):
    """Whether --@bazel-orfs//:log_timestamps asked for stamped logs."""
    flag = getattr(ctx.attr, "_log_timestamps", None)
    return bool(flag) and flag[OrfsFlagInfo].value

def log_timestamps_make_arg(ctx):
    """A make command-line RUN_CMD override, or "" when the flag is off.

    ORFS routes every logged tool invocation through RUN_CMD
    (flow/scripts/variables.mk), so replacing it stamps every stage log
    without patching ORFS. It has to be a make *command-line*
    assignment: variables.mk sets RUN_CMD with `=`, which beats both the
    environment and the `?=` lines of the generated argument include.
    """
    if not log_timestamps_enabled(ctx):
        return ""
    return "RUN_CMD='{python} {script}' ".format(
        python = ctx.executable._python.path,
        script = ctx.file._log_timestamps_script.path,
    )

def log_timestamps_inputs(ctx):
    """The stamper script, when it is going to be invoked."""
    if not log_timestamps_enabled(ctx):
        return []
    return [ctx.file._log_timestamps_script]

def flow_inputs(ctx):
    return depset(
        log_timestamps_inputs(ctx),
        transitive = [
            _runfiles(
                [
                    _klayout_attr(ctx),
                    ctx.attr._make,
                    ctx.attr.openroad,
                    ctx.attr.opensta,
                    ctx.attr._python,
                    ctx.attr._makefile,
                ] +
                ctx.attr.tools,
            ),
        ],
    )

def gui_inputs(ctx):
    """What `gui_<stage>` runs in a stage's tree: the odb-debug daemon
    behind gui.sh (make.tpl). Scripts only, and kept out of every stage
    action's inputs: they are in the trees, not in a stage's cache key."""
    return depset(ctx.files._odb_debug_gui)

def flow_runfiles(ctx):
    """Runfiles for stage rules' DefaultInfo: flow_inputs + gui_inputs.

    Only stage rules (orfs_synth_rule, orfs_floorplan, orfs_place, ...)
    include this in their DefaultInfo.runfiles, so that
    `bazelisk run :foo_<stage> gui_<stage>` finds gui.sh.
    """
    return depset(
        transitive = [
            flow_inputs(ctx),
            gui_inputs(ctx),
        ],
    )

def test_inputs(ctx):
    return depset(
        transitive = [
            _runfiles(
                [
                    ctx.attr._make,
                    ctx.attr._python,
                    ctx.attr._makefile,
                ],
            ),
        ],
    )

def yosys_inputs(ctx):
    """The tools of every yosys action: yosys, abc, make, python and the
    synthesis scripts, and nothing of OpenROAD's.

    No openroad, opensta or klayout, and not the flow makefile group with
    every stage's scripts: a yosys action keyed on those re-ran synthesis
    whenever OpenROAD was rebuilt or a placement script changed. The
    OpenROAD steps of the synth stage (do-1_synth, the register files of
    AUTO_MEMORIES_REGFILES) name openroad themselves.
    """
    return depset(
        ctx.files._yosys_share + ctx.files._yosys_plugins + ctx.files._tcl_library +
        log_timestamps_inputs(ctx),
        transitive = [
            _runfiles(
                [
                    ctx.attr._abc,
                    ctx.attr.yosys,
                    ctx.attr._make,
                    ctx.attr._makefile_yosys,
                    ctx.attr._python,
                ],
            ),
        ],
    )

def data_inputs(ctx):
    # Read data_runfiles (not default_runfiles) so stage-rule data deps
    # don't drag their `bazel run` extras (what gui_<stage> runs) into the
    # build action graph. Stage rules set default_runfiles = flow_runfiles
    # (with them) and data_runfiles = flow_inputs (without); for plain
    # file/filegroup targets the two are equal so behavior is unchanged.
    #
    # HAZARD: a STAGE TARGET in data= brings that stage's data_runfiles
    # wholesale — including its timestamp-bearing logs — so the consuming
    # action re-runs whenever the stage re-executes, byte-identical
    # artifacts or not. generate_metadata does this deliberately
    # (genMetrics.py reads logs and jsons); anything else should depend
    # on the specific OutputGroupInfo sub-depset instead.
    return depset(
        ctx.files.data,
        transitive = [datum.data_runfiles.files for datum in ctx.attr.data] +
                     [datum.data_runfiles.symlinks for datum in ctx.attr.data],
    )

def data_inputs_excluding(ctx, exclude_path):
    """data_inputs() minus the file at ``exclude_path``.

    Used by the synth rule to drop the raw SDC from the expensive yosys
    actions: synthesis never reads it, so keeping it as an input would
    re-run synthesis on every SDC edit.
    """
    return depset([
        f
        for f in data_inputs(ctx).to_list()
        if f.path != exclude_path
    ])

def source_inputs(ctx, use_pre_layout = None, gds = True, logging = True, lib_stubs = None):
    """Inputs a stage action takes from its ``src`` stage.

    Args:
        ctx: Rule context.
        use_pre_layout: selects which macro .lib variant is staged, with
            the SAME meaning as orfs_additional_arguments(use_pre_layout):
            True stages only the pre-layout (ideal-clock) libs, False only
            the post-layout ones — matching what the stage's args.mk
            actually references, so a macro re-characterization that
            touches only the other variant no longer re-runs the stage.
            None (default) stages both: for orfs_run/orfs_test/
            orfs_arguments, whose user scripts may read either, and for
            squashed multi-stage actions that span both timing domains.
        gds: whether the macro .gds files are staged. Only the
            GDS-emitting make steps read them (do-gds, do-final).
        logging: whether the src chain's accumulated metrics .json and
            report files are staged. Only genMetrics.py reads them
            (generate_metadata); nothing in the PnR make
            steps opens an upstream stage's .json or .rpt. They are
            SUPPOSED to be byte-stable, but OpenROAD is not trusted on
            that — consumers declare the dependency instead of being fed
            it for convenience. Default True for orfs_run/orfs_test/
            orfs_arguments, whose user scripts may read them.
        lib_stubs: {path of a pre-layout .lib: its pins-only stub}, staged
            in place of those libs (orfs_flow macro_lib_stubs).
    Returns:
        A depset of files.
    """
    lib_depsets = []
    if use_pre_layout != False:
        pre_layout = ctx.attr.src[OrfsInfo].additional_libs_pre_layout
        if lib_stubs:
            pre_layout = depset(
                [f for f in pre_layout.to_list() if f.path not in lib_stubs] +
                lib_stubs.values(),
            )
        lib_depsets.append(pre_layout)
    if use_pre_layout != True:
        lib_depsets.append(ctx.attr.src[OrfsInfo].additional_libs)

    # Macro .gds files are read only where GDS is emitted (ORFS consumes
    # ADDITIONAL_GDS solely in the klayout wrap of the final/gds path).
    # Staging them everywhere re-ran the whole PnR chain when a macro's
    # .gds changed while its .lef/.lib did not (klayout tech-file edits,
    # a macro final-stage rerun). Default True: orfs_run/orfs_test user
    # scripts may read them.
    if gds:
        lib_depsets.append(ctx.attr.src[OrfsInfo].additional_gds)
    if logging:
        # Accumulate all JSON metrics and reports from the src chain.
        lib_depsets.append(ctx.attr.src[LoggingInfo].jsons)
        lib_depsets.append(ctx.attr.src[LoggingInfo].reports)
    return depset(
        ctx.files.src,
        transitive = [
            # Pull in src's OrfsDepInfo.files so action inputs include
            # the design's per-stage source files (sources= -> data= via
            # get_sources, e.g. ADDITIONAL_LEFS from $(wildcard
            # $(DESIGN_DIR)/lef/*.lef)). OrfsInfo.additional_lefs only
            # carries block-macro LEFs from deps, not the design's own
            # macro LEFs, so without this propagation orfs_gds runs with
            # the LEF paths in args.mk but the LEF files missing from the
            # sandbox -- klayout def2stream fails errno=2 on first read.
            # We pick OrfsDepInfo.files rather than default_runfiles.files
            # because the latter also carries the previous stage's logs,
            # which are read-only in the sandbox and collide with the new
            # stage's same-named log writes (Permission denied).
            ctx.attr.src[OrfsDepInfo].files,
            ctx.attr.src[OrfsInfo].additional_lefs,
            # AUTO_MEMORIES artifacts (memories.json + the generated
            # .lib/.lef directory). The flow's Tcl globs these out of
            # the results dir at run time rather than through a
            # variable, so nothing else in this depset would carry
            # them and floorplan would fail to link the blackboxed
            # memory modules. Empty unless AUTO_MEMORIES=1.
            ctx.attr.src[OrfsInfo].memories,
            ctx.attr.src[PdkInfo].files,
            ctx.attr.src[PdkInfo].libs,
            platform_openroad_files(ctx),
            # LoggingInfo.jsons/.reports are gated by `logging` above;
            # LoggingInfo.logs never: non-idempotent by design (wall-clock
            # lines on every run) and a sandbox-collision hazard.
        ] + lib_depsets,
    )

def rename_inputs(ctx):
    return depset(
        transitive = [target.files for target in ctx.attr.renamed_inputs.values()],
    )

def pdk_inputs(ctx):
    return depset(transitive = [ctx.attr.pdk[PdkInfo].files, ctx.attr.pdk[PdkInfo].libs])

def deps_inputs(ctx, gds = True, lef = True):
    """Macro dep collateral for action inputs.

    Args:
        ctx: Rule context.
        gds: whether macro .gds files are included. The synth/yosys
            actions never read GDS (YOSYS_DEPENDENCIES and do-1_synth's
            prereqs carry no GDS), so they pass False — a macro .gds
            change with stable .lef/.lib then no longer re-synthesizes
            the parent.
        lef: whether macro .lef files are included. Yosys reads a
            macro's liberty only (YOSYS_DEPENDENCIES carries no LEF);
            the OpenROAD step that builds 1_synth.odb reads the LEF. The
            yosys actions pass False, so a macro's pin or outline change
            with a stable .lib rebuilds the synth ODB, not the netlist.
    Returns:
        A depset of files.
    """
    return depset(
        ([dep[OrfsInfo].gds for dep in ctx.attr.deps if dep[OrfsInfo].gds] if gds else []) +
        ([dep[OrfsInfo].lef for dep in ctx.attr.deps if dep[OrfsInfo].lef] if lef else []) +
        [dep[OrfsInfo].lib for dep in ctx.attr.deps if dep[OrfsInfo].lib] +
        [
            dep[OrfsInfo].lib_pre_layout
            for dep in ctx.attr.deps
            if dep[OrfsInfo].lib_pre_layout
        ],
    )

def flow_substitutions(ctx):
    return {
        "${FLOW_HOME}": ctx.file._makefile.dirname,
        "${KLAYOUT_PATH}": "./" + _klayout_attr(ctx)[DefaultInfo].files_to_run.executable.short_path,
        "${MAKEFILE_PATH}": ctx.file._makefile.path,
        "${MAKE_PATH}": "./" + ctx.executable._make.short_path,
        "${OPENROAD_PATH}": "./" + ctx.attr.openroad[DefaultInfo].files_to_run.executable.short_path,
        "${OPENSTA_PATH}": "./" + ctx.attr.opensta[DefaultInfo].files_to_run.executable.short_path,
        "${PYTHON_PATH}": "./" + ctx.executable._python.short_path,
        "${ODB_DEBUG_GUI_PATH}": "./" + [f for f in ctx.files._odb_debug_gui if f.basename == "gui.sh"][0].short_path,
        "${STDBUF_PATH}": "",
    }

def yosys_substitutions(ctx):
    # The plugin directories yosys_environment passes to an action, as
    # paths relative to a deployed tree's _main, where its make runs.
    plugin_dirs = []
    for f in ctx.files._yosys_plugins:
        d = "./" + f.short_path.rsplit("/", 1)[0]
        if d not in plugin_dirs:
            plugin_dirs.append(d)
    return {
        "${ABC}": "./" + ctx.executable._abc.short_path,
        "${YOSYS_PATH}": "./" + ctx.executable.yosys.short_path,
        "${YOSYS_PLUGIN_PATH}": ":".join(plugin_dirs),
    }

def module_top(ctx):
    return (
        ctx.attr.module_top if hasattr(ctx.attr, "module_top") else ctx.attr.src[TopInfo].module_top
    )

def platform(ctx):
    return (
        ctx.attr.pdk[PdkInfo].name if hasattr(ctx.attr, "pdk") else ctx.attr.src[PdkInfo].name
    )

def platform_config(ctx):
    """The platform config.mk whose directory is the stage's PLATFORM_DIR.

    Synthesis (the rules with a pdk attribute) reads the text platform,
    as yosys must. The OpenROAD stages read orfs_pdk's mirror of it, whose
    liberty files are binary (.blib): read_liberty parses asap7's 3.7x
    faster, and recognizes them by their contents, so ORFS reads them
    through the platform's own LIB_FILES unchanged.
    """
    if hasattr(ctx.attr, "pdk"):
        return ctx.attr.pdk[PdkInfo].config.files.to_list()[0]
    if binary_liberty(ctx):
        return ctx.attr.src[PdkInfo].openroad_config
    return ctx.attr.src[PdkInfo].config.files.to_list()[0]

def binary_liberty(ctx):
    """Whether a stage reads orfs_pdk's binary liberty platform."""
    return not hasattr(ctx.attr, "pdk")

def platform_openroad_files(ctx):
    """The binary liberty platform's files, for a stage that reads it."""
    if binary_liberty(ctx):
        return ctx.attr.src[PdkInfo].openroad_files
    return depset()

def required_arguments(ctx):
    return {
        "DESIGN_NAME": module_top(ctx),
        "FLOW_VARIANT": ctx.attr.variant,
        "PLATFORM": platform(ctx),
        "PLATFORM_DIR": platform_config(ctx).dirname,
        "WORK_HOME": "./" + work_home_relative(ctx),
    }

def orfs_additional_arguments(infos, short = False, use_pre_layout = False, macros_only = False):
    """Returns ADDITIONAL_GDS/LEFS/LIBS arguments from OrfsInfo providers.

    Args:
      infos: list of OrfsInfo provider instances.
      short: If True, use short_path instead of path.
      use_pre_layout: If True, use the pre-layout .lib variant of each dep
        (falling back to the canonical .lib when a dep has none). Applied
        to synth/floorplan/place where the parent has no real clock tree
        yet and should see ideal-clock macro timing. .lef/.gds are
        unaffected.
      macros_only: If True, ADDITIONAL_LEFS/LIBS hold only each info's
        own .lef/.lib: the views of a design's macros, not of the macros
        inside them, which each macro's abstract covers. ADDITIONAL_GDS
        stays transitive: the final GDS merge takes every level's layout.

    Returns:
      A dictionary of ADDITIONAL_GDS/LEFS/LIBS arguments.
    """
    gds = depset(
        [info.gds for info in infos if info.gds],
        transitive = [info.additional_gds for info in infos],
    )
    lefs = depset(
        [info.lef for info in infos if info.lef],
        transitive = [] if macros_only else [info.additional_lefs for info in infos],
    )
    if use_pre_layout:
        libs = depset(
            [
                (info.lib_pre_layout or info.lib)
                for info in infos
                if (info.lib_pre_layout or info.lib)
            ],
            transitive = [] if macros_only else [info.additional_libs_pre_layout for info in infos],
        )
    else:
        libs = depset(
            [info.lib for info in infos if info.lib],
            transitive = [] if macros_only else [info.additional_libs for info in infos],
        )

    arguments = {}
    if gds.to_list():
        arguments["ADDITIONAL_GDS"] = " ".join(
            sorted([file_path(file, short) for file in gds.to_list()]),
        )
    if lefs.to_list():
        arguments["ADDITIONAL_LEFS"] = " ".join(
            sorted(
                [file_path(file, short) for file in lefs.to_list()],
            ),
        )
    if libs.to_list():
        arguments["ADDITIONAL_LIBS"] = " ".join(
            sorted(
                [file_path(file, short) for file in libs.to_list()],
            ),
        )
    return arguments

_ADDITIONAL_KEYS = ("ADDITIONAL_GDS", "ADDITIONAL_LEFS", "ADDITIONAL_LIBS")

def merge_arguments(base, overlay):
    """Merge two argument dicts, concatenating ADDITIONAL_* values.

    For ADDITIONAL_GDS/LEFS/LIBS, values from both dicts are combined
    (space-separated, deduplicated, sorted) instead of the overlay
    overriding the base.  All other keys use standard dict merge
    semantics (overlay wins).

    Args:
      base: Base argument dictionary.
      overlay: Overlay argument dictionary (wins for non-ADDITIONAL keys).

    Returns:
      A merged dictionary.
    """
    result = base | overlay
    for key in _ADDITIONAL_KEYS:
        base_val = base.get(key, "")
        overlay_val = overlay.get(key, "")
        if base_val and overlay_val:
            combined = sorted(set(base_val.split(" ") + overlay_val.split(" ")))
            result[key] = " ".join(combined)
    return result

def verilog_arguments(files, short = False):
    return {
        "VERILOG_FILES": " ".join(
            [file_path(file, short) for file in files],
        ),
    }

# Shell snippet prepended to synthesis commands to expand directory entries
# in VERILOG_FILES to individual .v/.sv/.svh files.  TreeArtifacts (from
# verilog_directory) appear as directory paths that synthesis frontends
# (slang, yosys, verific) cannot process directly.
EXPAND_VERILOG_DIRS = """\
_expanded=""
for _f in $VERILOG_FILES; do
  if [ -d "$_f" ]; then
    _expanded="$_expanded $(find "$_f" \\( -name '*.v' -o -name '*.sv' -o -name '*.svh' \\) | sort | tr '\\n' ' ')"
  else
    _expanded="$_expanded $_f"
  fi
done
export VERILOG_FILES="$_expanded"
"""

def _workspace_prefix(ctx):
    """Return the execroot-relative prefix for the workspace containing ctx.

    For targets in the main repo this is empty.  For external repo targets
    (e.g. @@orfs+) this is "external/<repo_name>".
    """
    if ctx.label.workspace_name:
        return "external/" + ctx.label.workspace_name
    return ""

def _prefix_include_dirs(dirs_value, prefix):
    """Prefix each directory in a space-separated VERILOG_INCLUDE_DIRS value."""
    if not prefix or not dirs_value:
        return dirs_value
    parts = dirs_value.replace("\t", " ").split(" ")
    return " ".join([
        prefix + "/" + p.strip() if p.strip() and not p.strip().startswith(prefix) else p
        for p in parts
        if p.strip()
    ])

def config_arguments(ctx, arguments):
    """Adds workarounds to the provided arguments dictionary.

    Args:
      ctx: The rule context.
      arguments: The dictionary of arguments to augment.

    Returns:
      A dictionary of the arguments including workarounds.
    """
    workaround = {
        # https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/issues/3907
        "LEC_CHECK": "0",
    } | arguments

    # Rewrite VERILOG_INCLUDE_DIRS to use sandbox-relative paths
    prefix = _workspace_prefix(ctx)
    if prefix and "VERILOG_INCLUDE_DIRS" in workaround:
        workaround = dict(workaround)
        workaround["VERILOG_INCLUDE_DIRS"] = _prefix_include_dirs(
            workaround["VERILOG_INCLUDE_DIRS"],
            prefix,
        )

    return workaround

def config_content(ctx, arguments, paths, pre_paths = []):
    """Generate Makefile-style config content for an ORFS stage.

    Args:
      ctx: The rule context.
      arguments: Dictionary of config variables.
      paths: List of additional config file paths to include at the end.
      pre_paths: List of config file paths to include at the top, before
        the export lines. Included files set with ?= take precedence over
        the export lines that follow.

    Returns:
      A string with export VAR?=value lines and include directives.
    """
    final_args = config_arguments(ctx, arguments)

    return "".join(
        ["include {}\n".format(path) for path in pre_paths] +
        sorted(
            [
                "export {}?={}\n".format(*pair)
                for pair in final_args.items()
            ],
        ) +
        ["include {}\n".format(path) for path in paths],
    )

def hack_away_prefix(arguments, prefix):
    return {
        k: " ".join([w.removeprefix(prefix + "/") for w in v.split(" ")])
        for k, v in arguments.items()
    }

def data_arguments(ctx):
    return {
        k: ctx.expand_location(v, ctx.attr.data)
        for k, v in ctx.attr.arguments.items()
    }

def run_arguments(ctx):
    return {"RUN_SCRIPT": ctx.file.script.path}

def log_dir_arguments(ctx):
    """Points a run at the log directory of the flow its src belongs to.

    That is where the stage logs accumulate (and what src_logs stages into
    the action), so it is where a run script reading them has to look. The
    ORFS default derives LOG_DIR from the consuming target's own WORK_HOME,
    which names the flow's directory only when the run happens to sit in
    the same package as its src.

    Args:
      ctx: Rule context.

    Returns:
      {"LOG_DIR": ...} for a src that carries logs, otherwise empty.
    """
    if LoggingInfo not in ctx.attr.src:
        return {}
    log_dir = ctx.attr.src[LoggingInfo].log_dir
    return {"LOG_DIR": log_dir} if log_dir else {}

def fork_arguments(ctx, short = False):
    """The fork/join idiom files (see fork/fork.tcl).

    Any run script may `source $::env(ORFS_FORK_TCL)`, which loads the
    raw-primitive extension from $ORFS_FORK_LIB.
    """
    return {
        "ORFS_FORK_LIB": file_path(ctx.file._fork_lib, short),
        "ORFS_FORK_TCL": file_path(ctx.file._fork_tcl, short),
    }

def out_dir_arguments(out_dir):
    """Points run scripts at their declared output directory, if any.

    Deliberately not named RESULTS_DIR: the ORFS Makefile owns that
    variable (staged flow outputs live there), so overriding it would
    break input loading.
    """
    if out_dir:
        return {"RUN_OUTPUT_DIR": out_dir.path}
    return {}

def environment_string(env):
    """KEY=VALUE pairs quoted for embedding in a shell command line.

    Single quotes, not double: every call site is a shell context (the
    run_executable wrapper, the deploy make scripts, run_shell commands)
    and the values are meant to reach make literally.  Under double
    quotes a make-style reference in an argument value -- PDN_TCL =
    "$(PLATFORM_DIR)/..." -- is shell command substitution and silently
    becomes the empty string before make ever sees it.
    """
    return " ".join(
        ["{}='{}'".format(k, v.replace("'", "'\\''")) for k, v in env.items()],
    )

def generation_commands(optional_files):
    if optional_files:
        return [
            "mkdir -p " +
            " ".join(sorted([result.dirname for result in optional_files])),
            "touch " + " ".join(sorted([result.path for result in optional_files])),
        ]
    return []

def _mv_cmds(src, dst):
    dir, _, _ = dst.rpartition("/")
    return [
        "mkdir -p {}".format(dir),
        "mv {} {}".format(src, dst),
    ]

def input_commands(renames):
    cmds = []
    for rename in renames:
        cmds.extend(_mv_cmds(rename.src, rename.dst))
    return cmds

def _remap(s, a, b):
    # Replace only the last occurrence of the variant path segment to avoid
    # clobbering unrelated path components that happen to match the variant
    # name (e.g., a Bazel package named "test" sharing a name with variant
    # "test").
    suffix = "/" + a
    if s.endswith(suffix):
        return s[:-len(suffix)] + "/" + b
    key = "/" + a + "/"
    idx = s.rfind(key)
    if idx == -1:
        return s
    return s[:idx] + "/" + b + "/" + s[idx + len(key):]

def renames(ctx, inputs, short = False):
    """Move inputs to the expected input locations.

    Args:
      ctx: The rule context.
      inputs: List of input files to potentially rename.
      short: If True, use short_path instead of path.

    Returns:
      A list of structs with src and dst fields for renaming.
    """
    result = []
    for file in inputs:
        if ctx.attr.src[OrfsInfo].variant != ctx.attr.variant:
            src_path = file_path(file, short)
            dst_path = _remap(
                src_path,
                ctx.attr.src[OrfsInfo].variant,
                ctx.attr.variant,
            )

            # Files from a different variant than both the src and this
            # stage (e.g., base synth outputs forwarded through a
            # downstream-variant chain) aren't touched by _remap and end
            # up with src == dst. Skip — `mv` would error on same file.
            if src_path != dst_path:
                result.append(struct(src = src_path, dst = dst_path))

    # renamed_inputs win over variant renaming
    for file in inputs:
        if file.basename in ctx.attr.renamed_inputs:
            for src in ctx.attr.renamed_inputs[file.basename].files.to_list():
                result.append(
                    struct(
                        src = file_path(src, short),
                        dst = _remap(
                            file_path(file, short),
                            ctx.attr.src[OrfsInfo].variant,
                            ctx.attr.variant,
                        ),
                    ),
                )
    return result

def _artifact_name(ctx, category, name = None):
    return "/".join(
        [
            category,
            platform(ctx),
            module_top(ctx),
            ctx.attr.variant,
        ] + ([name] if name else []),
    )

def declare_artifact(ctx, category, name):
    return ctx.actions.declare_file(_artifact_name(ctx, category, name))

def declare_directory_artifact(ctx, category, name):
    """A directory artifact, for outputs whose file names are not known.

    AUTO_MEMORIES is the case: gen_memories.py emits one .lib and one
    .lef per converted memory plus blackboxes.txt, and which memories
    exist is decided by scanning the RTL at run time. There is no name
    list to declare, so the directory is the artifact.
    """
    return ctx.actions.declare_directory(_artifact_name(ctx, category, name))

def artifact_dir(ctx, category):
    """The directory declare_artifact(ctx, category, ...) files land in.

    Exec-root relative, i.e. the same form the flow's *_DIR variables take.

    Args:
      ctx: Rule context.
      category: Artifact category (e.g. "results", "logs", "reports").

    Returns:
      The directory path as a string.
    """
    return "/".join([_work_home(ctx), _artifact_name(ctx, category)])

def declare_artifacts(ctx, category, names):
    """Declares multiple artifacts in one call.

    Args:
      ctx: Rule context.
      category: Artifact category (e.g., "results", "logs", "reports", "objects").
      names: List of artifact file names.

    Returns:
      List of declared File objects.
    """
    return [declare_artifact(ctx, category, name) for name in names]

def extensionless_basename(file):
    return file.basename.removesuffix("." + file.extension)

def write_stage_filter(ctx, category, name, stages):
    """Writes the execution-time variable denylist consumed by merge_arguments.py.

    MORATORIUM(filter-decided-once): the ONLY writer of a filter .json. The
    denylist is computed by stages.bzl's dropped_variables(); merge_arguments.py
    applies it without re-deriving anything. See the two-time-domains block in
    private/stages.bzl.

    Args:
      ctx: The rule context.
      category: output category for declare_artifact.
      name: prefix for the generated file (e.g. the stage or target name).
      stages: list of stages whose variables are kept. Empty drops nothing.

    Returns:
      The declared filter .json File.
    """
    filter_json = declare_artifact(ctx, category, name + ".filter.json")
    ctx.actions.write(
        output = filter_json,
        content = json.encode({"drop": dropped_variables(stages)}),
    )
    return filter_json

def merge_and_filter_arguments(ctx, category, name, original_config, inherited_jsons, extra_jsons, stages):
    """
    Merges configuration jsons and optionally filters them by stages.

    Args:
      ctx: The rule context.
      category: output category for declare_artifact.
      name: prefix string for the generated files (e.g. ctx.attr.name).
      original_config: The .mk file to include if filtering is NOT applied.
      inherited_jsons: list of .json files from OrfsInfo.
      extra_jsons: list of extra .json files (e.g., extra_arguments).
      stages: list of stages to filter by. If empty, no filtering is applied.

    Returns:
      A tuple of (new_config_file, extra_files_list)
    """
    all_jsons = inherited_jsons + extra_jsons

    # MORATORIUM(filter-branch): the filter branch below builds new_config
    # PURELY from the filtered jsons and must NOT --include original_config —
    # doing so would reintroduce the unfiltered base config variables and
    # defeat the filter. The merge branch (no stages) DOES --include it and
    # must keep it as an input.
    if stages:
        filter_json = write_stage_filter(ctx, category, name, stages)

        new_config = declare_artifact(ctx, category, name + ".config.mk")
        args = [
            ctx.file._merge_arguments.path,
            new_config.path,
            "--filter",
            filter_json.path,
        ]
        args.extend([f.path for f in all_jsons])

        ctx.actions.run(
            executable = ctx.executable._python,
            arguments = args,
            inputs = all_jsons + [ctx.file._merge_arguments, filter_json],
            outputs = [new_config],
        )
        return new_config, []
    elif all_jsons:
        new_config = declare_artifact(ctx, category, name + ".config.mk")
        args = [ctx.file._merge_arguments.path, new_config.path]
        inputs = all_jsons + [ctx.file._merge_arguments]

        args.extend(["--include", original_config.path])
        inputs.append(original_config)
        args.extend([f.path for f in all_jsons])

        ctx.actions.run(
            executable = ctx.executable._python,
            arguments = args,
            inputs = inputs,
            outputs = [new_config],
        )
        return new_config, [original_config]

    return original_config, [original_config]
