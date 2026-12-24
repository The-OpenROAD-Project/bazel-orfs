load("@bazel_skylib//rules:analysis_test.bzl", "analysis_test")
load("@bazel_skylib//rules:build_test.bzl", "build_test")
load("@bazel_skylib//rules:diff_test.bzl", "diff_test")
load("@bazel_skylib//rules:write_file.bzl", "write_file")
load("@rules_python//python:defs.bzl", "py_test")
load("@rules_shell//shell:sh_binary.bzl", "sh_binary")
load("@rules_shell//shell:sh_test.bzl", "sh_test")
load("//:openroad.bzl", "orfs_arguments", "orfs_floorplan", "orfs_flow", "orfs_gds", "orfs_macro", "orfs_place", "orfs_run", "orfs_run_executable", "orfs_synth", "orfs_test")
load("//:orfs_genrule.bzl", "orfs_genrule")
load("//private:orfs_design.bzl", "filter_verilog_files")
load("//private:rules.bzl", "orfs_variables")
load(":analysis_failure_test.bzl", "analysis_failure_test")
load(":auto_memories_outputs_test.bzl", "auto_memories_outputs_test")
load(":deps_output_group_rule.bzl", "deps_groups_test", "deps_output_group_test", "output_group_test")
load(":exec_tool.bzl", "exec_tool")
load(":gds_target_test.bzl", "gds_klayout_flag_test", "gds_klayout_test")
load(":hierarchical_default_test.bzl", "hierarchical_default_test_suite")
load(":keep_modules_test.bzl", "keep_modules_test_suite")
load(":macro_arguments_test.bzl", "macro_arguments_test")
load(":metrics_default_test.bzl", "metrics_default_test_suite")
load(":mock_pin_knobs_test.bzl", "mock_pin_knobs_test")
load(":partition_arguments_test.bzl", "partition_arguments_test")
load(":partition_key_test.bzl", "partition_key_test")
load(":provider_test_rule.bzl", "lib_pre_layout_test")
load(":quick_pins_test_rule.bzl", "quick_pins_data_dep_test")
load(":repeatable_default_test.bzl", "repeatable_default_test_suite")
load(":sdc_clock_period_test.bzl", "runfiles_contents_test", "synth_action_inputs_test")
load(":slang_frontend_test.bzl", "slang_frontend_test_suite")
load(":source_input_propagation_test.bzl", "source_input_propagation_test")
load(":stage_exec_properties_test.bzl", "stage_exec_properties_test")
load(":stage_only_num_cores_test.bzl", "stage_only_num_cores_test")
load(":stages_filter_test.bzl", "stages_filter_test_suite")
load(":sweep.bzl", "orfs_sweep")
load(":synth_metrics_not_fabricated_test.bzl", "synth_metrics_not_fabricated_test")
load(":synth_results_not_touched_test.bzl", "synth_results_not_touched_test")
load(":work_home_test.bzl", "work_home_test_suite")
load(":yosys_tcl_library_test.bzl", "yosys_tcl_library_test")

exports_files(
    glob([
        "**/*.sv",
        "**/*.sdc",
    ]),
    visibility = ["//:__subpackages__"],
)

filegroup(
    name = "io-sram",
    srcs = [
        ":io-sram.tcl",
    ],
    data = [
        ":util.tcl",
    ],
    visibility = ["//:__subpackages__"],
)

filegroup(
    name = "io",
    srcs = [
        ":io.tcl",
    ],
    data = [
        ":util.tcl",
    ],
    visibility = ["//:__subpackages__"],
)

filegroup(
    name = "constraints-sram",
    srcs = [
        ":constraints-sram.sdc",
    ],
    data = [
        ":util.tcl",
    ],
    visibility = ["//:__subpackages__"],
)

# Settings to speed up CI builds by disabling expensive operations that are
# only needed for timing closure and manufacturing sign-off.
#
# MOST OF THESE CHANGE THE NETLIST. That is fine for a smoke test, whose
# question is "did the flow run", and wrong for anything measuring area,
# timing or power, whose question is about the netlist itself. Only
# SKIP_REPORT_METRICS, PWR_NETS_VOLTAGES and GND_NETS_VOLTAGES are
# analysis-only; every other entry below changes what is built. A
# measurement cannot buy speed with the thing it measures, so a study
# that wants the speed takes SKIP_REPORT_METRICS and refuses the rest.
#
# Setting                    Stage      What it disables
# -------                    -----      ----------------
# GPL_TIMING_DRIVEN=0        place      Timing-driven global placement. Skips timing path
#                                        analysis during placement iterations and buffer
#                                        removal (remove_buffers). (global_place.tcl)
# GPL_ROUTABILITY_DRIVEN=0   place      Routability-driven global placement. Skips routing
#                                        congestion estimation during placement. (global_place.tcl)
# SKIP_CTS_REPAIR_TIMING=1   cts        CTS timing repair. Skips repair_timing_helper after
#                                        clock tree synthesis — buffer insertion, gate sizing,
#                                        VT swapping. Can reduce CTS from hours to minutes
#                                        on large designs. (cts.tcl)
# SKIP_INCREMENTAL_REPAIR=1  grt        Incremental repair during global routing. Skips two
#                                        rounds of repair_design + repair_timing with
#                                        incremental re-routing between them. (global_route.tcl)
# SKIP_FLOORPLAN_REPAIR_TIMING=1
#                            floorplan  Skips repair_timing_helper in floorplan, which
#                                        can run hours of gate sizing/VT swapping.
#                                        (floorplan.tcl)
# SKIP_REPORT_METRICS=1      all        Metrics reporting. Skips report_checks, report_wns,
#                                        report_tns, report_power, report_clock_skew at every
#                                        stage. Saves minutes per stage. (report_metrics.tcl)
#                                        The bazel-orfs default (patch 0158); kept here
#                                        so the list stays whole.
# FILL_CELLS=""               route      Fill cell insertion. Skips filler_placement for
#                                        manufacturing density requirements. (fillcell.tcl)
# TAPCELL_TCL=""              floorplan  Custom tap/endcap cell placement. Falls back to
#                                        simple cut_rows. (tapcell.tcl)
# PWR_NETS_VOLTAGES=""        final      IR drop analysis for power nets. Skips
#                                        analyze_power_grid. (final_report.tcl)
# GND_NETS_VOLTAGES=""        final      IR drop analysis for ground nets. Skips
#                                        analyze_power_grid. (final_report.tcl)
FAST_SETTINGS = {
    "FILL_CELLS": "",
    "GND_NETS_VOLTAGES": "",
    "GLOBAL_PLACEMENT_ARGS": "-overflow 0.2",
    "GPL_ROUTABILITY_DRIVEN": "0",
    "GPL_TIMING_DRIVEN": "0",
    "PWR_NETS_VOLTAGES": "",
    "SKIP_FLOORPLAN_REPAIR_TIMING": "1",
    "SKIP_CTS_REPAIR_TIMING": "1",
    "SKIP_INCREMENTAL_REPAIR": "1",
    "SKIP_REPORT_METRICS": "1",
    "TAPCELL_TCL": "",
}

SRAM_ARGUMENTS = FAST_SETTINGS | {
    "PLACE_DENSITY": "0.65",
    "PLACE_PINS_ARGS": "-min_distance 2 -min_distance_in_tracks",
}

BLOCK_FLOORPLAN = {
    "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCK_grid_strategy.tcl",
    # repair_timing runs for hours in floorplan
    "SKIP_FLOORPLAN_REPAIR_TIMING": "1",
}

TAG_ARRAY_ARGUMENTS = SRAM_ARGUMENTS | BLOCK_FLOORPLAN | {
    "CORE_AREA": "1.026 1.080 5.184 42.930",
    "DIE_AREA": "0 0 6.198 43.980",
    "SKIP_REPORT_METRICS": "1",
}

orfs_sweep(
    name = "tag_array_64x184",
    abstract_stage = "cts",
    arguments = TAG_ARRAY_ARGUMENTS,
    # Pin placement variant: runs floorplan without pinned IO for regeneration.
    other_variants = {
        "pin_placement": {
            "last_stage": "floorplan",
            "previous_stage": {"floorplan": "tag_array_64x184_synth"},
            "sources": {
                "IO_CONSTRAINTS": [":io-sram"],
            },
            "tags": ["manual"],
        },
    },
    sources = {
        "IO_CONSTRAINTS": [":io-sram"],
        "SDC_FILE": [":constraints-sram"],
    },
    sweep = {
        "base": {
            "sources": {
                "IO_CONSTRAINTS": [":tag_array_64x184_io-placement.tcl"],
            },
            # CI regression test for stage_arguments override of automatic stage assignment
            "stage_arguments": {
                "floorplan": {
                    "SKIP_REPORT_METRICS": "1",
                },
            },
        },
    },
    verilog_files = ["//another:tag_array_64x184.sv"],
    visibility = ["//:__subpackages__"],
)

orfs_run(
    name = "tag_array_64x184_write_pin_placement",
    src = ":tag_array_64x184_pin_placement_floorplan",
    outs = [
        "tag_array_64x184_io-placement.tcl",
    ],
    script = ":write_pin_placement.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "tag_array_64x184_io-placement.tcl",
    },
)

sh_binary(
    name = "pin_tag_array_64x184",
    srcs = ["pin_placement.sh"],
    args = [
        "$(rootpath :tag_array_64x184_write_pin_placement)",
        "test/tag_array_64x184_io-placement.tcl",
    ],
    data = [":tag_array_64x184_write_pin_placement"],
    tags = ["manual"],
)

LB_ARGS = SRAM_ARGUMENTS | {
    "CORE_ASPECT_RATIO": "2",
    "CORE_UTILIZATION": "40",
    "PLACE_DENSITY": "0.65",
    "PLACE_PINS_ARGS": "-min_distance 1 -min_distance_in_tracks",
}

LB_SOURCES = {
    "IO_CONSTRAINTS": [":io-sram"],
    "SDC_FILE": [":constraints-sram"],
}

LB_VERILOG_FILES = ["mock/lb_32x128.sv"]

# Test a full abstract, all stages, so leave abstract_stage unset to default value(final)
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "cts",
    arguments = LB_ARGS | {
        "CORE_AREA": "1.026 1.080 6.372 3.510",
        "CORE_ASPECT_RATIO": "",
        "CORE_UTILIZATION": "",
        "DIE_AREA": "0 0 7.400 4.700",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCK_grid_strategy.tcl",
    },
    mock_area = 0.7,
    sources = {
        "IO_CONSTRAINTS": [":lb_32x128_io-placement.tcl"],
        "SDC_FILE": [":constraints-sram"],
    },
    verilog_files = LB_VERILOG_FILES,
    visibility = [],
)

# buildifier: disable=duplicated-name
# SETUP_REPAIR_EFFORT (carried ORFS patch 0250) reaches repair_timing as
# -effort: the floorplan's repair on the PARALLEL_EVAL policy at low effort,
# on the synthesis of the flow above.
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS | {
        "CORE_AREA": "1.026 1.080 6.372 3.510",
        "CORE_ASPECT_RATIO": "",
        "CORE_UTILIZATION": "",
        "DIE_AREA": "0 0 7.400 4.700",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCK_grid_strategy.tcl",
    },
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = {
        "IO_CONSTRAINTS": [":lb_32x128_io-placement.tcl"],
        "SDC_FILE": [":constraints-sram"],
    },
    stage_arguments = {"floorplan": {
        "SETUP_REPAIR_EFFORT": "low",
        "SETUP_REPAIR_PHASES": "PARALLEL_EVAL",
        # FAST_SETTINGS skips the floorplan's repair
        "SKIP_FLOORPLAN_REPAIR_TIMING": "0",
    }},
    tags = ["manual"],
    variant = "repair_effort",
    verilog_files = LB_VERILOG_FILES,
)

filegroup(
    name = "lb_32x128_repair_effort_floorplan_logs",
    srcs = [":lb_32x128_repair_effort_floorplan"],
    output_group = "logs",
    tags = ["manual"],
)

py_test(
    name = "setup_repair_effort_test",
    size = "small",
    srcs = ["setup_repair_effort_test.py"],
    args = ["$(rootpaths :lb_32x128_repair_effort_floorplan_logs)"],
    data = [":lb_32x128_repair_effort_floorplan_logs"],
)

# buildifier: disable=duplicated-name
# Standalone stage target sharing another flow's synth.  It hands the macro
# the same undifferentiated LB_ARGS/LB_SOURCES dicts an orfs_flow() gets and
# relies on it to keep only what floorplan owns — the filtering used to be
# spelled out here with a call-site get_stage_args(["floorplan"], ...) and a
# hand-picked LB_SOURCES["IO_CONSTRAINTS"].
orfs_floorplan(
    name = "lb_32x128_shared_synth_floorplan",
    src = ":lb_32x128_synth",
    arguments = LB_ARGS,
    sources = LB_SOURCES,
    variant = "blah",
)

# Standalone stage macros get the full orfs_flow treatment: undifferentiated
# arguments=/sources= dicts filtered down to the stage, extra_arguments keyed
# by stage the way orfs_flow takes it, and user_arguments/user_sources as the
# spell-check escape hatch.  Analysis alone is the assertion here:
#   * a stage-keyed extra_arguments dict reaching the rule unnarrowed would be
#     a dict where a label_list is expected;
#   * an unfiltered sources= would emit $(locations) for a label the stage
#     pruned from data, which is a location-expansion error; and
#   * post-#820 a stage the macro failed to declare is a hard fail() in
#     _make_impl rather than a silently empty allow-list.
orfs_place(
    name = "lb_32x128_standalone_place",
    src = ":lb_32x128_floorplan",
    arguments = LB_ARGS,
    extra_arguments = {"place": [":lb_32x128_auto_utilization"]},
    sources = LB_SOURCES,
    tags = ["manual"],
    user_arguments = {"USER_PROJECT_KNOB": "42"},
    variant = "standalone",
)

build_test(
    name = "lb_32x128_standalone_place_build_test",
    targets = [":lb_32x128_standalone_place"],
)

orfs_flow(
    name = "lb_32x128_top",
    abstract_stage = "place",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "GDS_ALLOW_EMPTY": "lb_32x128",
        "GND_NETS_VOLTAGES": "",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",

        # Skip power checks to silence error and speed up build
        "PWR_NETS_VOLTAGES": "",
    },
    macros = ["lb_32x128_generate_abstract"],
    sources = {
        "IO_CONSTRAINTS": [":lb_32x128_top_io-placement.tcl"],
        "SDC_FILE": [":constraints-sram"],
    },
    verilog_files = ["rtl/lb_32x128_top.v"],
)

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
    },
    last_stage = "floorplan",
    macros = ["lb_32x128_generate_abstract"],
    previous_stage = {"floorplan": ":lb_32x128_top_synth"},
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "pin_placement",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

# The top with the mock abstract as its macro, sharing the synthesis made
# with the real one: its floorplan would place the real one's LEF. The
# stage previous_stage hands over refuses it (lb_32x128_top_other_macros_refused_test).
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
    },
    last_stage = "floorplan",
    macros = ["lb_32x128_mock_abstract_generate_abstract"],
    previous_stage = {"floorplan": ":lb_32x128_top_synth"},
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "other_macros",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

