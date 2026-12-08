load("@config//:global_config.bzl", "CONFIG_KLAYOUT")

# Unused in CI
#
# load("@bazel-orfs//tools/pin:pin.bzl", "pin_data")
load("@rules_python//python:defs.bzl", "py_binary", "py_library", "py_test")
load("@rules_python//python:pip.bzl", "compile_pip_requirements")
load("@rules_shell//shell:sh_binary.bzl", "sh_binary")
load("//private:settings.bzl", "orfs_bool_flag", "orfs_int_flag", "orfs_string_flag")

exports_files([
    # Read by //test:orfs_design_builds_test, which extracts the
    # design-BUILD generator out of orfs_source.bzl rather than keeping a
    # copy that could drift from the one that actually runs, and by
    # //test:orfs_platforms_test, which holds MODULE.bazel's
    # orfs_designs() platform list and ORFS_BAZEL_PLATFORMS in agreement.
    "MODULE.bazel",
    "orfs_source.bzl",
    "orfs_design_builds.bzl",
    "record_orfs_builds.py",
    "run_executable.py",
    "auto_floorplan.tcl",
    "auto_floorplan_candidate.tcl",
    "auto_floorplan_flow.tcl",
    "bump.py",
    "bump_impl.py",
    "compute_floorplan_shape.tcl",
    "compute_slack_margin.tcl",
    "config_mk_parser.py",
    "deploy.tpl",
    "estimate.tcl",
    "keep_report.py",
    "log_timestamps.py",
    "make.tpl",
    # Sourced by //test:odb_compare_test for compare_odbs.
    "make-yosys-netlist.sh",
    "mock_area.tcl",
    "mock_pins.tcl",
    "open_blend.sh",
    "package_stage.py",
    "parallel_synth.mk",
    "pin_auto_floorplan.py",
    "power.bzl",
    "power.tcl",
    "power_base.tcl",
    "power_per_module.tcl",
    "quick_pins.tcl",
    "quick_pins_footprint_stub.tcl",
    "rc.bzl",
    "report_stage.tcl",
    "retime_modules.py",
    "rtlil_kept_macros.py",
    "rtlil_kept_modules.py",
    "rtlil_names.py",
    "stable_module_names.py",
    "synth.tcl",
    "synth_canonicalize_module.tcl",
    "synth_canonicalize_slice.tcl",
    "synth_keep.tcl",
    "synth_keep_costs.tcl",
    "synth_partition.sh",
    "yosys-check.sh",
    "synth_passes.py",
    "synth_searches.py",
    "synth_slice_memories.tcl",
    "slice_memories.py",
    "verilog_slice.py",
    "partition_macros.py",
])

# Prefix every ORFS log line with elapsed seconds:
#
#   bazelisk build --@bazel-orfs//:log_timestamps //your:target_place
#
# Additive and off by default. Stamping changes the log bytes, so a
# stamped run does not share cache entries with an unstamped one and
# turning it on costs a rebuild of the stages you ask for. See
# docs/debugging.md.
orfs_bool_flag(
    name = "log_timestamps",
    build_setting_default = False,
    visibility = ["//visibility:public"],
)

# Seconds of wall time over which the keep report lists a synthesis
# partition as slow; 0 for no budget. Report only, nothing fails on it,
# and only the keep report action reads it:
#
#   bazelisk build --@bazel-orfs//:keep_report_budget=600 //your:target_synth \
#       --output_groups=keep_report
orfs_int_flag(
    name = "keep_report_budget",
    build_setting_default = 0,
    visibility = ["//visibility:public"],
)

# The tier of macro view every parent with orfs_macro_tiers macros reads,
# over its orfs_flow(macro_view = ...), for one run (private/macro_views.bzl):
#
#   bazelisk build --@bazel-orfs//:macro_view=real //your:parent_synth
#
# Empty, the default, leaves each flow's own choice.
orfs_string_flag(
    name = "macro_view",
    build_setting_default = "",
    values = [
        "",
        "mock",
        "synth",
        "real",
    ],
    visibility = ["//visibility:public"],
)

sh_binary(
    name = "klayout",
    srcs = ["klayout.sh"],
    visibility = ["//visibility:public"],
)

# The klayout binary (KLAYOUT_CMD) for ORFS's Ruby DRC/LVS decks and the
# layout viewer, unless a target names its own: orfs.default(klayout = ...),
# else the one on PATH, or from the command line without touching
# MODULE.bazel:
#   --@bazel-orfs//:klayout_tool=@my_klayout//:klayout
# The GDS merge does not use it.
label_flag(
    name = "klayout_tool",
    build_setting_default = CONFIG_KLAYOUT,
    visibility = ["//visibility:public"],
)

sh_binary(
    name = "openroad",
    srcs = ["openroad_wrapper.sh"],
    visibility = ["//visibility:public"],
)

