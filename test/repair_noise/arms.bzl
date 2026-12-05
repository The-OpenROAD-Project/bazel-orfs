"""ORFS designs as ORFS has them, each through global route in the arms of
the repair-scope study: does the setup repair that moved XiangShan
(PARALLEL_EVAL at high effort, reg2reg first at global route) move ORFS's
own designs by more than a seed change does?

The harness shape is the retime and two-pass studies' (repair_arms on
study/retime-12304); every arm starts from synthesis, since the arms'
variables reach floorplan's repair too, and synthesis is shared because
no arm sets a synthesis variable."""

load("@bazel-orfs//:openroad.bzl", "orfs_flow")
load("@orfs_designs//:designs.bzl", "DESIGNS")
load("//private:stages.bzl", "split_user_variables")

def _orfs(labels):
    """DESIGNS' labels are ORFS's own, relative to its repository."""
    return ["@orfs" + x if x.startswith("//") else x for x in labels]

PARALLEL_EVAL_HIGH = {
    "SETUP_REPAIR_EFFORT": "high",
    "SETUP_REPAIR_PHASES": "PARALLEL_EVAL",
}

# ctl: the design as ORFS runs it: LEGACY repair unless its config.mk
#     selects PARALLEL_EVAL, TNS_END_PERCENT 100.
# pe: arm A, PARALLEL_EVAL at high effort in every stage the two variables
#     scope (floorplan, place, cts, grt). The same repair as ctl on a
#     design that selects PARALLEL_EVAL itself (high is its default
#     effort), so there the two must agree.
# pe_r2r: arm B, A with global route's setup repairs run reg2reg first
#     (SETUP_REPAIR_REG2REG_FIRST, ORFS patch 0255).
SCOPE_ARMS = {
    "ctl": {},
    "pe": PARALLEL_EVAL_HIGH,
    "pe_r2r": PARALLEL_EVAL_HIGH | {"SETUP_REPAIR_REG2REG_FIRST": "1"},
}

def scope_arms(key):
    """<top>_<v>_<arm>_grt for each of SCOPE_ARMS, for one ORFS design.

    Every arm, the control included, runs report_groups.tcl as its
    POST_GLOBAL_ROUTE_TCL: the worst slack per path class at the end of
    global route.

    Args:
        key: the DESIGNS key, "<platform>/<design>".
    """
    d = DESIGNS[key]
    if d["blocks"]:
        fail(key + ": BLOCKS designs are not handled here")
    sources = {k: _orfs(v) for k, v in d["sources"].items()}
    if "POST_GLOBAL_ROUTE_TCL" in sources:
        fail(key + ": sets POST_GLOBAL_ROUTE_TCL, which the arms own")
    sources["POST_GLOBAL_ROUTE_TCL"] = [":report_groups.tcl"]
    arguments = dict(d["arguments"])

    # The control is the design as ORFS runs it: most designs already set
    # SETUP_REPAIR_PHASES=PARALLEL_EVAL (at its default effort, high), some
    # TNS_END_PERCENT=100 (the default). Anything else would make an arm
    # mean something other than its name.
    for k, ok in [
        ("SETUP_REPAIR_PHASES", "PARALLEL_EVAL"),
        ("TNS_END_PERCENT", "100"),
        ("SETUP_REPAIR_EFFORT", None),
        ("SETUP_REPAIR_REG2REG_FIRST", None),
    ]:
        if k in arguments and arguments[k] != ok:
            fail(key + ": sets " + k + "=" + arguments[k] + ", which the arms own")
    if arguments.get("SYNTH_HIERARCHICAL") == "1" and "SYNTH_NUM_PARTITIONS" not in arguments:
        arguments["SYNTH_NUM_PARTITIONS"] = "32"
    frontend = arguments.get("SYNTH_HDL_FRONTEND", "")
    arguments["SYNTH_HDL_FRONTEND"] = frontend

    # as orfs_design(): an include directory reaches synthesis as data
    includes = [
        "@orfs//" + x.strip().rstrip("/") + ":include"
        for x in arguments.get("VERILOG_INCLUDE_DIRS", "").replace("\t", " ").split(" ")
        if x.strip() and not x.strip().startswith("external/")
    ]
    if includes:
        # ORFS's paths are relative to its own root; from this package
        # they are found under the @orfs repository in the execroot.
        arguments["VERILOG_INCLUDE_DIRS"] = " ".join([
            "external/+orfs_repositories+orfs/" + x.strip()
            for x in arguments["VERILOG_INCLUDE_DIRS"].split(" ")
            if x.strip()
        ])
    arguments, user_arguments = split_user_variables(arguments)
    sources, user_sources = split_user_variables(sources)
    for arm, extra in SCOPE_ARMS.items():
        orfs_flow(
            name = d["name"],
            arguments = arguments | extra,
            last_stage = "grt",
            pdk = "@orfs//flow:" + d["platform"],
            sources = sources,
            user_arguments = user_arguments,
            user_sources = user_sources,
            stage_data = {"synth": includes} if includes else {},
            tags = ["manual"],
            variant = key.replace("/", "_").replace("-", "_") + "_" + arm,
            verilog_files = _orfs([f for f in d["verilog_files"] if "$(" not in f]),
            yosys_frontend_reason = None if frontend == "slang" else "measured as ORFS runs %s" % key,
        )