analysis_failure_test(
    name = "lb_32x128_top_other_macros_refused_test",
    message = "its flow's macros are not the macros its src",
    target_under_test = ":lb_32x128_top_other_macros_floorplan",
)

# lb_32x128_keep_top keeps lb_32x128_top and, inside it, the macro
# lb_32x128, whose Verilog it reads too: XSTile's parent keeps its hard
# blocks so. The macro's liberty view stands in for its module, so it has
# no slice, canonicalize or partition of its own, and lb_32x128_top's
# slice holds it as a stub under its own name, its LEF master's.
#
#   lb_32x128_keep_top_netlist_test        with verilog slices (the
#                                          default) the netlist is the
#                                          one the whole design gives.
#   lb_32x128_keep_top_build_test          and 1_synth.odb links it.
#   lb_32x128_keep_top_partition_key_test  one partition, lb_32x128_top's,
#                                          the slicer stubs the macro and
#                                          the partition reads its liberty
#                                          only as its slice stages it.
#   lb_32x128_keep_top_slice_macros_test   the top's slice RTLIL holds no
#                                          macro it does not reach.
#
# Before, slang refused the macro's own slice: "Attempted to add new
# module named '\lb_32x128', but a module by that name already exists".
[orfs_flow(
    name = "lb_32x128_keep_top",
    arguments = SRAM_ARGUMENTS | {
        "AUTO_MEMORIES": "1",
        "SYNTH_HIERARCHICAL": "1",
        "SYNTH_KEEP_MODULES": "lb_32x128_top lb_32x128",
    },
    last_stage = "synth",
    macros = ["lb_32x128_generate_abstract"],
    sources = {"SDC_FILE": [":constraints-sram"]},
    variant = variant,
    verilog_files = LB_VERILOG_FILES + [
        "rtl/lb_32x128_keep_top.v",
        "rtl/lb_32x128_top.v",
    ],
    verilog_slices = slices,
) for variant, slices in [
    ("global", False),
    ("slices", None),
]]

[filegroup(
    name = "lb_32x128_keep_top_%s_netlist" % variant,
    srcs = [":lb_32x128_keep_top_%s_synth" % variant],
    output_group = "1_2_yosys.v",
) for variant in [
    "global",
    "slices",
]]

diff_test(
    name = "lb_32x128_keep_top_netlist_test",
    file1 = ":lb_32x128_keep_top_global_netlist",
    file2 = ":lb_32x128_keep_top_slices_netlist",
)

build_test(
    name = "lb_32x128_keep_top_build_test",
    targets = [":lb_32x128_keep_top_slices_synth"],
)

filegroup(
    name = "lb_32x128_keep_top_slices_partitions",
    srcs = [":lb_32x128_keep_top_slices_synth"],
    output_group = "partitions",
)

sh_test(
    name = "lb_32x128_keep_top_slice_macros_test",
    size = "small",
    srcs = ["slice_macros_test.sh"],
    args = ["$(locations :lb_32x128_keep_top_slices_partitions)"],
    data = [":lb_32x128_keep_top_slices_partitions"],
)

partition_key_test(
    name = "lb_32x128_keep_top_partition_key_test",
    macro_libs = ["lb_32x128_typ.lib"],
    macros = ["lb_32x128"],
    modules = ["lb_32x128_top"],
    target_under_test = ":lb_32x128_keep_top_slices_synth",
)

orfs_run(
    name = "lb_32x128_top_write_pin_placement",
    src = ":lb_32x128_top_pin_placement_floorplan",
    outs = [
        "lb_32x128_top_io-placement.tcl",
    ],
    script = ":write_pin_placement.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "lb_32x128_top_io-placement.tcl",
    },
)

sh_binary(
    name = "pin_lb_32x128_top",
    srcs = ["pin_placement.sh"],
    args = [
        "$(rootpath :lb_32x128_top_write_pin_placement)",
        "test/lb_32x128_top_io-placement.tcl",
    ],
    data = [":lb_32x128_top_write_pin_placement"],
    tags = ["manual"],
)

# Test variant naming: reuses base floorplan, runs place + cts + abstract.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "cts",
    arguments = LB_ARGS,
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    variant = "test",
    verilog_files = LB_VERILOG_FILES,
)

# Exercises user_arguments: project-specific env vars that intentionally
# bypass the variables.yaml spell-check.  Loading this target proves the
# feature works; `bazelisk test //...` picks it up via build_test below.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    user_arguments = {
        "ARRAY_COLS": "4",
        "USER_PROJECT_KNOB": "42",
    },
    variant = "user_args",
    verilog_files = LB_VERILOG_FILES,
)

build_test(
    name = "lb_32x128_user_args_build_test",
    targets = [":lb_32x128_user_args_floorplan"],
)

# stage_exec_properties: place asks for its own remote worker, the other
# stages keep the flow's. Analysed only (manual, mock openroad): the
# properties name no platform an executor has.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    exec_properties = {"memory": "small"},
    last_stage = "place",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    stage_exec_properties = {
        "place": {
            "cores": "8",
            "memory": "large",
        },
    },
    tags = ["manual"],
    variant = "stage_exec",
    verilog_files = LB_VERILOG_FILES,
)

stage_exec_properties_test(
    name = "lb_32x128_stage_exec_properties_test",
    expected = {
        "lb_32x128_stage_exec_floorplan": {"memory": "small"},
        "lb_32x128_stage_exec_place": {
            "cores": "8",
            "memory": "large",
        },
    },
)

# A stage's NUM_CORES is in its own action's environment and in none of
# the argument files later stages read. Analysed only (mock openroad).
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    stage_arguments = {"floorplan": {"NUM_CORES": "3"}},
    tags = ["manual"],
    variant = "stage_cores",
    verilog_files = LB_VERILOG_FILES,
)

stage_only_num_cores_test(
    name = "lb_32x128_stage_only_num_cores_test",
    num_cores = "3",
    target_under_test = ":lb_32x128_stage_cores_floorplan",
)

# user_stages next to a mock_area: the mocked variant's companions
# (orfs_arguments for the mock area, orfs_macro for the abstract) have no
# user_stages attribute, so a flow with both used to fail at analysis with
# "no such attribute 'user_stages' in 'orfs_arguments' rule". Analysing
# these targets is the test; they are never built.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "place",
    arguments = LB_ARGS,
    mock_area = 0.7,
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    tags = ["manual"],
    user_arguments = {"USER_PROJECT_KNOB": "42"},
    user_stages = {"USER_PROJECT_KNOB": ["floorplan"]},
    variant = "mock_user_stages",
    verilog_files = LB_VERILOG_FILES,
)

# mock_area = "pins": the mocked abstract's die is fitted to the block's
# pins (mock_area.tcl) and its pins go on the bottom and left edges
# (mock_pins.tcl). check_pins_mock_area asserts both on the mocked
# placement, where place_pins has run; mock_pin_knobs_* assert that MOCK_AREA_PIN_MARGIN reaches the
# mocked variant and not the real flow, which never reads it and would
# otherwise re-run its floorplan whenever a parent changed the margin.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "place",
    arguments = LB_ARGS | {
        "CORE_AREA": "1.026 1.080 6.372 3.510",
        "CORE_ASPECT_RATIO": "",
        "CORE_UTILIZATION": "",
        "DIE_AREA": "0 0 7.400 4.700",
        "IO_PLACER_H": "M4",
        "IO_PLACER_V": "M5",
        "MOCK_AREA_PIN_MARGIN": "8",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCK_grid_strategy.tcl",
    },
    mock_area = "pins",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = {
        "IO_CONSTRAINTS": [":lb_32x128_io-placement.tcl"],
        "SDC_FILE": [":constraints-sram"],
    },
    variant = "pins_mock",
    verilog_files = LB_VERILOG_FILES,
)

orfs_run(
    name = "check_pins_mock_area",
    src = ":lb_32x128_pins_mock_mocked_place",
    outs = ["pins_mock_ok.txt"],
    script = ":check_pins_mock_area.tcl",
)

mock_pin_knobs_test(
    name = "mock_pin_knobs_real_test",
    expect_present = False,
    target_under_test = ":lb_32x128_pins_mock_floorplan",
)

mock_pin_knobs_test(
    name = "mock_pin_knobs_mocked_test",
    expect_present = True,
    target_under_test = ":lb_32x128_pins_mock_mocked_floorplan",
)

mock_pin_knobs_test(
    name = "mock_pin_knobs_area_test",
    expect_present = True,
    target_under_test = ":lb_32x128_pins_mock_mocked_generate_area",
)

# Pin placement generation: shares synth, runs own floorplan without pinned IO.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "pin_placement",
    verilog_files = LB_VERILOG_FILES,
)

orfs_run(
    name = "lb_32x128_write_pin_placement",
    src = ":lb_32x128_pin_placement_floorplan",
    outs = [
        "lb_32x128_io-placement.tcl",
    ],
    script = ":write_pin_placement.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "lb_32x128_io-placement.tcl",
    },
)

sh_binary(
    name = "pin_lb_32x128",
    srcs = ["pin_placement.sh"],
    args = [
        "$(rootpath :lb_32x128_write_pin_placement)",
        "test/lb_32x128_io-placement.tcl",
    ],
    data = [":lb_32x128_write_pin_placement"],
    tags = ["manual"],
)

# Auto-utilization: computes CORE_UTILIZATION and PLACE_DENSITY from synthesis
# results via a Tcl heuristic, injecting them into OrfsInfo.arguments as .json.
orfs_arguments(
    name = "lb_32x128_auto_utilization",
    src = ":lb_32x128_synth",
    script = ":auto_utilization.tcl",
    tags = ["manual"],
)

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    extra_arguments = {"floorplan": [":lb_32x128_auto_utilization"]},
    last_stage = "floorplan",
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "auto_util",
    verilog_files = LB_VERILOG_FILES,
)

# Demonstrates the DSE/AutoTuner contract README.md documents: the script
# reports its objective by writing JSON to METRICS_OUT, which the caller
# names. cell_count.tcl errors out when METRICS_OUT is unset, so it is
# part of the contract rather than an option. It rides on extra_args
# rather than arguments= because the value has to name a declared output
# under $WORK_HOME, and only extra_args is shell-expanded -- a
# "$(WORK_HOME)/..." in arguments= reaches the script verbatim.
orfs_run(
    name = "cell_count",
    src = ":lb_32x128_floorplan",
    outs = [
        "cell_count_metrics.json",
        "test.txt",
    ],
    extra_args = "METRICS_OUT=$WORK_HOME/cell_count_metrics.json > $WORK_HOME/test.txt",
    script = ":cell_count.tcl",
)

# ci.yml runs `bazelisk test ... --build_tests_only`, so a target no test
# depends on is never built there. cell_count is such a target, and it
# silently stopped building when cell_count.tcl grew its METRICS_OUT
# requirement. Naming it in a build_test is what puts it back under CI.
build_test(
    name = "cell_count_build_test",
    targets = [":cell_count"],
)

filegroup(
    name = "tag_array_64x184_libs",
    srcs = ["tag_array_64x184_generate_abstract"],
    output_group = "tag_array_64x184_typ.lib",
)

filegroup(
    name = "tag_array_64x184_lefs",
    srcs = ["tag_array_64x184_generate_abstract"],
    output_group = "tag_array_64x184.lef",
)

orfs_macro(
    name = "amalgam",
    lef = "tag_array_64x184_lefs",
    lib = "tag_array_64x184_libs",
    module_top = "tag_array_64x184",
)

L1_ARGUMENTS = FAST_SETTINGS | {
    "CORE_AREA": "2 2 18 68",
    "CORE_MARGIN": "2",
    "DIE_AREA": "0 0 20 70",
    "GDS_ALLOW_EMPTY": "tag_array_64x184",
    "RTLMP_MIN_CHANNEL_SIZE": "4 4",
    "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
    "PLACE_DENSITY": "0.65",
    "SYNTH_HIERARCHICAL": "1",
}

orfs_sweep(
    name = "L1MetadataArray",
    abstract_stage = "cts",
    arguments = L1_ARGUMENTS,
    other_variants = {
        "pin_placement": {
            "last_stage": "floorplan",
            "macros": ["tag_array_64x184_generate_abstract"],
            "previous_stage": {"floorplan": "L1MetadataArray_synth"},
            "sources": {
                "SDC_FILE": [":constraints-top.sdc"],
            },
            "tags": ["manual"],
        },
    },
    sweep = {
        "1": {
            "macros": ["amalgam"],
            "sources": {
                "IO_CONSTRAINTS": [":L1MetadataArray_io-placement.tcl"],
                "SDC_FILE": [":constraints-top.sdc"],
            },
        },
        "base": {
            "macros": ["tag_array_64x184_generate_abstract"],
            "sources": {
                "IO_CONSTRAINTS": [":L1MetadataArray_io-placement.tcl"],
                "SDC_FILE": [":constraints-top.sdc"],
            },
        },
    },
    verilog_files = ["rtl/L1MetadataArray.sv"],
)

orfs_run(
    name = "L1MetadataArray_write_pin_placement",
    src = ":L1MetadataArray_pin_placement_floorplan",
    outs = [
        "L1MetadataArray_io-placement.tcl",
    ],
    script = ":write_pin_placement.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "L1MetadataArray_io-placement.tcl",
    },
)

sh_binary(
    name = "pin_L1MetadataArray",
    srcs = ["pin_placement.sh"],
    args = [
        "$(rootpath :L1MetadataArray_write_pin_placement)",
        "test/L1MetadataArray_io-placement.tcl",
    ],
    data = [":L1MetadataArray_write_pin_placement"],
    tags = ["manual"],
)

orfs_run(
    name = "check_mock_area",
    src = ":L1MetadataArray_floorplan",
    outs = [
        "area_ok.txt",
    ],
    script = ":check_mock_area.tcl",
    tags = ["manual"],
)

orfs_run(
    name = "tag_array_64x184_report",
    src = ":tag_array_64x184_place",
    outs = [
        "report.yaml",
    ],
    script = ":report.tcl",
)

orfs_synth(
    name = "Mul_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-combinational.sdc)",
        # Test locally, modify this, no re-synthesis should take place
        "PLACE_DENSITY": "0.53",
    },
    data = [":constraints-combinational.sdc"],
    module_top = "Mul",
    verilog_files = ["rtl/Mul.sv"],
)

filegroup(
    name = "Mul_synth_verilog",
    srcs = [
        "Mul_synth",
    ],
    output_group = "1_synth.v",
)

# Regression fixture for environment.bzl source_inputs(ctx) propagating
# the src target's OrfsDepInfo.files into the action input depset.
# dummy_extra.lef is attached to the floorplan stage's `data =`; the
# patch's job is to make it reach the chained place stage's action
# inputs as well. Without the patch the LEF is staged for floorplan
# only and the chained place stage sees a stale path for it in args.mk
# that is missing from the sandbox -- klayout / openroad fail errno=2
# on first read.
#
# Chained off the existing :Mul_synth target (cheapest available synth
# fixture). The synth stage builds OrfsDepInfo.files differently
# (verilog_files instead of ctx.files.data, see private/rules.bzl
# _yosys_impl) so the propagation we're testing only kicks in once
# the upstream stage is also _make_impl-based -- which is the case
# from floorplan onward.
orfs_floorplan(
    name = "src_propagation_floorplan",
    src = ":Mul_synth",
    arguments = {},
    data = [":dummy_extra.lef"],
    tags = ["manual"],
    variant = "src_propagation",
)