# Triage a failing bazel `_test` against the classic make flow to
# decide whether it's a real bazel-vs-make OpenROAD divergence or a
# yosys-environment false positive. See TESTING.md "Debugging OpenROAD
# determinism (bazel vs make)" for the workflow.
sh_binary(
    name = "yosys-check",
    srcs = ["yosys-check.sh"],
    visibility = ["//visibility:public"],
)

# Symmetric companion to //:yosys-check. Feeds make's pre-built yosys
# netlist into a fresh bazel flow and SHA-compares every stage's .odb
# against make's; all MATCH proves bazel-test OpenROAD is bit-identical
# to tools/install OpenROAD given the same starting netlist.
sh_binary(
    name = "make-yosys-netlist",
    srcs = ["make-yosys-netlist.sh"],
    visibility = ["//visibility:public"],
)

compile_pip_requirements(
    name = "requirements",
    src = "requirements.in",
    python_version = "3.13",
    requirements_txt = "requirements_lock_3_13.txt",
)

# From any project using bazel-orfs run `bazelisk run @bazel-orfs//:bump`
# to upgrade ORFS and bazel-orfs.
py_binary(
    name = "bump",
    srcs = [
        "bump.py",
        "bump_impl.py",
    ],
    # rules_python's implicit __init__.py creation is deprecated and warns on
    # every run (bazel-contrib/rules_python#2945). The module-wide opt-out
    # (rules_python_config.explicit_init_py) is root-honored only, so it would
    # silence the warning here and leave it in place for everyone running
    # `bazelisk run @bazel-orfs//:bump`; setting it on the target travels with
    # the target. bump.py imports nothing from the workspace, so there is no
    # package to make importable.
    legacy_create_init = 0,
    main = "bump.py",
    visibility = ["//visibility:public"],
)

py_library(
    name = "bump_impl_lib",
    srcs = ["bump_impl.py"],
    visibility = ["//visibility:public"],
)

py_test(
    name = "bump_impl_test",
    srcs = ["bump_impl_test.py"],
    deps = [":bump_impl_lib"],
)

# Enforces the yosys<->abc lockstep pairing on this repo's MODULE.bazel.
# The bump path only warns on a violation (BCR availability and yosys
# release cadence don't always line up); the hard check is here.
py_test(
    name = "bump_yosys_abc_test",
    srcs = ["bump_yosys_abc_test.py"],
    data = ["MODULE.bazel"],
    deps = [":bump_impl_lib"],
)

# The Bazel floor that an obsolete Bazel cannot walk past. Checked during
# module resolution, and inherited by downstream consumers of bazel-orfs.
py_test(
    name = "bazel_version_test",
    srcs = ["bazel_version_test.py"],
    # The test asserts MODULE.bazel's floor, and the one README.md quotes to
    # consumers, both equal the pinned version.
    data = [
        ".bazelversion",
        "MODULE.bazel",
        "README.md",
    ],
)

# The PreToolUse guard shared by Claude Code (.claude/settings.json) and
# antigravity (.agents/hooks.json, via the .agents/scripts symlink).
py_test(
    name = "guard_tool_test",
    srcs = [
        ".claude/hooks/guard_tool.py",
        ".claude/hooks/guard_tool_test.py",
    ],
    # The test asserts CLAUDE.md's guardrail list equals --explain output.
    data = ["CLAUDE.md"],
    main = ".claude/hooks/guard_tool_test.py",
)

# The SessionStart hook that adds this checkout's own Bazel output base to
# its local settings (.claude/settings.local.json), so the bazel-* symlinks
# count as inside the project on every machine and in every worktree.
py_test(
    name = "bazel_output_dirs_test",
    srcs = [
        ".claude/hooks/bazel_output_dirs.py",
        ".claude/hooks/bazel_output_dirs_test.py",
    ],
    imports = [".claude/hooks"],
    main = ".claude/hooks/bazel_output_dirs_test.py",
)

# A deployed tree holds copies of the design's build outputs, not links
# into bazel-out that an edit in the tree would write through.
py_test(
    name = "deploy_tpl_test",
    srcs = ["deploy_tpl_test.py"],
    data = ["deploy.tpl"],
    main = "deploy_tpl_test.py",
)

# The deployed tree's make wrapper: its own stage's targets pass, another
# stage's are refused (the fence is in the template's comment block).
py_test(
    name = "make_tpl_test",
    srcs = ["make_tpl_test.py"],
    data = ["make.tpl"],
    main = "make_tpl_test.py",
)

# Run `bazelisk run //:monitor-test` to run tests with stage monitoring.
# Usage: bazelisk run //:monitor-test -- //test/...
py_binary(
    name = "monitor-test",
    srcs = ["monitor_test.py"],
    main = "monitor_test.py",
)