orfs_place(
    name = "src_propagation_place",
    src = ":src_propagation_floorplan",
    arguments = {},
    tags = ["manual"],
    variant = "src_propagation",
)

source_input_propagation_test(
    name = "src_data_propagation_test",
    expected_basename = "dummy_extra.lef",
    target_under_test = ":src_propagation_place",
)

# AUTO_MEMORIES: the generated .lib/.lef views only survive the sandbox
# if canonicalization declares them. asap7/tinyRocket is the design that
# sets AUTO_MEMORIES=1; gcd is the control, and the absence half is what
# keeps every other design from paying for outputs nothing produces.
auto_memories_outputs_test(
    name = "auto_memories_outputs_test",
    # Declared is not enough. synth_odb.tcl globs these back out of the
    # results dir, so the action that produces the ODB is the one that
    # has to be handed them -- not merely somebody.
    consumed_by = {
        "1_synth.odb": [
            "memories.json",
            "memories",
        ],
    },
    expected = [
        "memories.json",
        "memories",
        # The detection output. No later stage reads it, but it has to be
        # declared so make does not re-run detection in the synth sandbox.
        "memories_inferred.json",
    ],
    # Declared and staged is still not enough. Staged artifacts carry
    # whatever mtime the cache or the sandbox gave them, so make read a
    # memories.json older than its memories_inferred.json -- or either
    # older than a freshly fetched ORFS script -- as a reason to remake
    # them inside the synth sandbox, where VERILOG_FILES is empty:
    # "Module `RocketTile' not found!". This is tinyRocket, the serial
    # path; the keep and partition actions take the same switch, and the
    # gap named at the top of auto_memories_outputs_test.bzl -- no design
    # in reach sets SYNTH_HIERARCHICAL with AUTO_MEMORIES -- is why they
    # are not asserted here.
    old_file = {
        "1_2_yosys.v": [
            "memories.json",
            "memories_inferred.json",
            "memories",
        ],
    },
    target_under_test = "@orfs//flow/designs/asap7/tinyRocket:RocketTile_synth",
)

# The test above only analyses tinyRocket: it reads what synthesis
# declares and never runs it. Nothing built the design, and it stopped
# canonicalizing unseen (ORFS patch 0092). This builds its synthesis,
# AUTO_MEMORIES's detection and macro generation included.
build_test(
    name = "tinyrocket_synth_build_test",
    targets = ["@orfs//flow/designs/asap7/tinyRocket:RocketTile_synth"],
)

# A BLOCKS= design's blocks are as visible as the design: a package that
# builds the parent with arguments of its own takes the blocks' abstracts
# as its macros. Analysis only, nothing is built.
analysis_test(
    name = "orfs_blocks_visible_test",
    tags = ["manual"],
    targets = [
        "@orfs//flow/designs/asap7/aes-block:aes_rcon_generate_abstract",
        "@orfs//flow/designs/asap7/aes-block:aes_sbox_generate_abstract",
    ],
)

# swerv_wrapper's OpenROAD synthesis (SYNTH_USE_SYN) finds the platform's
# OPENROAD_CLKGATE (ORFS patch 0131): it was named in VERILOG_FILES as
# $(CLKGATE_MAP_FILE), which config_mk_parser cannot resolve and dropped.
build_test(
    name = "swerv_wrapper_synth_build_test",
    tags = ["manual"],
    targets = ["@orfs//flow/designs/asap7/swerv_wrapper:swerv_wrapper_synth"],
)

# nangate45/ariane133's synthesis keeps controller's flush_ex_o port, which
# its RTL redeclares (`wire ..., flush_ex_o, ..., flush_ex_o, ...`): the
# slang frontend gave the redefinition a wire of its own and the module
# lost the port (patches/sv-elab-0001).
build_test(
    name = "ariane133_synth_build_test",
    tags = ["manual"],
    targets = ["@orfs//flow/designs/nangate45/ariane133:ariane_synth"],
)

# aes-block synthesizes with slang, its parent and its blocks (ORFS
# #4681): the aes sources' #1 delays stop canonicalization without
# --ignore-timing, and a block runs from block.mk alone.
build_test(
    name = "aes_block_synth_build_test",
    tags = ["manual"],
    targets = [
        "@orfs//flow/designs/asap7/aes-block:aes_cipher_top_synth",
        "@orfs//flow/designs/asap7/aes-block:aes_rcon_synth",
        "@orfs//flow/designs/asap7/aes-block:aes_sbox_synth",
    ],
)

auto_memories_outputs_test(
    name = "no_auto_memories_outputs_test",
    forbidden = [
        "memories.json",
        "memories",
        "memories_inferred.json",
    ],
    target_under_test = "@orfs//flow/designs/asap7/gcd:gcd_synth",
)

# Unit tests for the stage variable filtering helpers (stages.bzl).
# Guards the generated-BUILD mechanism: that the generator in
# MODULE.bazel's patch_cmds agrees with the canonical BUILDs ORFS still
# ships, and that it behaves against a fixture tree. It reads the
# generator out of MODULE.bazel rather than keeping a copy, so the two
# cannot drift.
py_test(
    name = "orfs_recorded_builds_test",
    size = "small",
    srcs = ["orfs_recorded_builds_test.py"],
    data = ["//:orfs_design_builds.bzl"],
    main = "orfs_recorded_builds_test.py",
)

py_test(
    name = "orfs_flow_build_test",
    size = "small",
    srcs = ["orfs_flow_build_test.py"],
    data = ["//:orfs_source.bzl"],
    main = "orfs_flow_build_test.py",
)

py_test(
    name = "orfs_platforms_test",
    srcs = ["orfs_platforms_test.py"],
    data = [
        "//:MODULE.bazel",
        "//:orfs_source.bzl",
    ],
)

py_test(
    name = "orfs_design_builds_test",
    size = "small",
    srcs = ["orfs_design_builds_test.py"],
    data = [
        "//:orfs_design_builds.bzl",
        "//:orfs_source.bzl",
    ],
    main = "orfs_design_builds_test.py",
)

# ORFS designs whose flow this repository regression-tests, enumerated
# deliberately rather than swept up.
#
# `...` expands to the main repository only, so an @orfs target is
# invisible to `bazelisk test ...`. A build_test here is the bridge: it
# is a main-repository test whose dependency is the @orfs flow, so CI
# needs no separate target list.
#
# These answer a different question from the "Load @orfs design packages"
# CI step, and the split is intentional. That step loads every design
# package -- 4135 targets, seconds -- and must never break, because DSL
# or rule-signature skew breaks every design at once; that is how the
# `blender` argument went unnoticed. These build and run a flow, and are
# allowed to break: an ORFS bump that upsets one design is a fix here,
# not an incident, because these designs exist for experiments rather
# than for tapeouts.
#
# Each asks whether the flow still runs to the end; none checks QoR.
# The list stays small and asap7-only, chosen for runtime rather than
# coverage. Add one only when a feature earns regression coverage,
# prefer the smallest design that exercises it, and be willing to drop
# one that turns out slow. See docs/plans/orfs-as-file-store.md.
#
# Adding one: the target must be a real target in @orfs and visible --
# a build_test's dependency is an edge, unlike a command-line target,
# which is why design() makes flow targets public.
ORFS_FLOWS = {
    # The smallest design in the flow, the one every example in the docs
    # uses, and SYNTH_USE_SYN=1 -- so it covers the OpenROAD-SYN path.
    "gcd": "@orfs//flow/designs/asap7/gcd:gcd_final",
    # SYNTH_HDL_FRONTEND=slang, so this is what covers the yosys-slang
    # plugin path that orfs.default(yosys_plugins=...) wires up. Also
    # SYNTH_BLACKBOXES and VERILOG_TOP_PARAMS.
    "uart": "@orfs//flow/designs/asap7/uart:uart_final",
    # OPENROAD_HIERARCHICAL=1, SWAP_ARITH_OPERATORS=1, and a config.mk
    # that `include`s designs/src/mock-alu/defaults.mk -- an included
    # makefile is a shape config_mk_parser has to resolve. Through CTS:
    # its global and detailed route are 12 minutes of CI, in
    # :orfs_mock_alu_final_build_test (:local).
    "mock_alu": "@orfs//flow/designs/asap7/mock-alu:MockAlu_cts",
}

[
    build_test(
        name = "orfs_{}_build_test".format(name),
        targets = [target],
    )
    for name, target in ORFS_FLOWS.items()
]

test_suite(
    name = "orfs_design_tests",
    tests = [
        ":orfs_{}_build_test".format(name)
        for name in ORFS_FLOWS
    ],
)

build_test(
    name = "orfs_mock_alu_final_build_test",
    tags = ["manual"],
    targets = ["@orfs//flow/designs/asap7/mock-alu:MockAlu_final"],
)

# Tests too expensive for CI's 30 minutes, for what changes them seldom:
# run them locally before merging a change to what they cover.
#
#   bazelisk test //test:local
test_suite(
    name = "local",
    tags = ["manual"],
    tests = [
        # mock-alu's global and detailed route: 12 minutes.
        ":orfs_mock_alu_final_build_test",
        # 34 stages: eight macros and their parents.
        "//sram:sram_build_test",
        # iverilog, a dev dependency CI does not build.
        "//test/glitch_smoke:glitch_smoke_test",
        # Deps tarballs (_deps.tar.gz): about 1.2 GB each, mostly the same
        # binaries and PDK files again; CI builds none of them.
        ":deps_deploy_floorplan_test",
        ":deps_deploy_hierarchy_test",
        ":deps_deploy_make_passthrough_test",
        ":deps_deploy_openroad_exe_env_test",
        ":deps_deploy_real_floorplan_test",
        ":deps_deploy_run_executable_test",
        ":deps_deploy_run_test",
        ":deps_deploy_run_substep_test",
        ":deps_deploy_synth_test",
        ":deps_output_group_floorplan_test",
        ":deps_output_group_run_executable_test",
        ":deps_output_group_run_test",
        ":deps_output_group_squashed_test",
        ":deps_output_group_substeps_test",
        ":deps_output_group_synth_test",
        # A miniature planned parent: five macros, 20 to 29 stages each.
        "//test/planned_parent:clock_pin_test",
        "//test/planned_parent:cts_delay_buffers_test",
        "//test/planned_parent:cts_latency_offset_test",
        "//test/planned_parent:drv_limits_test",
        "//test/planned_parent:leftover_macros_test",
        "//test/planned_parent:mini_top_cts_build_test",
        "//test/planned_parent:mini_top_grt_build_test",
        "//test/planned_parent:stranded_cells_test",
        # XiangShan's register files at real size: IntRegFile's floorplan
        # alone is 27 minutes.
        "//test/structured_netlist:IntRegFile_scaffold_cts_build_test",
        "//test/structured_netlist:RenameBufferFile_scaffold_cts_build_test",
        "//test/structured_netlist:RobEntryFile_scaffold_cts_build_test",
    ],
)

keep_modules_test_suite(name = "keep_modules_test")

work_home_test_suite(name = "work_home_test")

stages_filter_test_suite(name = "stages_filter_test")

# Test SYNTH_KEEP_MODULES: skip keep-hierarchy discovery, go straight to
# parallel partition synthesis with a pre-specified module list.
orfs_synth(
    name = "kept_modules_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_KEEP_MODULES": "adder counter",
    },
    data = [":constraints-top.sdc"],
    module_top = "kept_modules_top",
    verilog_files = ["rtl/kept_modules_top.v"],
)

build_test(
    name = "kept_modules_synth_test",
    targets = [":kept_modules_synth"],
)

# SYNTH_RETIME_MODULES in a partitioned synthesis: each partition retimes
# the entries that match its own module, and the RetimeModulesCheck
# validation fails the build on an entry that matches no partition's.
orfs_synth(
    name = "kept_modules_retime_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_KEEP_MODULES": "adder counter",
        "SYNTH_RETIME_MODULES": "adder* kept_modules_top",
    },
    data = [":constraints-top.sdc"],
    module_top = "kept_modules_top",
    variant = "retime",
    verilog_files = ["rtl/kept_modules_top.v"],
)

build_test(
    name = "kept_modules_retime_synth_test",
    targets = [":kept_modules_retime_synth"],
)

yosys_tcl_library_test(
    name = "kept_modules_yosys_tcl_library_test",
    target_under_test = ":kept_modules_synth",
)

partition_key_test(
    name = "kept_modules_partition_key_test",
    modules = [
        "adder",
        "counter",
    ],
    target_under_test = ":kept_modules_synth",
)

# partition_arguments: ABC_AREA=1 and SKIP_EXTRACT_FA=1 for adder's
# partition alone, with verilog slices (the default here) and without.
# Only adder's partition config carries them (analysis), and of the
# partitions only adder's netlist differs from the same flow without them
# (partition_arguments_test.sh).
[orfs_synth(
    name = "kept_modules_%s_synth" % variant,
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_KEEP_MODULES": "adder counter",
    },
    data = [":constraints-top.sdc"],
    module_top = "kept_modules_top",
    partition_arguments = partition_arguments,
    variant = variant,
    verilog_files = ["rtl/kept_modules_top.v"],
    verilog_slices = slices,
) for variant, slices, partition_arguments in [
    (
        "area",
        None,
        {"adder": {
            "ABC_AREA": "1",
            "SKIP_EXTRACT_FA": "1",
        }},
    ),
    ("global", False, None),
    (
        "global_area",
        False,
        {"adder": {
            "ABC_AREA": "1",
            "SKIP_EXTRACT_FA": "1",
        }},
    ),
]]

[partition_arguments_test(
    name = "kept_modules_%s_partition_arguments_test" % variant,
    expected = json.encode({"adder": {
        "ABC_AREA": "1",
        "SKIP_EXTRACT_FA": "1",
    }}),
    target_under_test = ":kept_modules_%s_synth" % variant,
    variables = [
        "ABC_AREA",
        "SKIP_EXTRACT_FA",
    ],
) for variant in [
    "area",
    "global_area",
]]

[filegroup(
    name = "kept_modules_%s_partitions" % variant,
    srcs = [":kept_modules_%s" % variant],
    output_group = "partitions",
) for variant in [
    "synth",
    "area_synth",
    "global_synth",
    "global_area_synth",
]]

[sh_test(
    name = "kept_modules_%s_partition_arguments_netlist_test" % area,
    size = "small",
    srcs = ["partition_arguments_test.sh"],
    args = [
        "adder",
        "$(locations :kept_modules_%s_partitions)" % base,
        "--",
        "$(locations :kept_modules_%s_partitions)" % area,
    ],
    data = [
        ":kept_modules_%s_partitions" % base,
        ":kept_modules_%s_partitions" % area,
    ],
) for base, area in [
    ("synth", "area_synth"),
    ("global_synth", "global_area_synth"),
]]

PARTITION_ARGUMENTS_REFUSED = [
    (
        "unknown_module",
        {},
        {"multiplier": {"ABC_AREA": "1"}},
        "partition_arguments names 'multiplier', which is not in SYNTH_KEEP_MODULES",
    ),
    (
        "global_variable",
        {},
        {"adder": {"SYNTH_HIERARCHICAL": "0"}},
        "partition_arguments['adder'] sets SYNTH_HIERARCHICAL, which is not a per-partition variable",
    ),
    (
        "grouped",
        {"SYNTH_NUM_PARTITIONS": "1"},
        {"adder": {"ABC_AREA": "1"}},
        "partition_arguments needs one partition per kept module",
    ),
]

# partition_arguments refused at analysis: a module not in
# SYNTH_KEEP_MODULES, a variable that is not per-partition, and kept
# modules grouped into fewer partitions than modules.
[orfs_synth(
    name = "partition_arguments_%s_synth" % name,
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_KEEP_MODULES": "adder counter",
    } | extra,
    data = [":constraints-top.sdc"],
    module_top = "kept_modules_top",
    partition_arguments = partition_arguments,
    tags = ["manual"],
    variant = "partition_arguments_" + name,
    verilog_files = ["rtl/kept_modules_top.v"],
) for name, extra, partition_arguments, _ in PARTITION_ARGUMENTS_REFUSED]

[analysis_failure_test(
    name = "partition_arguments_%s_refused_test" % name,
    message = message,
    target_under_test = ":partition_arguments_%s_synth" % name,
) for name, _, _, message in PARTITION_ARGUMENTS_REFUSED]

# SYNTH_HIERARCHICAL=0 with partitions and no keep list would synthesise
# per kept module, not flat, and say nothing; it is refused at analysis.
orfs_synth(
    name = "flat_with_partitions_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_HIERARCHICAL": "0",
        "SYNTH_NUM_PARTITIONS": "2",
    },
    data = [":constraints-top.sdc"],
    module_top = "nested_kept_top",
    tags = ["manual"],
    verilog_files = ["rtl/nested_kept_top.v"],
)

analysis_failure_test(
    name = "flat_with_partitions_refused_test",
    message = "synthesises per kept module, not flat",
    target_under_test = ":flat_with_partitions_synth",
)

# A pinned list grouped into fewer partitions than modules, with one
# kept module inside another: each module is synthesised from its own
# slice with the whole list, and a slice lacks the other kept modules.
# Since ORFS's SYNTH_KEEP_MODULES name check (#4745) this stopped
# XSTile's synthesis ("no module Backend in the design"), and stops
# this fixture ("no module nested_inner"), unless carried patch 0168
# skips the check in every run that reads a SYNTH_CHECKPOINT. A gate on
# SYNTH_BLACKBOXES instead does not reach it: grouped pinned partitions
# do not set it.
orfs_synth(
    name = "nested_kept_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_KEEP_MODULES": "nested_outer nested_inner",
        "SYNTH_NUM_PARTITIONS": "1",
    },
    data = [":constraints-top.sdc"],
    module_top = "nested_kept_top",
    verilog_files = ["rtl/nested_kept_top.v"],
)

filegroup(
    name = "nested_kept_synth_netlist",
    srcs = [":nested_kept_synth"],
    output_group = "1_2_yosys.v",
)

sh_test(
    name = "nested_kept_netlist_test",
    size = "small",
    srcs = ["synth_discovery_netlist_test.sh"],
    args = [
        "$(location :nested_kept_synth_netlist)",
        "nested_inner",
        "nested_outer",
        "nested_kept_top",
    ],
    data = [":nested_kept_synth_netlist"],
)

# The other branch of parallel synthesis: SYNTH_HIERARCHICAL=1 with no
# SYNTH_KEEP_MODULES, so the kept modules are discovered by synth_keep.tcl
# at build time and each partition synthesizes from the global keep
# checkpoint. This is the path every ORFS hierarchical design without a
# pinned list takes (asap7/coralnpu, asap7/riscv32i, sky130hd/microwatt,
# ...); it had no in-repo test, and f3c5254 broke it unnoticed for three
# months -- every partition died with "per-module checkpoint missing".
# Two partitions over a three-module fixture: seconds of yosys.
orfs_synth(
    name = "discovered_modules_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_HIERARCHICAL": "1",
        # Keep every module regardless of size: adder and counter are a
        # few dozen gates, far under asap7's platform default of 1000.
        "SYNTH_MINIMUM_KEEP_SIZE": "0",
        "SYNTH_NUM_PARTITIONS": "2",
    },
    data = [":constraints-top.sdc"],
    module_top = "kept_modules_top",
    # Same module_top as kept_modules_synth; a distinct variant keeps
    # the two result trees from claiming the same output paths.
    variant = "discovered",
    verilog_files = ["rtl/kept_modules_top.v"],
)

build_test(
    name = "discovered_modules_synth_test",
    targets = [":discovered_modules_synth"],
)

filegroup(
    name = "discovered_modules_synth_netlist",
    srcs = [":discovered_modules_synth"],
    output_group = "1_2_yosys.v",
)

# Completion is not enough: prove the partitions produced the kept
# modules, so a regression to a flattened or empty merge is caught.
sh_test(
    name = "discovered_modules_netlist_test",
    size = "small",
    srcs = ["synth_discovery_netlist_test.sh"],
    args = [
        "$(location :discovered_modules_synth_netlist)",
        "=adder",
        "=counter",
        "kept_modules_top",
    ],
    data = [":discovered_modules_synth_netlist"],
)

# The threshold's other side: with SYNTH_MINIMUM_KEEP_SIZE above every
# module's estimated size, discovery keeps nothing, every partition is
# empty and the top partition synthesizes the whole flattened design.
# This is the ORFS behaviour e46fca0 lost -- asap7/riscv32i's 30-gate
# shifter stayed a boundary and its `input signed` ports broke
# do-1_synth -- pinned here so the threshold is known to be honoured.
orfs_synth(
    name = "flattened_modules_synth",
    arguments = {
        "SDC_FILE": "$(location :constraints-top.sdc)",
        "SYNTH_HIERARCHICAL": "1",
        "SYNTH_MINIMUM_KEEP_SIZE": "100000",
        "SYNTH_NUM_PARTITIONS": "2",
    },
    data = [":constraints-top.sdc"],
    module_top = "kept_modules_top",
    variant = "flattened",
    verilog_files = ["rtl/kept_modules_top.v"],
)

filegroup(
    name = "flattened_modules_synth_netlist",
    srcs = [":flattened_modules_synth"],
    output_group = "1_2_yosys.v",
)

sh_test(
    name = "flattened_modules_netlist_test",
    size = "small",
    srcs = ["synth_discovery_netlist_test.sh"],
    args = [
        "$(location :flattened_modules_synth_netlist)",
        "=kept_modules_top",
        "!adder",
        "!counter",
    ],
    data = [":flattened_modules_synth_netlist"],
)

# The config.mk DSL end to end, in seconds. kept_modules_synth and
# discovered_modules_synth above drive orfs_synth directly; nothing
# drove private/orfs_design.bzl -- the SYNTH_NUM_PARTITIONS defaulting,
# the SYNTH_KEEP_MODULES parsing, the discovery-mode note -- although it
# is the path every ORFS design takes. Discovery mode was broken for
# three months (f3c5254 .. #911) without a test noticing. These two
# fixtures under flow/designs/asap7/ (see flow/BUILD) are the same
# three-module design through design(), one branch each.
[
    (
        build_test(
            name = "dsl_%s_synth_test" % fixture,
            targets = ["//flow/designs/asap7/%s:kept_modules_top_synth" % fixture],
        ),
        filegroup(
            name = "dsl_%s_netlist" % fixture,
            srcs = ["//flow/designs/asap7/%s:kept_modules_top_synth" % fixture],
            output_group = "1_2_yosys.v",
        ),
        sh_test(
            name = "dsl_%s_netlist_test" % fixture,
            size = "small",
            srcs = ["synth_discovery_netlist_test.sh"],
            args = [
                "$(location :dsl_%s_netlist)" % fixture,
                "adder",
                "counter",
                "kept_modules_top",
            ],
            data = [":dsl_%s_netlist" % fixture],
        ),
    )
    for fixture in [
        "hier_discovery",
        "hier_pinned",
    ]
]

# One real ORFS design in discovery mode, minutes: 24 modules, and at its
# SYNTH_MINIMUM_KEEP_SIZE of 10000 exactly one (dmem) stays a boundary.
# It is what caught both the top-module-in-the-kept-list bug (#911) and
# the ignored threshold (#913): the 30-gate shifter, kept when it should
# not have been, has `input signed` ports OpenSTA rejects. A build_test
# for the same reason mock-alu is one: the flow running is the question.
build_test(
    name = "orfs_riscv32i_synth_build_test",
    targets = ["@orfs//flow/designs/asap7/riscv32i:riscv_top_synth"],
)

# Lock the SDC split on the serial synth path (Mul_synth): synthesis is
# clock-agnostic, so the expensive yosys actions never read the raw SDC;
# it feeds only the cheap sdc-copy action, and an SDC edit never re-runs
# synthesis.
synth_action_inputs_test(
    name = "sdc_serial_canonicalize_test",
    forbidden_input_basenames = [
        "clock_period.txt",
        "constraints-combinational.sdc",
    ],
    output_basename = "1_1_yosys_canonicalize.rtlil",
    target_under_test = ":Mul_synth",
)

synth_action_inputs_test(
    name = "sdc_serial_do_yosys_test",
    forbidden_input_basenames = [
        "clock_period.txt",
        "constraints-combinational.sdc",
    ],
    output_basename = "1_2_yosys.v",
    required_input_basenames = ["1_1_yosys_canonicalize.rtlil"],
    target_under_test = ":Mul_synth",
)

synth_action_inputs_test(
    name = "sdc_serial_sdc_copy_test",
    output_basename = "1_2_yosys.sdc",
    required_input_basenames = ["constraints-combinational.sdc"],
    target_under_test = ":Mul_synth",
)

synth_action_inputs_test(
    name = "sdc_serial_odb_test",
    output_basename = "1_synth.odb",
    required_input_basenames = [
        "1_2_yosys.sdc",
        "1_2_yosys.v",
    ],
    target_under_test = ":Mul_synth",
)

# print-LIB_FILES is a pure make-variable expansion: config + platform
# includes only — it opens neither the RTLIL nor the SDC, so neither
# may re-run it.
synth_action_inputs_test(
    name = "sdc_serial_vars_test",
    forbidden_input_basenames = [
        "1_1_yosys_canonicalize.rtlil",
        "constraints-combinational.sdc",
    ],
    output_basename = "1_synth.vars",
    target_under_test = ":Mul_synth",
)

# Synthesis is keyed on yosys alone: no yosys action takes OpenROAD,
# OpenSTA, KLayout or a script of a later stage, so rebuilding OpenROAD
# or editing a placement script does not re-run synthesis. do-1_synth,
# the OpenROAD step that writes 1_synth.odb, is the control: it takes
# them, which shows these basenames name the tools.
NOT_YOSYS_TOOLS = [
    "global_route.tcl",
    "klayout",
    "openroad",
    "opensta",
]

[synth_action_inputs_test(
    name = "yosys_only_tools_{}_test".format(name),
    forbidden_input_basenames = NOT_YOSYS_TOOLS,
    output_basename = output,
    target_under_test = target,
) for name, output, target in [
    ("serial_canonicalize", "1_1_yosys_canonicalize.rtlil", ":Mul_synth"),
    ("serial_do_yosys", "1_2_yosys.v", ":Mul_synth"),
    ("serial_vars", "1_synth.vars", ":Mul_synth"),
    ("parallel_module_canonicalize", "partition_adder_canonical.rtlil", ":kept_modules_synth"),
    ("parallel_partition", "partition_top.v", ":kept_modules_synth"),
    ("parallel_merge", "1_2_yosys.v", ":kept_modules_synth"),
    ("parallel_vars", "1_synth.vars", ":kept_modules_synth"),
]]

[synth_action_inputs_test(
    name = "openroad_tools_{}_odb_test".format(name),
    output_basename = "1_synth.odb",
    required_input_basenames = NOT_YOSYS_TOOLS,
    target_under_test = target,
) for name, target in [
    ("serial", ":Mul_synth"),
    ("parallel", ":kept_modules_synth"),
]]

# Same split on the parallel/hierarchical path (kept_modules_synth).
synth_action_inputs_test(
    name = "sdc_parallel_partition_test",
    forbidden_input_basenames = [
        "clock_period.txt",
        "constraints-top.sdc",
    ],
    output_basename = "partition_top.v",
    target_under_test = ":kept_modules_synth",
)

synth_action_inputs_test(
    name = "sdc_parallel_module_canonicalize_test",
    forbidden_input_basenames = [
        "clock_period.txt",
        "constraints-top.sdc",
    ],
    output_basename = "partition_adder_canonical.rtlil",
    target_under_test = ":kept_modules_synth",
)

synth_action_inputs_test(
    name = "sdc_parallel_sdc_copy_test",
    output_basename = "1_2_yosys.sdc",
    required_input_basenames = ["constraints-top.sdc"],
    target_under_test = ":kept_modules_synth",
)

# The raw SDC is a synth-only concern: downstream stages consume the
# canonicalized 1_synth.sdc (write_sdc output) and must never see the
# raw SDC_FILE — otherwise every raw-SDC edit re-runs floorplan+.
synth_action_inputs_test(
    name = "sdc_isolated_to_synth_test",
    forbidden_input_basenames = ["constraints-combinational.sdc"],
    output_basename = "2_floorplan.odb",
    required_input_basenames = ["1_synth.sdc"],
    target_under_test = ":src_propagation_floorplan",
)

# Stage logs are timestamped (Elapsed/CPU/Peak-memory on every run), so
# they enter an orfs_run's inputs only via src_logs = True — a default
# log input re-ran every orfs_run whenever any upstream stage
# re-executed, byte-identical artifacts or not.
synth_action_inputs_test(
    name = "orfs_run_no_src_logs_by_default_test",
    forbidden_input_basenames = [
        "1_synth.log",
        "2_1_floorplan.log",
    ],
    output_basename = "lb_32x128_io-placement.tcl",
    target_under_test = ":lb_32x128_write_pin_placement",
)

synth_action_inputs_test(
    name = "orfs_run_src_logs_opt_in_test",
    output_basename = "ground_truth.json",
    required_input_basenames = ["5_1_grt.log"],
    target_under_test = "//test/estimation_ladder:extract_ground_truth",
)

# A stage's inputs carry only the macro .lib variant its args.mk
# references (orfs_additional_arguments use_pre_layout): floorplan/place
# take the pre-layout (ideal-clock) libs, later stages the post-layout
# ones. Both .lib variants share a basename and differ only in the
# variant directory, hence the path matching. Without the split, a
# macro re-characterization that touches one variant re-ran stages that
# only reference the other.
synth_action_inputs_test(
    name = "lib_pre_layout_inputs_floorplan_test",
    forbidden_input_path_contains = ["base/lb_32x128_typ.lib"],
    output_basename = "2_floorplan.odb",
    required_input_path_contains = ["pre_layout/lb_32x128_typ.lib"],
    target_under_test = ":lb_32x128_top_mock_hierarchy_floorplan",
)