py_test(
    name = "monitor-test-test",
    srcs = ["monitor_test_test.py"],
    main = "monitor_test_test.py",
    deps = [":monitor-test"],
)

# `bazelisk run @bazel-orfs//:agent -- setup` gives a workspace that
# depends on bazel-orfs the skills, rules and odb-debug MCP server below,
# at the version its MODULE.bazel pins. tools/agent/README.md.
alias(
    name = "agent",
    actual = "//tools/agent",
    visibility = ["//visibility:public"],
)

# `bazelisk run @bazel-orfs//:odb_debug -- //<project>:<module>_<stage>`:
# start the odb-debug daemon on a flow stage in the background and print
# the web viewer's link once it is ready. tools/odb_debug/README.md.
alias(
    name = "odb_debug",
    actual = "//tools/odb_debug:open_gui",
    visibility = ["//visibility:public"],
)

filegroup(
    name = "skills",
    srcs = glob([".claude/skills/*/SKILL.md"]),
    visibility = ["//tools/agent:__pkg__"],
)

# `bazelisk run //:dirty -- start <flow> <stage>`: the dirty lane, a
# flow's stages in a tree to run by hand, `next <stage>` to carry on in
# it, `status`, `archive`. Building it is instant; `start` builds what
# the stage needs (every stage before it) through the stage target's
# output groups. .claude/skills/dirty-lane/SKILL.md.
sh_binary(
    name = "dirty",
    srcs = ["dirty_wrapper.sh"],
    visibility = ["//visibility:public"],
)

# `bazelisk run //:import -- <ORFS design dir>`: an ORFS design into
# imported/ of this clone, with a BUILD.bazel that builds it; the ORFS
# checkout is only read.
alias(
    name = "import",
    actual = "//tools/ramp:import",
)

# `bazelisk run //:export -- <dest> <orfs_flow target>`: a flow out to a
# plain ORFS design, config.mk, inputs/ and run.sh, for any ORFS checkout.
alias(
    name = "export",
    actual = "//tools/ramp:export",
)

# The old name: says the new one and fails. Goes at a later bump.
sh_binary(
    name = "deps",
    srcs = ["deps_renamed.sh"],
    visibility = ["//visibility:public"],
)

py_library(
    name = "config_mk_parser_lib",
    srcs = ["config_mk_parser.py"],
    visibility = ["//visibility:public"],
)

py_binary(
    name = "config_mk_parser",
    srcs = ["config_mk_parser.py"],
    visibility = ["//visibility:public"],
)

py_library(
    name = "rtlil_kept_modules_lib",
    srcs = ["rtlil_kept_modules.py"],
    visibility = ["//visibility:public"],
    deps = [":rtlil_names_lib"],
)

py_binary(
    name = "rtlil_kept_modules",
    srcs = ["rtlil_kept_modules.py"],
    visibility = ["//visibility:public"],
    deps = [":rtlil_names_lib"],
)

py_library(
    name = "rtlil_names_lib",
    srcs = ["rtlil_names.py"],
    imports = ["."],
    visibility = ["//visibility:public"],
)

py_library(
    name = "keep_report_lib",
    srcs = ["keep_report.py"],
    imports = ["."],
    deps = [":rtlil_names_lib"],
)

py_test(
    name = "keep_report_test",
    size = "small",
    srcs = ["keep_report_test.py"],
    deps = [":keep_report_lib"],
)

py_library(
    name = "retime_modules_lib",
    srcs = ["retime_modules.py"],
)

py_test(
    name = "retime_modules_test",
    size = "small",
    srcs = ["retime_modules_test.py"],
    deps = [":retime_modules_lib"],
)

py_test(
    name = "synth_searches_test",
    size = "small",
    srcs = [
        "synth_searches.py",
        "synth_searches_test.py",
    ],
)

py_test(
    name = "rtlil_kept_modules_test",
    srcs = ["rtlil_kept_modules_test.py"],
    deps = [":rtlil_kept_modules_lib"],
)

py_library(
    name = "slice_memories_lib",
    srcs = ["slice_memories.py"],
)

py_test(
    name = "slice_memories_test",
    size = "small",
    srcs = ["slice_memories_test.py"],
    deps = [":slice_memories_lib"],
)

py_library(
    name = "partition_macros_lib",
    srcs = ["partition_macros.py"],
)

py_test(
    name = "partition_macros_test",
    size = "small",
    srcs = ["partition_macros_test.py"],
    deps = [":partition_macros_lib"],
)

py_library(
    name = "verilog_slice_lib",
    srcs = ["verilog_slice.py"],
)

py_test(
    name = "verilog_slice_test",
    size = "small",
    srcs = ["verilog_slice_test.py"],
    deps = [":verilog_slice_lib"],
)