synth_action_inputs_test(
    name = "lib_post_layout_inputs_abstract_test",
    forbidden_input_path_contains = ["pre_layout/lb_32x128_typ.lib"],
    output_basename = "lb_32x128_top.lef",
    required_input_path_contains = ["base/lb_32x128_typ.lib"],
    target_under_test = ":lb_32x128_top_mock_hierarchy_generate_abstract",
)

REGFILE_ARGUMENTS = SRAM_ARGUMENTS | BLOCK_FLOORPLAN | {
    "CORE_AREA": "1.026 1.080 4.914 4.860",
    "DIE_AREA": "0 0 5.940 5.940",
    "PLACE_DENSITY": "0.65",
}

# Need full flow to test final gatelist extraction.
# Tagged manual — needs real OpenROAD for valid metrics.
orfs_sweep(
    name = "regfile_128x65",
    arguments = REGFILE_ARGUMENTS,
    other_variants = {
        "pin_placement": {
            "last_stage": "floorplan",
            "previous_stage": {"floorplan": "regfile_128x65_synth"},
            "sources": {
                "IO_CONSTRAINTS": [":io-sram"],
            },
            "tags": ["manual"],
        },
    },
    sources = {
        "IO_CONSTRAINTS": [":io-sram"],
        "SDC_FILE": [":constraints-sram"],
    },
    sweep = {
        "base": {
            "sources": {
                "IO_CONSTRAINTS": [":regfile_128x65_io-placement.tcl"],
            },
        },
    },
    tags = ["manual"],
    verilog_files = [
        "rtl/regfile_128x65.sv",
    ],
)

orfs_run(
    name = "regfile_128x65_write_pin_placement",
    src = ":regfile_128x65_pin_placement_floorplan",
    outs = [
        "regfile_128x65_io-placement.tcl",
    ],
    script = ":write_pin_placement.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "regfile_128x65_io-placement.tcl",
    },
)

sh_binary(
    name = "pin_regfile_128x65",
    srcs = ["pin_placement.sh"],
    args = [
        "$(rootpath :regfile_128x65_write_pin_placement)",
        "test/regfile_128x65_io-placement.tcl",
    ],
    data = [":regfile_128x65_write_pin_placement"],
    tags = ["manual"],
)

# buildifier: disable=duplicated-name
orfs_sweep(
    name = "lb_32x128",
    abstract_stage = "cts",
    arguments = LB_ARGS,
    other_variants = {
        "sweep_pin_placement": {
            "last_stage": "floorplan",
            "previous_stage": {"floorplan": "lb_32x128_synth"},
            "tags": ["manual"],
        },
    },
    sources = {
        "IO_CONSTRAINTS": [":io-sram"],
        "SDC_FILE": [":constraints-sram"],
    },
    stage = "cts",
    sweep = {
        "1": {
            "arguments": {
                "CORE_AREA": "1.026 1.080 3.672 6.210",
                "CORE_ASPECT_RATIO": "",
                "CORE_UTILIZATION": "",
                "DIE_AREA": "0 0 4.700 7.400",
                "PLACE_DENSITY": "0.65",
            },
            "previous_stage": {"floorplan": "lb_32x128_synth"},
            "sources": {
                "IO_CONSTRAINTS": [":lb_32x128_sweep_io-placement.tcl"],
            },
        },
        "2": {
            "arguments": {
                "PLACE_DENSITY": "0.66",
            },
            "previous_stage": {"place": "lb_32x128_floorplan"},
        },
        "3": {
            "arguments": {
                "PLACE_DENSITY": "0.67",
            },
            "previous_stage": {"cts": "lb_32x128_place"},
        },
    },
    verilog_files = ["mock/lb_32x128.sv"],
)

orfs_run(
    name = "lb_32x128_sweep_write_pin_placement",
    src = ":lb_32x128_sweep_pin_placement_floorplan",
    outs = [
        "lb_32x128_sweep_io-placement.tcl",
    ],
    script = ":write_pin_placement.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "lb_32x128_sweep_io-placement.tcl",
    },
)

sh_binary(
    name = "pin_lb_32x128_sweep",
    srcs = ["pin_placement.sh"],
    args = [
        "$(rootpath :lb_32x128_sweep_write_pin_placement)",
        "test/lb_32x128_sweep_io-placement.tcl",
    ],
    data = [":lb_32x128_sweep_write_pin_placement"],
    tags = ["manual"],
)

filegroup(
    name = "gatelist",
    srcs = [
        "regfile_128x65_final",
    ],
    output_group = "6_final.v",
    tags = ["manual"],
)

filegroup(
    name = "spef",
    srcs = [
        "regfile_128x65_final",
    ],
    output_group = "6_final.spef",
    tags = ["manual"],
)

# gate netlists can be build by e.g. Verilator, mock
# usage of the gate netlists here to demonstrate the
# usecase
genrule(
    name = "gatelist_wc",
    srcs = [
        ":gatelist",
        ":spef",
    ],
    outs = [
        "gatelist_wc.txt",
    ],
    cmd = "wc -l $(locations :gatelist) $(locations :spef) > $@",
    tags = ["manual"],
)

# Same as gatelist_wc but using orfs_genrule -- exercises the rule's
# tools attr and select()-friendly srcs. Both srcs and outputs stay in
# target config; the orfs_genrule consumer hits the same action keys
# as orfs_run consumers of the same gatelist/spef pipeline.
orfs_genrule(
    name = "gatelist_wc_orfs_genrule",
    srcs = [
        ":gatelist",
        ":spef",
    ],
    outs = [
        "gatelist_wc_orfs_genrule.txt",
    ],
    cmd = "wc -l $(locations :gatelist) $(locations :spef) > $@",
    tags = ["manual"],
)

# Exercise real OpenSTA from the OpenROAD source build.
# Requires: bazel_dep(name = "openroad") + git_override in MODULE.bazel.
orfs_run(
    name = "sta",
    src = ":lb_32x128_floorplan",
    outs = [
        "units.txt",
    ],
    openroad = "@openroad//openroad/sta:opensta",
    script = ":units.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "$(location units.txt)",
    },
)

build_test(
    name = "sta_test",
    tags = ["manual"],
    targets = [":sta"],
)

# orfs_flow() creates <name>_gds; gds_klayout_* assert which klayout
# binary it is given: the default (//:klayout, the one on PATH),
# --@bazel-orfs//:klayout_tool, and the flow's own klayout = ..., which
# wins over the flag.
sh_binary(
    name = "own_klayout",
    srcs = ["own_klayout.sh"],
)

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS | {
        "CORE_AREA": "1.026 1.080 6.372 3.510",
        "CORE_ASPECT_RATIO": "",
        "CORE_UTILIZATION": "",
        "DIE_AREA": "0 0 7.400 4.700",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCK_grid_strategy.tcl",
    },
    klayout = "//:klayout",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = {
        "IO_CONSTRAINTS": [":lb_32x128_io-placement.tcl"],
        "SDC_FILE": [":constraints-sram"],
    },
    tags = ["manual"],
    variant = "own_klayout",
    verilog_files = LB_VERILOG_FILES,
)

gds_klayout_test(
    name = "gds_klayout_default_test",
    klayout = "bin/klayout",
    target_under_test = "//test/smoketest:lb_32x128_sky130hd_gds",
)

gds_klayout_flag_test(
    name = "gds_klayout_flag_test",
    klayout = "test/own_klayout",
    target_under_test = "//test/smoketest:lb_32x128_sky130hd_gds",
)

gds_klayout_flag_test(
    name = "gds_klayout_own_test",
    klayout = "bin/klayout",
    target_under_test = ":lb_32x128_own_klayout_gds",
)

orfs_gds(
    name = "lb_32x128_sky130hd_gds",
    src = "//test/smoketest:lb_32x128_sky130hd_final",
    tags = ["manual"],
    variant = "base",
)

orfs_macro(
    name = "lb_32x128_sky130hd_macro",
    gds = ":lb_32x128_sky130hd_gds",
    lef = "//test/smoketest:lb_32x128_sky130hd_generate_abstract",
    lib = "//test/smoketest:lb_32x128_sky130hd_generate_abstract",
    module_top = "lb_32x128",
    tags = ["manual"],
)

sh_test(
    name = "lb_32x128_sky130hd_macro_test",
    srcs = ["macro_test.sh"],
    args = [
        "$(locations :lb_32x128_sky130hd_macro)",
    ],
    data = [":lb_32x128_sky130hd_macro"],
    tags = ["manual"],
)

# Test the openroad override mechanism using mock-openroad (fast in CI).
# Also tests the last_stage option to stop after floorplan without abstract.
# Test the openroad override mechanism using mock-openroad (fast in CI).
# Also tests the last_stage option to stop after floorplan without abstract.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    variant = "mock_openroad",
    verilog_files = LB_VERILOG_FILES,
)

# Exercise orfs_run's out_dir (tree-artifact output directory): the script
# decides at runtime what files land in $RUN_OUTPUT_DIR. Fast in CI via
# mock-openroad.
orfs_run(
    name = "run_out_dir_mock",
    src = ":lb_32x128_mock_openroad_floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    out_dir = "run_out_dir_mock_out",
    script = ":run_out_dir.tcl",
)

sh_test(
    name = "run_out_dir_test",
    srcs = ["run_out_dir_test.sh"],
    args = ["$(rootpath :run_out_dir_mock)"],
    data = [":run_out_dir_mock"],
)

# LOG_DIR names the log directory of the flow the src stage belongs to —
# where every stage's log and metrics json accumulates — not one derived
# from the consuming run's own package and variant. The two coincide only
# when the run is co-located with its src, so both cases are pinned: a run
# whose package differs from its src's (//test/log_dir_probe) found an
# empty LOG_DIR and left every src_logs consumer to hand-derive the path
# from an artifact it happened to know. A variant of its own is fine:
# LOG_DIR follows the src stage's FLOW_VARIANT, not this target's.
#
# The squashed cts flow is the src because it accumulates floorplan,
# place and cts in one directory, so the expected set spans stages.
orfs_run(
    name = "log_dir_probe_mock",
    src = ":lb_32x128_squashed_cts",
    outs = ["log_dir_probe.txt"],
    openroad = "//mock/openroad/src/bin:openroad",
    script = ":log_dir_probe.tcl",
    src_logs = True,
    user_arguments = {
        "OUTPUT": "$(location log_dir_probe.txt)",
    },
    variant = "log_dir_probe",
)

sh_test(
    name = "log_dir_probe_test",
    srcs = ["log_dir_probe_test.sh"],
    args = [
        "$(rootpath :log_dir_probe_expected.txt)",
        "$(rootpath :log_dir_probe.txt)",
    ],
    data = [
        ":log_dir_probe.txt",
        ":log_dir_probe_expected.txt",
    ],
)

exports_files(
    [
        "log_dir_probe.tcl",
        "log_dir_probe_expected.txt",
        "log_dir_probe_test.sh",
        "same_files_test.sh",
        "synth_discovery_netlist_test.sh",
    ],
    visibility = ["//test:__subpackages__"],
)

alias(
    name = "log_dir_probe_src",
    actual = ":lb_32x128_squashed_cts",
    visibility = ["//test:__subpackages__"],
)

# fork/join smoke on real OpenROAD (see fork/fork.tcl): a nested tree walk
# after load_design writing one JSON per leaf into out_dir, with an OpenSTA
# query in every forked child and a deliberate failing leaf.
orfs_run(
    name = "fork_smoke",
    src = ":lb_32x128_floorplan",
    openroad = "@openroad//:openroad",
    out_dir = "fork_smoke_out",
    script = ":fork_smoke.tcl",
    tags = ["manual"],
)

build_test(
    name = "fork_smoke_test",
    tags = ["manual"],
    targets = [":fork_smoke"],
)

# Manual target for testing the source-built OpenROAD locally.
# Run: bazelisk run //test:lb_32x128_openroad_gui_synth
# This builds OpenROAD from source and opens the synthesis results in
# the web viewer. Use after `bazelisk run //:bump` to
# verify the latest OpenROAD works with the flow.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    openroad = "@openroad//:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "openroad_gui",
    verilog_files = LB_VERILOG_FILES,
)

# Test squashed flow through cts: all stages after synth run as a single
# Bazel action. Shares mock_openroad synth to avoid conflicting action.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "cts",
    arguments = LB_ARGS,
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    squash = True,
    variant = "squashed",
    verilog_files = LB_VERILOG_FILES,
)

# Test squashed flow through final: exercises grt, route, and final stages
# in squashed mode.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "final",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    squash = True,
    variant = "squashed_final",
    verilog_files = LB_VERILOG_FILES,
)

sh_test(
    name = "lb_32x128_squashed_final_test",
    srcs = ["squashed_test.sh"],
    data = [":lb_32x128_squashed_final_final"],
)

# This should not be built with bazel build ..., as it fails
orfs_run(
    name = "cell_count_manual",
    src = ":lb_32x128_floorplan",
    outs = [
        "no-such-file-test.txt",
    ],
    extra_args = "> $WORK_HOME/test.txt",
    script = ":cell_count.tcl",
    tags = ["manual"],
)

# --- Mock unit tests ---

py_test(
    name = "mock_openroad_test",
    srcs = [
        "mock_helpers.py",
        "mock_openroad_test.py",
    ],
    data = [
        "//mock/openroad/src/bin:openroad.py",
        "//mock/openroad/src/bin:openroad_commands.py",
        "//mock/openroad/src/bin:tcl_interpreter.py",
    ],
    imports = ["."],
)

py_test(
    name = "openroad_commands_test",
    srcs = [
        "//mock/openroad/src/bin:openroad_commands.py",
        "//mock/openroad/src/bin:openroad_commands_test.py",
        "//mock/openroad/src/bin:tcl_interpreter.py",
    ],
    imports = ["."],
    deps = ["@bazel-orfs-dev-pip//pytest"],
)

py_test(
    name = "tcl_interpreter_test",
    srcs = [
        "//mock/openroad/src/bin:tcl_interpreter.py",
        "//mock/openroad/src/bin:tcl_interpreter_test.py",
    ],
    imports = ["."],
    deps = ["@bazel-orfs-dev-pip//pytest"],
)

py_test(
    name = "yosys_commands_test",
    srcs = ["yosys_commands_test_wrapper.py"],
    data = [
        "//mock/openroad/src/bin:tcl_interpreter.py",
        "//mock/yosys/src/bin:yosys.py",
        "//mock/yosys/src/bin:yosys_commands.py",
        "//mock/yosys/src/bin:yosys_commands_test.py",
    ],
    main = "yosys_commands_test_wrapper.py",
    deps = ["@bazel-orfs-dev-pip//pytest"],
)

# --- Mock-openroad build tests: fast validation of .bzl rule logic ---

build_test(
    name = "mock_openroad_floorplan_build_test",
    targets = [":lb_32x128_mock_openroad_floorplan"],
)

# --- quick_pins flag wiring test ---
#
# Verifies orfs_flow(quick_pins=True) injects the two TCL hooks as data deps
# on the place stage:
#   PRE_GLOBAL_PLACE_SKIP_IO_TCL -> @bazel-orfs//:quick_pins.tcl
#   FOOTPRINT_TCL                -> @bazel-orfs//:quick_pins_footprint_stub.tcl
# Pure analysis-time check; no OpenROAD invocation.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "place",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    quick_pins = True,
    sources = LB_SOURCES,
    variant = "quick_pins",
    verilog_files = LB_VERILOG_FILES,
)

quick_pins_data_dep_test(
    name = "quick_pins_place_data_dep_test",
    expected_basenames = ["quick_pins.tcl"],
    target = ":lb_32x128_quick_pins_place",
)

quick_pins_data_dep_test(
    name = "quick_pins_floorplan_data_dep_test",
    expected_basenames = ["quick_pins_footprint_stub.tcl"],
    target = ":lb_32x128_quick_pins_floorplan",
)

# Regression test for the synth → generate_metadata data-dep wiring in
# private/flow.bzl. Without it, genMetrics.py reads 1_2_yosys.v from a
# sandbox path that does not exist and synth__netlist__hash lands as
# "N/A". The metadata target's runfiles must carry the post-ABC netlist.
quick_pins_data_dep_test(
    name = "generate_metadata_synth_data_dep_test",
    expected_basenames = ["1_2_yosys.v"],
    target = ":regfile_128x65_generate_metadata",
)

build_test(
    name = "quick_pins_place_build_test",
    targets = [":lb_32x128_quick_pins_place"],
)

build_test(
    name = "mock_openroad_squashed_cts_build_test",
    targets = [":lb_32x128_squashed_cts"],
)

# Mock hierarchical flow: lb_32x128's abstract made by mock-openroad
# (mock_abstract), and a parent run through mock-openroad with lb_32x128
# as a macro (mock_hierarchy). The parent's macro is the real abstract its
# shared synthesis was made with; see its macros.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "cts",
    arguments = LB_ARGS | BLOCK_FLOORPLAN,
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    variant = "mock_abstract",
    verilog_files = LB_VERILOG_FILES,
)

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    abstract_stage = "place",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "GDS_ALLOW_EMPTY": "lb_32x128",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "PWR_NETS_VOLTAGES": "",
    },
    # the abstract lb_32x128_top_synth was made with: a stage takes its
    # macros from synthesis, and the mock abstract cannot be synthesised
    # against (mock-openroad writes its liberty cell without pins)
    macros = ["lb_32x128_generate_abstract"],
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_top_synth"},
    sources = LB_SOURCES,
    variant = "mock_hierarchy",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

build_test(
    name = "mock_hierarchy_build_test",
    targets = [":lb_32x128_top_mock_hierarchy_generate_abstract"],
)

# Test that ADDITIONAL_LEFS from sources (config.mk) and deps (macros)
# are merged, not overridden. Without merge_arguments(), the dep LEF
# would silently replace the source LEF.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    abstract_stage = "place",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "GDS_ALLOW_EMPTY": "lb_32x128",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "PWR_NETS_VOLTAGES": "",
    },
    # the abstract lb_32x128_top_synth was made with, whose LEF is the dep
    # LEF merged; see the flow above for why not the mock abstract
    macros = ["lb_32x128_generate_abstract"],
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_top_synth"},
    sources = LB_SOURCES | {
        "ADDITIONAL_LEFS": [":dummy_extra.lef"],
    },
    variant = "mock_hierarchy_merge",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

build_test(
    name = "mock_hierarchy_merge_build_test",
    targets = [":lb_32x128_top_mock_hierarchy_merge_generate_abstract"],
)

# Fixture for the macro-GDS input-scoping tests: a macro carrying a
# .gds, consumed by a full flow. Never built (manual) — the
# analysistests below only inspect its action graph.
write_file(
    name = "gds_scope_dummy_gds",
    out = "gds_scope_dummy.gds",
    content = ["dummy"],
)

orfs_macro(
    name = "gds_scope_macro",
    gds = ":gds_scope_dummy_gds",
    lef = ":lb_32x128_mock_abstract_generate_abstract",
    lib = ":lb_32x128_mock_abstract_generate_abstract",
    module_top = "lb_32x128",
)

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "GDS_ALLOW_EMPTY": "lb_32x128",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "PWR_NETS_VOLTAGES": "",
    },
    macros = ["gds_scope_macro"],
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "gds_scope",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

# A macro's .gds is read only by the GDS-emitting steps: synthesis and
# the PnR stages before final must not carry it (a macro .gds change
# with stable .lef/.lib used to re-run the parent's whole chain), while
# the final stage's klayout wrap keeps it.
synth_action_inputs_test(
    name = "macro_gds_synth_excluded_test",
    forbidden_input_basenames = ["gds_scope_dummy.gds"],
    output_basename = "1_2_yosys.v",
    target_under_test = ":lb_32x128_top_gds_scope_synth",
)

# A macro's .lef is read by the OpenROAD step that builds 1_synth.odb,
# not by yosys: a macro's pin or outline change with a stable .lib
# rebuilds the synth ODB, not the parent's netlist.
synth_action_inputs_test(
    name = "macro_lef_yosys_excluded_test",
    forbidden_input_basenames = ["lb_32x128.lef"],
    output_basename = "1_2_yosys.v",
    target_under_test = ":lb_32x128_top_gds_scope_synth",
)

synth_action_inputs_test(
    name = "macro_lef_synth_odb_included_test",
    output_basename = "1_synth.odb",
    required_input_basenames = ["lb_32x128.lef"],
    target_under_test = ":lb_32x128_top_gds_scope_synth",
)

synth_action_inputs_test(
    name = "macro_gds_floorplan_excluded_test",
    forbidden_input_basenames = ["gds_scope_dummy.gds"],
    output_basename = "2_floorplan.odb",
    target_under_test = ":lb_32x128_top_gds_scope_floorplan",
)

synth_action_inputs_test(
    name = "macro_gds_final_included_test",
    output_basename = "6_final.odb",
    required_input_basenames = ["gds_scope_dummy.gds"],
    target_under_test = ":lb_32x128_top_gds_scope_final",
)

# A parent of a block that has macros of its own: the parent's
# ADDITIONAL_LEFS/LIBS name the block's views only, the views its
# synthesis stages, while ADDITIONAL_GDS keeps the inner macro's layout
# for the final GDS merge. Never built (manual).
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    abstract_stage = "cts",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "GDS_ALLOW_EMPTY": "lb_32x128",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "PWR_NETS_VOLTAGES": "",
    },
    macros = ["gds_scope_macro"],
    sources = LB_SOURCES,
    tags = ["manual"],
    variant = "two_level_block",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

orfs_flow(
    name = "two_level_parent",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 48 48",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 50 50",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "PWR_NETS_VOLTAGES": "",
    },
    macros = [":lb_32x128_top_two_level_block_generate_abstract"],
    sources = LB_SOURCES,
    tags = ["manual"],
    top = "two_level_parent",
    verilog_files = ["rtl/lb_32x128_top.v"],
)

macro_arguments_test(
    name = "two_level_parent_synth_arguments_test",
    forbidden = {
        "ADDITIONAL_LEFS": ["lb_32x128.lef"],
        "ADDITIONAL_LIBS": [
            "lb_32x128_typ.lib",
            "lb_32x128.lib",
        ],
    },
    output_basename = "1_synth.analysis.json",
    required = {
        "ADDITIONAL_GDS": ["gds_scope_dummy.gds"],
        "ADDITIONAL_LEFS": ["lb_32x128_top.lef"],
        "ADDITIONAL_LIBS": ["lb_32x128_top_typ.lib"],
    },
    target_under_test = ":two_level_parent_synth",
)

synth_action_inputs_test(
    name = "two_level_parent_final_gds_test",
    output_basename = "6_final.odb",
    required_input_basenames = ["gds_scope_dummy.gds"],
    target_under_test = ":two_level_parent_final",
)

# Upstream metrics .json / report files feed only genMetrics.py: the
# PnR stage actions never open them, so they are declared by the
# metadata stages and dropped everywhere else (the jsons are supposed
# to be byte-stable, but OpenROAD is not trusted on that — consumers
# state the dependency, nobody is fed it for convenience).
synth_action_inputs_test(
    name = "metrics_jsons_not_in_cts_test",
    # 2_1_floorplan.json rides only LoggingInfo; 2_floorplan_final.rpt
    # and 2_floorplan.odb used to arrive one hop past their readers via
    # the src's OrfsDepInfo.files re-feeding the previous stage's whole
    # DefaultInfo (cts legitimately reads only place's own results).
    forbidden_input_basenames = [
        "1_synth.json",
        "2_1_floorplan.json",
        "2_floorplan.odb",
        "2_floorplan_final.rpt",
    ],
    output_basename = "4_cts.odb",
    target_under_test = ":lb_32x128_cts",
)

# A stage's action inputs stop one hop back: place reads floorplan's
# results (and the deliberately forwarded canonicalize RTLIL), never
# synth's netlist or ODB — those reached place only through floorplan's
# OrfsDepInfo.files re-feeding synth's whole DefaultInfo.
synth_action_inputs_test(
    name = "no_n_minus_2_inputs_place_test",
    forbidden_input_basenames = [
        "1_2_yosys.v",
        "1_synth.odb",
        "1_synth.vars",
    ],
    output_basename = "3_place.odb",
    required_input_basenames = ["2_floorplan.odb"],
    target_under_test = ":lb_32x128_top_gds_scope_place",
)

# 1_synth.vars left synth's DefaultInfo.files (no stage reads it) but
# MUST stay in the runfiles: odb-debug-style tooling recovers LIB_FILES
# by globbing *.vars there and fails silently without it.
runfiles_contents_test(
    name = "synth_vars_in_runfiles_test",
    required_basenames = ["1_synth.vars"],
    target_under_test = ":Mul_synth",
)

synth_action_inputs_test(
    name = "synth_vars_not_in_floorplan_test",
    forbidden_input_basenames = ["1_synth.vars"],
    output_basename = "2_floorplan.odb",
    target_under_test = ":lb_32x128_top_gds_scope_floorplan",
)

# Pins the intended consumer so an input-hygiene refactor can't
# silently starve genMetrics.py (it reads stage logs AND jsons).
synth_action_inputs_test(
    name = "metrics_jsons_reach_metadata_test",
    output_basename = "metadata.json",
    required_input_basenames = [
        "1_synth.log",
        "2_1_floorplan.json",
    ],
    target_under_test = ":lb_32x128_top_gds_scope_generate_metadata",
)

# Mock sweep test: tests orfs_sweep with an openroad override and a
# variant sharing synthesis. Uses mock-openroad for all stages.
orfs_sweep(
    name = "mock_sweep_lb",
    abstract_stage = "cts",
    arguments = LB_ARGS,
    openroad = "//mock/openroad/src/bin:openroad",
    sources = LB_SOURCES,
    sweep = {
        "sweep": {
            # no macros: lb_32x128 instantiates none, and the synthesis it
            # shares has none, so a stage would take none
            "previous_stage": {"floorplan": "lb_32x128_synth"},
            "sources": {
                "SDC_FILE": [":constraints-sram"],
            },
        },
    },
    verilog_files = ["rtl/L1MetadataArray.sv"],
)

build_test(
    name = "mock_sweep_build_test",
    targets = [":mock_sweep_lb_sweep_generate_abstract"],
)
# Pruning is validated implicitly: if orfs_sweep's previous_stage pruning
# is broken, the lb_32x128 sweep targets would fail at analysis time
# (duplicate actions or missing deps). No explicit query tests needed.

# --- User-facing binary tests: verify binaries work with mock environments ---

py_test(
    name = "fix_lint_test",
    srcs = ["fix_lint_test.py"],
    deps = ["//:fix_lint_lib"],
)

py_test(
    name = "public_surface_test",
    srcs = ["public_surface_test.py"],
    deps = ["//:public_surface_lib"],
)

py_test(
    name = "host_tools_test",
    srcs = ["host_tools_test.py"],
    deps = ["//:host_tools_lib"],
)

# //:dirty locates the reproducer tarball through the {name}_deps_tar
# companion, never through {name}_deps, which owns no tarball. Driven
# with a stub 'bazelisk' on PATH so no ORFS stage has to be built; also
# pins that a missing tarball prints a diagnostic instead of the bare
# 'set -e' abort it used to die of.
sh_test(
    name = "dirty_wrapper_test",
    size = "small",
    srcs = ["dirty_wrapper_test.sh"],
    args = ["$(rootpath //:dirty)"],
    data = ["//:dirty"],
)

# make.tpl's deployed-tree guard: a bare stage target is refused and the
# `do-` form named, `synth` is pointed at do-yosys (ORFS has no
# do-synth), and nothing is refused when FLOW_HOME comes from the
# build's environment.
sh_test(
    name = "make_stage_guard_test",
    size = "small",
    srcs = ["make_stage_guard_test.sh"],
    args = ["$(rootpath //:make.tpl)"],
    data = ["//:make.tpl"],
)

slang_frontend_test_suite(name = "slang_frontend_test")

hierarchical_default_test_suite(name = "hierarchical_default_test")

repeatable_default_test_suite(name = "repeatable_default_test")

metrics_default_test_suite(name = "metrics_default_test")

# The frontend policy reaches a standalone orfs_synth, not just a flow,
# and yosys_frontend_reason is consumed by the macro: orfs_synth_rule
# has no such attribute, so without the pop this fails at analysis the
# way user_stages did. Loading the target is the test; it is never
# built.
orfs_synth(
    name = "frontend_reason_synth",
    arguments = LB_ARGS | {
        "SDC_FILE": "$(location :constraints-sram)",
        "SYNTH_HDL_FRONTEND": "verific",
    },
    data = [":constraints-sram"],
    module_top = "lb_32x128",
    tags = ["manual"],
    # Same module_top as lb_32x128_synth; a distinct variant keeps
    # the two result trees from claiming the same output paths.
    variant = "frontend_reason",
    verilog_files = LB_VERILOG_FILES,
    yosys_frontend_reason = "load-only fixture: pins that the reason is accepted and consumed",
)

sh_test(
    name = "klayout_wrapper_test",
    srcs = ["tool_wrapper_test.sh"],
    args = [
        "$(rootpath //:klayout)",
        "klayout",
    ],
    data = ["//:klayout"],
)

sh_test(
    name = "openroad_wrapper_test",
    srcs = ["tool_wrapper_test.sh"],
    args = [
        "$(rootpath //:openroad)",
        "openroad",
    ],
    data = ["//:openroad"],
)

# --- Fully-mock flows for deps integration tests ---
# These use mock-yosys (synth) + mock-openroad (other stages) so the
# deps integration test script needs no real tool builds.

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    sources = LB_SOURCES,
    variant = "mock",
    verilog_files = LB_VERILOG_FILES,
    yosys = "//mock/yosys/src/bin:yosys",
)

# Cross-package verilog (//another:) exercises external package handling.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "tag_array_64x184",
    arguments = TAG_ARRAY_ARGUMENTS,
    last_stage = "floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    sources = {
        "IO_CONSTRAINTS": [":io-sram"],
        "SDC_FILE": [":constraints-sram"],
    },
    variant = "mock",
    verilog_files = ["//another:tag_array_64x184.sv"],
    yosys = "//mock/yosys/src/bin:yosys",
)