# Entry point for the orfs_run_executable rule's emitted shell wrapper.
# Forwards bazelisk-run CLI args to make as variable overrides which become
# env vars in the Tcl script.
py_binary(
    name = "run_executable",
    srcs = ["run_executable.py"],
    visibility = ["//visibility:public"],
)

py_library(
    name = "rtlil_kept_macros_lib",
    srcs = ["rtlil_kept_macros.py"],
    visibility = ["//visibility:public"],
    deps = [":rtlil_names_lib"],
)

py_binary(
    name = "rtlil_kept_macros",
    srcs = ["rtlil_kept_macros.py"],
    visibility = ["//visibility:public"],
    deps = [":rtlil_names_lib"],
)

py_library(
    name = "stable_module_names_lib",
    srcs = ["stable_module_names.py"],
)

py_binary(
    name = "stable_module_names",
    srcs = ["stable_module_names.py"],
    visibility = ["//visibility:public"],
)

py_test(
    name = "stable_module_names_test",
    size = "small",
    srcs = ["stable_module_names_test.py"],
    data = [
        "//test/stable_module_names:after.sv",
        "//test/stable_module_names:before.sv",
    ],
    deps = [":stable_module_names_lib"],
)

py_test(
    name = "rtlil_kept_macros_test",
    srcs = ["rtlil_kept_macros_test.py"],
    deps = [":rtlil_kept_macros_lib"],
)

# Run `bazelisk run //:fix_lint` to format all files changed since origin/main.
py_library(
    name = "fix_lint_lib",
    srcs = ["fix_lint.py"],
    visibility = ["//test:__pkg__"],
    deps = ["@bazel-orfs-dev-pip//black"],
)

# `bazelisk run //:public_surface` checks MODULE.bazel's dev/non-dev split
# against what actually ships: no non-dev bazel_dep nothing shipped uses,
# no shipped file naming a dev-only repo, nothing public under test/. CI
# runs it after lint. Reads the tree through git, so it is a run, not a
# hermetic test; //test:public_surface_test covers the rules.
py_library(
    name = "public_surface_lib",
    srcs = ["public_surface.py"],
    visibility = ["//test:__pkg__"],
)

py_binary(
    name = "public_surface",
    srcs = ["public_surface.py"],
    main = "public_surface.py",
)

# `bazelisk run //:host_tools` checks what a consumer must already have
# installed: no shipped script or patch_cmds entry reaching for a tool a
# stock Linux install may not have, and no host-run python file using
# syntax newer than the oldest supported distro's python3 (3.6). CI runs
# it after the public surface check. Reads the tree through git, so it is
# a run, not a hermetic test; //test:host_tools_test covers the rules.
py_library(
    name = "host_tools_lib",
    srcs = ["host_tools.py"],
    visibility = ["//test:__pkg__"],
)

py_binary(
    name = "host_tools",
    srcs = ["host_tools.py"],
    main = "host_tools.py",
)

# Not public: buildifier_prebuilt is a dev dependency, so this can only
# ever run from a clone of this repo.
py_binary(
    name = "fix_lint",
    srcs = ["fix_lint.py"],
    data = ["@buildifier_prebuilt//:buildifier"],
    main = "fix_lint.py",
    deps = ["@bazel-orfs-dev-pip//black"],
)

compile_pip_requirements(
    name = "requirements_dev",
    src = "requirements_dev.in",
    python_version = "3.13",
    requirements_txt = "requirements_dev_lock_3_13.txt",
)

# --- floorplan derivation ------------------------------------------------
#
# compute_floorplan_shape.tcl predicts CORE_UTILIZATION and CORE_MARGIN
# from synth-stage area. This derives them instead, by running the
# production flow per candidate floorplan and reading what it achieved.
# The two are not rivals yet: the derivation is what can grade the
# heuristic, per design, because it produces the flow's own answer on the
# same ladder.

py_binary(
    name = "pin_auto_floorplan",
    srcs = ["pin_auto_floorplan.py"],
    visibility = ["//visibility:public"],
)

py_test(
    name = "pin_auto_floorplan_test",
    srcs = ["pin_auto_floorplan_test.py"],
    deps = [":pin_auto_floorplan"],
)

# Fails if auto_floorplan_flow.tcl stops being flow.tcl's tail. flow.tcl
# is read from the pinned @orfs archive so the comparison is against the
# sequence that actually runs; the label exists because
# _GENERATE_FLOW_BUILD exports it (see orfs_source.bzl).
py_test(
    name = "auto_floorplan_flow_test",
    srcs = ["auto_floorplan_flow_test.py"],
    data = [
        "auto_floorplan_flow.tcl",
        "@orfs//flow:scripts/flow.tcl",
    ],
    env = {
        "AF_FLOW_TCL": "$(location auto_floorplan_flow.tcl)",
        "ORFS_FLOW_TCL": "$(location @orfs//flow:scripts/flow.tcl)",
    },
)