# Fully-mock abstract chain: reuses lb_32x128_mock_synth, adds
# mock-openroad floorplan through cts for abstract generation.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    abstract_stage = "cts",
    arguments = LB_ARGS | BLOCK_FLOORPLAN,
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_mock_synth"},
    sources = LB_SOURCES,
    variant = "mock_full_abstract",
    verilog_files = LB_VERILOG_FILES,
)

# Verify that orfs_macro forwards lib_pre_layout from the inner
# orfs_abstract. This is a bare orfs_macro wrapping the mock abstract
# (which has abstract_stage="cts", past "place", so it emits a
# pre-layout abstract). The test asserts lib_pre_layout is non-None.
orfs_macro(
    name = "lb_32x128_mock_macro_wrapper",
    lef = ":lb_32x128_mock_full_abstract_generate_abstract",
    lib = ":lb_32x128_mock_full_abstract_generate_abstract",
    module_top = "lb_32x128",
)

lib_pre_layout_test(
    name = "lib_pre_layout_macro_test",
    target = ":lb_32x128_mock_macro_wrapper",
)

# Fully-mock hierarchical flow for deps integration tests.
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128_top",
    arguments = SRAM_ARGUMENTS | {
        "CORE_AREA": "2 2 23 23",
        "CORE_MARGIN": "2",
        "DIE_AREA": "0 0 25 25",
        "GDS_ALLOW_EMPTY": "lb_32x128",
        "RTLMP_MIN_CHANNEL_SIZE": "10 10",
        "PDN_TCL": "$(PLATFORM_DIR)/openRoad/pdn/BLOCKS_grid_strategy.tcl",
        "PLACE_DENSITY": "0.65",
        "PWR_NETS_VOLTAGES": "",
    },
    last_stage = "floorplan",
    macros = ["lb_32x128_mock_full_abstract_generate_abstract"],
    openroad = "//mock/openroad/src/bin:openroad",
    sources = LB_SOURCES,
    variant = "mock_full_hierarchy",
    verilog_files = ["rtl/lb_32x128_top.v"],
    yosys = "//mock/yosys/src/bin:yosys",
)

# The stages' reproducer tarballs, for the tests below: each stage target
# carries one in its "deps" output group, built only when asked for.
# Test-only names; shipped flows have no per-stage deps targets
# (`bazelisk run //:dirty -- archive <flow> <stage> <file>` makes one).

filegroup(
    name = "lb_32x128_mock_floorplan_deps_tar",
    srcs = [":lb_32x128_mock_floorplan"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_mock_openroad_floorplan_deps_tar",
    srcs = [":lb_32x128_mock_openroad_floorplan"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_mock_run_with_deps_deps_tar",
    srcs = [":lb_32x128_mock_run_with_deps"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_mock_synth_deps_tar",
    srcs = [":lb_32x128_mock_synth"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_squashed_final_final_deps_tar",
    srcs = [":lb_32x128_squashed_final_final"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_substeps_floorplan_deps_tar",
    srcs = [":lb_32x128_substeps_floorplan"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_synth_deps_tar",
    srcs = [":lb_32x128_synth"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "lb_32x128_top_mock_full_hierarchy_floorplan_deps_tar",
    srcs = [":lb_32x128_top_mock_full_hierarchy_floorplan"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "mock_tuner_executable_with_deps_deps_tar",
    srcs = [":mock_tuner_executable_with_deps"],
    output_group = "deps",
    tags = ["manual"],
)

filegroup(
    name = "tag_array_64x184_mock_floorplan_deps_tar",
    srcs = [":tag_array_64x184_mock_floorplan"],
    output_group = "deps",
    tags = ["manual"],
)

# --- orfs_run: the reproducer tarball on a run target ---
# Fully mock (mock openroad + mock yosys), so this costs no real tool build.

orfs_run(
    name = "lb_32x128_mock_run_with_deps",
    src = ":lb_32x128_mock_floorplan",
    outs = ["lb_32x128_mock_run_with_deps.yaml"],
    script = ":report_named.tcl",
    tags = ["manual"],
    user_arguments = {
        "OUTPUT": "lb_32x128_mock_run_with_deps.yaml",
    },
)

# The deployed reproducer carries a usable config.mk, same as a stage's.
sh_test(
    name = "deps_deploy_run_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :lb_32x128_mock_run_with_deps_deps_tar)",
        "config_contains",
        "DESIGN_NAME",
    ],
    data = [":lb_32x128_mock_run_with_deps_deps_tar"],
    tags = ["manual"],
)

deps_output_group_test(
    name = "deps_output_group_run_test",
    tags = ["manual"],
    target = ":lb_32x128_mock_run_with_deps_deps_tar",
)

# --- Deps deploy tests: verify end-to-end deploy workflow ---
# These replace deps_integration_test.sh with Bazel-native tests
# that receive pre-built tarballs — no nested bazelisk calls.

sh_test(
    name = "deps_deploy_synth_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :lb_32x128_mock_synth_deps_tar)",
        "dir_exists",
    ],
    data = [":lb_32x128_mock_synth_deps_tar"],
    tags = ["manual"],
)

sh_test(
    name = "deps_deploy_floorplan_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :lb_32x128_mock_floorplan_deps_tar)",
        "print_flow_home",
    ],
    data = [":lb_32x128_mock_floorplan_deps_tar"],
    tags = ["manual"],
)

sh_test(
    name = "deps_deploy_real_floorplan_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :tag_array_64x184_mock_floorplan_deps_tar)",
        "print_flow_home",
    ],
    data = [":tag_array_64x184_mock_floorplan_deps_tar"],
    tags = ["manual"],
)

sh_test(
    name = "deps_deploy_hierarchy_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :lb_32x128_top_mock_full_hierarchy_floorplan_deps_tar)",
        "config_contains",
        "ADDITIONAL_LEFS",
    ],
    data = [":lb_32x128_top_mock_full_hierarchy_floorplan_deps_tar"],
    tags = ["manual"],
)

sh_test(
    name = "deps_deploy_openroad_exe_env_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :lb_32x128_mock_floorplan_deps_tar)",
        "openroad_exe_env",
    ],
    data = [":lb_32x128_mock_floorplan_deps_tar"],
    tags = ["manual"],
)

sh_test(
    name = "deps_deploy_make_passthrough_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :tag_array_64x184_mock_floorplan_deps_tar)",
        "make_passthrough",
    ],
    data = [":tag_array_64x184_mock_floorplan_deps_tar"],
    tags = ["manual"],
)

sh_test(
    name = "deps_deploy_run_substep_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :tag_array_64x184_mock_floorplan_deps_tar)",
        "run_substep",
    ],
    data = [":tag_array_64x184_mock_floorplan_deps_tar"],
    tags = ["manual"],
)

# //:dirty's output groups on a stage: `next` builds deps_scripts and
# deps_inputs, which must not carry the earlier stage's results.
deps_groups_test(
    name = "deps_groups_floorplan_test",
    results = ["1_synth.odb"],
    target = ":lb_32x128_mock_floorplan",
)

# --- Deps tarball tests: verify on-demand deps deployment ---

# Test deps tarball on synth (yosys) stage
deps_output_group_test(
    name = "deps_output_group_synth_test",
    tags = ["manual"],
    target = ":lb_32x128_synth_deps_tar",
)

# Test deps tarball on floorplan (openroad) stage
deps_output_group_test(
    name = "deps_output_group_floorplan_test",
    tags = ["manual"],
    target = ":lb_32x128_mock_openroad_floorplan_deps_tar",
)

# Test deps tarball on squashed flow stage
deps_output_group_test(
    name = "deps_output_group_squashed_test",
    tags = ["manual"],
    target = ":lb_32x128_squashed_final_final_deps_tar",
)

# --- Substep output group tests: verify per-substep .odb caching ---

# Flow with substeps=True to test intermediate .odb capture
# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "floorplan",
    openroad = "//mock/openroad/src/bin:openroad",
    previous_stage = {"floorplan": ":lb_32x128_synth"},
    sources = LB_SOURCES,
    substeps = True,
    variant = "substeps",
    verilog_files = LB_VERILOG_FILES,
)

# First substep: verifies chain starts correctly
output_group_test(
    name = "substep_first_output_group_test",
    output_group = "substep_2_1_floorplan",
    target = ":lb_32x128_substeps_floorplan",
)

# Last substep: verifies no conflict with final 2_floorplan.odb result
output_group_test(
    name = "substep_last_output_group_test",
    output_group = "substep_2_4_floorplan_pdn",
    target = ":lb_32x128_substeps_floorplan",
)

# deps tarball still works alongside substeps=True
deps_output_group_test(
    name = "deps_output_group_substeps_test",
    tags = ["manual"],
    target = ":lb_32x128_substeps_floorplan_deps_tar",
)

# The binaries a test runs directly, in the exec configuration the flow
# stages build them in: `@openroad` or `@yosys` in a test's data would
# compile each a second time (exec_tool.bzl).
exec_tool(
    name = "openroad_exec",
    tool = "@openroad",
    visibility = ["//test:__subpackages__"],
)

exec_tool(
    name = "yosys_exec",
    tool = "@yosys",
    visibility = ["//test:__subpackages__"],
)

# --- BCR yosys module layout tests ---
# Smoke tests over the BCR yosys module's layout (plugin hdrs, share
# tree): glob + analysis only, no compilation. A yosys bump that
# reorganizes the module fails here first. BCR yosys is already
# fetched for @yosys//:yosys_share.

build_test(
    name = "yosys_hdrs_build_test",
    targets = ["@yosys//:hdrs"],
)

build_test(
    name = "yosys_share_build_test",
    targets = ["@yosys//:yosys_share"],
)

# ORFS's synth.tcl: an SYNTH_RETIME_MODULES
# entry is a glob over the modules flattening left, one that matches none
# is an error, and in a partition it is skipped. Fast: yosys runs the
# script's retime block directly on a 4-module fixture, no ORFS flow.
sh_test(
    name = "synth_retime_select_test",
    srcs = ["synth_retime_select_test.sh"],
    args = [
        "$(rootpath :yosys_exec)",
        "$(location :synth_retime_select_test.tcl)",
        "$(location :synth_retime_select_test.v)",
        "$(location @orfs//flow:scripts/synth.tcl)",
    ],
    data = [
        ":synth_retime_select_test.tcl",
        ":synth_retime_select_test.v",
        ":yosys_exec",
        "@orfs//flow:scripts/synth.tcl",
    ],
)

# Guards the SYNTH_KEEP_MODULES typo-check in synth.tcl / synth_keep.tcl.
# Pre-fix: `select "$mod" "$mod\\$*"` silently no-matched on a misspelled name,
# so a typo in SYNTH_KEEP_MODULES dropped keep_hierarchy without complaint.
# Post-fix: walk via `catch {rtlil::set_attr -mod $module keep_hierarchy 1}`,
# accumulate missing names, error at end. Partition synthesis (SYNTH_BLACKBOXES)
# skips the strict check. Fast: drives yosys directly on a 4-module fixture.
sh_test(
    name = "synth_keep_modules_check_test",
    srcs = ["synth_keep_modules_check_test.sh"],
    args = [
        "$(rootpath :yosys_exec)",
        "$(location :synth_keep_modules_check_test.tcl)",
        "$(location :synth_keep_modules_check_test.v)",
        "$(location //:synth.tcl)",
        "$(location //:synth_keep.tcl)",
    ],
    data = [
        ":synth_keep_modules_check_test.tcl",
        ":synth_keep_modules_check_test.v",
        ":yosys_exec",
        "//:synth.tcl",
        "//:synth_keep.tcl",
    ],
)

orfs_variables(
    name = "my_variables",
    arguments = {
        "MY_CUSTOM_VAR": "42",
    },
)

orfs_run(
    name = "my_run_test",
    src = ":lb_32x128_synth",
    outs = ["my_run_test.txt"],
    extra_arguments = [":my_variables"],
    script = "write_my_var.tcl",
    user_arguments = {
        "OUTPUT": "$(location :my_run_test.txt)",
    },
)

sh_test(
    name = "extra_arguments_test",
    srcs = ["verify_my_var.sh"],
    args = ["$(location :my_run_test.txt)"],
    data = [":my_run_test.txt"],
)

write_file(
    name = "dump_floorplan_vars_tcl",
    out = "dump_floorplan_vars.tcl",
    content = ["""
set out_file $env(OUT_vars_txt)
set fp [open $out_file w]
foreach var {CORE_UTILIZATION CORE_MARGIN PLACE_DENSITY} {
    if {[info exists env($var)]} {
        puts $fp "$var=$env($var)"
    } else {
        puts $fp "$var=MISSING"
    }
}
close $fp
"""],
)

orfs_run(
    name = "verify_synth_propagated_vars",
    src = ":lb_32x128_shared_synth_floorplan",
    outs = ["propagated_vars.txt"],
    script = ":dump_floorplan_vars_tcl",
    # Read by dump_floorplan_vars_tcl, not by ORFS.
    user_arguments = {
        "OUT_vars_txt": "$(location :propagated_vars.txt)",
    },
)

sh_test(
    name = "orfs_run_info_propagation_test",
    srcs = ["verify_orfs_run_vars.sh"],
    args = ["$(location :propagated_vars.txt)"],
    data = [":propagated_vars.txt"],
)

orfs_run_executable(
    name = "mock_tuner_executable",
    src = ":lb_32x128_floorplan",
    script = ":cell_count.tcl",
    tags = ["manual"],
)

py_test(
    name = "run_executable_test",
    srcs = ["run_executable_test.py"],
    data = [
        ":mock_tuner_executable",
        ":run_executable_custom_cmd",
        ":run_executable_with_args",
    ],
)

# orfs_run_executable carries a reproducer tarball like every stage, so a
# bug hit in a tight-loop run can be handed over self-contained.
orfs_run_executable(
    name = "mock_tuner_executable_with_deps",
    src = ":lb_32x128_mock_floorplan",
    script = ":cell_count.tcl",
    tags = ["manual"],
)

deps_output_group_test(
    name = "deps_output_group_run_executable_test",
    tags = ["manual"],
    target = ":mock_tuner_executable_with_deps_deps_tar",
)

sh_test(
    name = "deps_deploy_run_executable_test",
    srcs = ["deps_deploy_test.sh"],
    args = [
        "$(location :mock_tuner_executable_with_deps_deps_tar)",
        "config_contains",
        "DESIGN_NAME",
    ],
    data = [":mock_tuner_executable_with_deps_deps_tar"],
    tags = ["manual"],
)

orfs_run_executable(
    name = "run_executable_with_args",
    src = ":lb_32x128_floorplan",
    arguments = {"PLACE_DENSITY": "0.10"},
    script = ":cell_count.tcl",
    tags = ["manual"],
)

orfs_run_executable(
    name = "run_executable_custom_cmd",
    src = ":lb_32x128_floorplan",
    cmd = "print-PLACE_DENSITY",
    script = ":cell_count.tcl",
    tags = ["manual"],
)

write_file(
    name = "test_source_1",
    out = "test_source_1.txt",
    content = ["test_source_content"],
)

write_file(
    name = "test_source_2",
    out = "test_source_2.txt",
    content = ["second_source_content"],
)

write_file(
    name = "dump_sources_tcl",
    out = "dump_sources.tcl",
    content = ["""
set fp [open $::env(OUT_vars_txt) w]
set fd1 [open $::env(TEST_SOURCE_1) r]
puts $fp [read $fd1]
close $fd1
foreach src $::env(TEST_SOURCES) {
    set fdn [open $src r]
    puts $fp [read $fdn]
    close $fdn
}
close $fp
"""],
)

orfs_run(
    name = "test_orfs_run_sources",
    src = ":lb_32x128_synth",
    outs = ["test_orfs_run_sources.txt"],
    script = ":dump_sources_tcl",
    # Read by dump_sources_tcl, not by ORFS.
    user_arguments = {
        "OUT_vars_txt": "$(location :test_orfs_run_sources.txt)",
    },
    user_sources = {
        "TEST_SOURCE_1": ":test_source_1",
        "TEST_SOURCES": [
            ":test_source_1",
            ":test_source_2",
        ],
    },
)

sh_test(
    name = "orfs_run_sources_test",
    srcs = ["verify_orfs_run_sources.sh"],
    args = ["$(location :test_orfs_run_sources.txt)"],
    data = [":test_orfs_run_sources.txt"],
)

orfs_test(
    name = "test_orfs_test_sources",
    src = ":lb_32x128_mock_openroad_floorplan",
    cmd = "run",
    data = [":verify_orfs_test_sources.tcl"],
    openroad = "//mock/openroad/src/bin:openroad",
    user_arguments = {
        "SCRIPT": "$(location :verify_orfs_test_sources.tcl)",
    },
    user_sources = {
        "TEST_SOURCE_1": ":test_source_1",
        "TEST_SOURCES": [
            ":test_source_1",
            ":test_source_2",
        ],
    },
)

orfs_test(
    name = "test_leak_single_stage",
    src = ":lb_32x128_place",
    cmd = "run",
    script = ":verify_no_leak.tcl",
    stages = ["synth"],
)

orfs_test(
    name = "test_leak_two_stages",
    src = ":lb_32x128_place",
    cmd = "run",
    script = ":verify_no_leak.tcl",
    stages = [
        "synth",
        "floorplan",
    ],
)

orfs_test(
    name = "test_leak_empty_stages",
    src = ":lb_32x128_place",
    cmd = "run",
    script = ":verify_leak.tcl",
    stages = [],
)

orfs_test(
    name = "test_platform_not_filtered",
    src = ":lb_32x128_place",
    cmd = "run",
    script = ":verify_platform.tcl",
)

orfs_test(
    name = "test_macro_synth",
    src = ":lb_32x128_top_synth",
    cmd = "run",
    openroad = "//mock/openroad/src/bin:openroad",
    script = ":verify_macro_collateral.tcl",
    stages = ["synth"],
    yosys = "//mock/yosys/src/bin:yosys",
)

orfs_test(
    name = "test_macro_floorplan",
    src = ":lb_32x128_top_floorplan",
    cmd = "run",
    openroad = "//mock/openroad/src/bin:openroad",
    script = ":verify_macro_collateral.tcl",
    stages = ["floorplan"],
    yosys = "//mock/yosys/src/bin:yosys",
)

# The <flow>_estimate report (docs/estimate.md): generated for every
# flow with a floorplan stage. Assert the JSON exists and carries the
# fields the differential protocol reads.
sh_test(
    name = "lb_32x128_estimate_test",
    srcs = ["estimate_test.sh"],
    args = ["$(rootpath :lb_32x128_estimate.json)"],
    data = [":lb_32x128_estimate.json"],
)

# ORFS's AUTO_MEMORIES rules name flow/scripts/memories/*.tcl and
# *.py as prerequisites, and no `scripts/*` glob reaches that
# subdirectory. Pins the staged set so a design with AUTO_MEMORIES=1
# cannot regress to "No rule to make target
# .../memories/extract_memories.tcl" -- a packaging omission that reads
# like a Makefile bug. See MAKEFILE_SHARED in orfs_source.bzl.
sh_test(
    name = "auto_memories_staged_test",
    size = "small",
    srcs = ["auto_memories_staged_test.sh"],
    data = [
        "@orfs//flow:makefile",
        "@orfs//flow:makefile_yosys",
        "@orfs//tools/FakeRAM2.0:all_files",
    ],
)

# A retired variable is refused, naming its replacement: ORFS ignores a
# variable it does not know, so a flow still setting one would build
# without the register files it asks for. In arguments or sources the
# unknown-variable check refuses it at load, which no test can catch;
# these pass it through user_arguments, the escape hatch that check
# exempts, and the stage rule refuses it at analysis.
orfs_synth(
    name = "retired_structured_memories_synth",
    arguments = LB_ARGS | {
        "SDC_FILE": "$(location :constraints-sram)",
    },
    data = [":constraints-sram"],
    module_top = "lb_32x128",
    tags = ["manual"],
    user_arguments = {
        "STRUCTURED_MEMORIES": "$(location :constraints-sram)",
    },
    verilog_files = LB_VERILOG_FILES,
)

orfs_floorplan(
    name = "retired_structured_placement_floorplan",
    src = ":lb_32x128_synth",
    arguments = LB_ARGS,
    sources = LB_SOURCES,
    tags = ["manual"],
    user_arguments = {
        "STRUCTURED_PLACEMENT": "1",
    },
    variant = "retired",
)

[
    analysis_failure_test(
        name = "%s_refused_test" % name,
        message = message,
        target_under_test = ":" + name,
    )
    for name, message in [
        (
            "retired_structured_memories_synth",
            "STRUCTURED_MEMORIES is retired: AUTO_MEMORIES_REGFILES",
        ),
        (
            "retired_structured_placement_floorplan",
            "STRUCTURED_PLACEMENT is retired: AUTO_MEMORIES_MACRO_PLACE",
        ),
    ]
]

# FLOW_INPUT_VARIANT: a stage whose src is another variant's reads the
# previous stage's result where src wrote it (ORFS's load_stage_input),
# not a copy moved into its own tree. One flow straight through, and at
# every stage a fork that runs that stage alone from the straight flow's
# previous stage; each fork's results are byte-identical to the straight
# flow's.
FIV_STAGES = [
    ("floorplan", "synth", "2_floorplan"),
    ("place", "floorplan", "3_place"),
    ("cts", "place", "4_cts"),
    ("grt", "cts", "5_1_grt"),
    ("route", "grt", "5_route"),
    ("final", "route", "6_final"),
]

# buildifier: disable=duplicated-name
orfs_flow(
    name = "lb_32x128",
    arguments = LB_ARGS,
    last_stage = "final",
    sources = LB_SOURCES,
    variant = "fiv",
    verilog_files = LB_VERILOG_FILES,
)

[
    # buildifier: disable=duplicated-name
    orfs_flow(
        name = "lb_32x128",
        arguments = LB_ARGS,
        last_stage = stage,
        previous_stage = {stage: ":lb_32x128_fiv_" + previous},
        sources = LB_SOURCES,
        variant = "fiv_" + stage,
        verilog_files = LB_VERILOG_FILES,
    )
    for stage, previous, _ in FIV_STAGES
]

[
    filegroup(
        name = "lb_32x128_{}_{}_{}".format(variant, stage, ext),
        srcs = [":lb_32x128_{}_{}".format(variant, stage)],
        output_group = "{}.{}".format(stem, ext),
    )
    for stage, _, stem in FIV_STAGES
    for variant in [
        "fiv",
        "fiv_" + stage,
    ]
    for ext in [
        "odb",
        "sdc",
    ]
]

sh_test(
    name = "flow_input_variant_test",
    srcs = ["same_files_test.sh"],
    args = [
        "$(location :lb_32x128_{}_{}_{})".format(variant, stage, ext)
        for stage, _, _ in FIV_STAGES
        for ext in [
            "sdc",
            "odb",
        ]
        for variant in [
            "fiv",
            "fiv_" + stage,
        ]
    ],
    data = [
        ":lb_32x128_{}_{}_{}".format(variant, stage, ext)
        for stage, _, _ in FIV_STAGES
        for ext in [
            "sdc",
            "odb",
        ]
        for variant in [
            "fiv",
            "fiv_" + stage,
        ]
    ],
)

# generate_abstract's clock tree path check (carried patch 0231): passes
# a model in order, stops on a max_clock_tree_path below its min and on a
# model it cannot read.
sh_test(
    name = "check_clock_tree_paths_test",
    srcs = ["check_clock_tree_paths/test.sh"],
    args = [
        "$(rootpath :openroad_exec)",
        "$(rootpath check_clock_tree_paths/test.tcl)",
        "$(rootpath @orfs//flow:scripts/check_clock_tree_paths.tcl)",
        "$(rootpath check_clock_tree_paths/r31.lib)",
    ],
    data = [
        "check_clock_tree_paths/main.lib",
        "check_clock_tree_paths/r31.lib",
        "check_clock_tree_paths/table.lib",
        "check_clock_tree_paths/test.tcl",
        ":openroad_exec",
        "@orfs//flow:scripts/check_clock_tree_paths.tcl",
    ],
)

diff_test(
    name = "variables_yaml_test",
    file1 = "@orfs//flow:scripts/variables.yaml",
    file2 = "@orfs_variable_metadata//:variables.yaml",
)

# Synthesis makes up no logs/1_synth.json: flow.sh's `openroad -metrics`
# writes it in do-1_synth, for yosys (serial and parallel) and for
# OpenROAD-SYN (gcd), and a run that did not fails.
[synth_metrics_not_fabricated_test(
    name = "%s_metrics_not_fabricated_test" % name,
    target_under_test = target,
) for name, target in [
    ("lb_32x128", ":lb_32x128_synth"),
    ("discovered_modules", ":discovered_modules_synth"),
    ("gcd_syn", "@orfs//flow/designs/asap7/gcd:gcd_synth"),
]]

# config_mk_parser over its DSL fixtures and over ORFS's own config.mk
# corpus (@orfs_config_mk, dev-only, hence here and not beside the parser
# in the shipped root package).
py_test(
    name = "config_mk_parser_test",
    srcs = ["config_mk_parser_test.py"],
    data = [
        "@orfs_config_mk//:config_mk",
        "@orfs_config_mk//:flow/designs/ROOT",
    ],
    env = {"ORFS_DESIGNS_ROOT": "$(rlocationpath @orfs_config_mk//:flow/designs/ROOT)"},
    deps = ["//:config_mk_parser_lib"],
)

# No synthesis action touches a result it is meant to write: a keep
# checkpoint, a partition's netlist or a canonicalized RTLIL that make
# did not write fails the action, instead of reaching the next one as an
# empty file. One test per path: serial, discovered keep with
# partitions, a pinned list grouped into one partition, and pinned
# per-module slices with AUTO_MEMORIES, the global and the sliced.
[synth_results_not_touched_test(
    name = "%s_results_not_touched_test" % target,
    target_under_test = ":%s_synth" % target,
) for target in [
    "lb_32x128",
    "discovered_modules",
    "nested_kept",
    "lb_32x128_keep_top_global",
    "lb_32x128_keep_top_slices",
]]

# //:yosys-check and //:make-yosys-netlist: a stage missing on both
# sides fails the comparison, never a MATCH.
sh_test(
    name = "odb_compare_test",
    size = "small",
    srcs = ["odb_compare_test.sh"],
    data = [
        "//:make-yosys-netlist.sh",
        "//:yosys-check.sh",
    ],
)

# A VERILOG_FILES entry the config.mk parser could not make into a label
# is not dropped: filter_verilog_files() adds a target that fails
# analysis listing it, so the design's targets fail, not elaborate
# without the file, while the package still loads.
UNLABELABLE_VERILOG_FILES = filter_verilog_files(
    [
        "//test:rtl/kept_modules_top.v",
        "$(PLATFORM_DIR)/clkgate.v",
        "//.:x.v",
        "//test:include",
    ],
    design = "unlabelable_fixture",
)

analysis_failure_test(
    name = "unlabelable_verilog_files_test",
    message = """unlabelable_fixture: 2 VERILOG_FILES entries could not be made into labels:
  $(PLATFORM_DIR)/clkgate.v (unresolved make variable or wildcard)
  //.:x.v (not a usable bazel label)""",
    target_under_test = ":unlabelable_fixture_unlabelable_verilog_files",
)

# The failing target is among the flow's verilog files; the include
# directory is not.
write_file(
    name = "unlabelable_verilog_files_list",
    out = "unlabelable_verilog_files_list.txt",
    content = UNLABELABLE_VERILOG_FILES + [""],
)

write_file(
    name = "unlabelable_verilog_files_expected",
    out = "unlabelable_verilog_files_expected.txt",
    content = [
        "//test:rtl/kept_modules_top.v",
        ":unlabelable_fixture_unlabelable_verilog_files",
        "",
    ],
)

diff_test(
    name = "unlabelable_verilog_files_list_test",
    file1 = ":unlabelable_verilog_files_list",
    file2 = ":unlabelable_verilog_files_expected",
)

# auto_floorplan_candidate.tcl: a candidate with no clock, no constrained
# path or no DRC report is an error, never period 0 or zero DRCs.
sh_test(
    name = "auto_floorplan_candidate_test",
    size = "small",
    srcs = ["auto_floorplan_candidate_test.sh"],
    data = [
        "auto_floorplan_candidate_test.tcl",
        "//:auto_floorplan_candidate.tcl",
        "@tcl_lang//:tclsh",
    ],
    env = {
        "AF_CANDIDATE_TCL": "$(rootpath //:auto_floorplan_candidate.tcl)",
        "AF_TEST_TCL": "$(rootpath auto_floorplan_candidate_test.tcl)",
        "TCLSH": "$(rootpath @tcl_lang//:tclsh)",
    },
)

# synth.tcl: a SYNTH_BLACKBOXES name that is not in a whole-design
# checkpoint fails; in a partition's own slice it is skipped.
sh_test(
    name = "synth_blackboxes_test",
    size = "small",
    srcs = ["synth_blackboxes_test.sh"],
    data = [
        ":synth_blackboxes_test.tcl",
        ":synth_keep_modules_check_test.v",
        ":yosys_exec",
        "//:synth.tcl",
    ],
    env = {
        "SYNTH_TCL": "$(rootpath //:synth.tcl)",
        "TEST_TCL": "$(rootpath :synth_blackboxes_test.tcl)",
        "TEST_VERILOG": "$(rootpath :synth_keep_modules_check_test.v)",
        "YOSYS": "$(rootpath :yosys_exec)",
    },
)

# compute_slack_margin.tcl: a design with no setup path, or no stage ODB,
# is an error; no hold path keeps its generous default.
sh_test(
    name = "compute_slack_margin_test",
    size = "small",
    srcs = ["compute_slack_margin_test.sh"],
    data = [
        "compute_slack_margin_test.tcl",
        "//:compute_slack_margin.tcl",
        "@tcl_lang//:tclsh",
    ],
    env = {
        "COMPUTE_SLACK_MARGIN_TCL": "$(rootpath //:compute_slack_margin.tcl)",
        "SLACK_MARGIN_TEST_TCL": "$(rootpath compute_slack_margin_test.tcl)",
        "TCLSH": "$(rootpath @tcl_lang//:tclsh)",
    },
)
