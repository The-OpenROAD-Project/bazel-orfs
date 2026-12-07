#!/usr/bin/env python3
"""Mock OpenROAD binary — estimation engine for ORFS flows.

Replaces real OpenROAD with a seconds-fast linter that:
- Executes ORFS TCL scripts via a minimal TCL interpreter
- Creates all expected output files (ODB, SDC, LEF, LIB, logs, reports)
- Estimates design complexity, stage runtimes, and suggests parameters
"""

import os
import sys
import traceback


def setup_module_path():
    """Add the directory containing our modules to sys.path."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    # Runfiles: tcl_interpreter.py is a sibling in the same package,
    # but may be in the runfiles tree under mock-openroad+/src/bin/.
    for runfiles_base in [
        os.path.join(
            script_dir, "openroad.runfiles", "_main", "mock", "openroad", "src", "bin"
        ),
    ]:
        if os.path.isfile(os.path.join(runfiles_base, "tcl_interpreter.py")):
            if runfiles_base not in sys.path:
                sys.path.insert(0, runfiles_base)
            return


def _create_fallback_outputs(state):
    """Create expected output files when TCL execution fails.

    Scans RESULTS_DIR for what's expected based on env vars.
    """
    results = state.results_dir
    if not results or results == ".":
        return
    os.makedirs(results, exist_ok=True)
    # The make wrapper copies the last substep ODB.
    # Create any ODB that doesn't exist yet.
    design = state.design_name or "mock"
    for pattern in [
        "1_synth.odb",
        "2_1_floorplan.odb",
        "2_2_floorplan_macro.odb",
        "2_3_floorplan_tapcell.odb",
        "2_4_floorplan_pdn.odb",
        "3_1_place_gp_skip_io.odb",
        "3_2_place_iop.odb",
        "3_3_place_gp.odb",
        "3_4_place_resized.odb",
        "3_5_place_dp.odb",
        "4_1_cts.odb",
        "5_1_grt.odb",
        "5_2_route.odb",
        "5_3_fillcell.odb",
        "6_1_merge.odb",
    ]:
        path = os.path.join(results, pattern)
        if not os.path.exists(path):
            with open(path, "w") as f:
                f.write("lint-odb-v1\n")
    # SDC files
    for sdc in [
        "2_1_floorplan.sdc",
        "2_floorplan.sdc",
        "3_place.sdc",
        "4_cts.sdc",
        "5_1_grt.sdc",
        "5_route.sdc",
        "6_final.sdc",
    ]:
        path = os.path.join(results, sdc)
        if not os.path.exists(path):
            with open(path, "w") as f:
                f.write("# Mock SDC\n")
    # Abstract outputs
    lef = os.path.join(results, f"{design}.lef")
    lib = os.path.join(results, f"{design}_typ.lib")
    if not os.path.exists(lef):
        with open(lef, "w") as f:
            f.write(
                f"VERSION 5.8 ;\nMACRO {design}\n"
                f"  CLASS BLOCK ;\n  SIZE 10.0 BY 10.0 ;\n"
                f"END {design}\nEND LIBRARY\n"
            )
    if not os.path.exists(lib):
        import openroad_commands

        rtlil_path = os.path.join(results, "1_1_yosys_canonicalize.rtlil")
        ports = openroad_commands.parse_ports_from_rtlil(rtlil_path, design)
        pin_lines = ""
        for port in sorted(ports):
            pin_lines += f"    pin ({port}) {{ direction: inout ; }}\n"
        with open(lib, "w") as f:
            f.write(
                f"library ({design}_typ) {{\n"
                f"  cell ({design}) {{\n    area : 1.0 ;\n"
                f"{pin_lines}  }}\n}}\n"
            )


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    # Handle simple flags
    for arg in argv:
        if arg in ("-version", "--version"):
            print("OpenROAD v0.0.0-mock (estimation engine)")
            return 0
        if arg in ("-help", "--help"):
            print("mock-openroad: estimation engine for ORFS flows")
            print("Usage: openroad [-version] [-exit] [script.tcl ...]")
            return 0

    setup_module_path()
    from tcl_interpreter import TclError, TclInterpreter
    import openroad_commands

    interp = TclInterpreter()
    openroad_commands.register_all(interp)
    openroad_commands.reset_state()

    # Load design name from environment
    state = openroad_commands.get_state()
    state.design_name = os.environ.get("DESIGN_NAME", "")
    state.platform = os.environ.get("PLATFORM", "")

    # Ensure output directories exist
    for d in [state.results_dir, state.log_dir, state.reports_dir, state.objects_dir]:
        if d and d != ".":
            os.makedirs(d, exist_ok=True)

    # Parse arguments
    scripts = []
    metrics_path = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-exit", "-no_init", "-no_splash", "-gui"):
            pass
        elif arg == "-metrics":
            i += 1
            if i < len(argv):
                metrics_path = argv[i]
        elif arg in ("-threads", "-log"):
            i += 1  # skip value
        elif arg.startswith("-"):
            pass  # ignore unknown flags
        elif os.path.isfile(arg) or arg.endswith(".tcl"):
            scripts.append(arg)
        i += 1

    # Execute scripts
    for script_path in scripts:
        if not os.path.isfile(script_path):
            print(
                f"mock-openroad: warning: script not found: {script_path}",
                file=sys.stderr,
            )
            continue
        try:
            interp.eval_file(script_path)
        except SystemExit as e:
            # TCL `exit`: real TCL semantics. A clean `exit` stops the
            # scripts but still writes the -metrics file below; a nonzero
            # exit fails the action.
            code = e.code or 0
            if code:
                print(
                    f"mock-openroad: {script_path} exited with code {code}",
                    file=sys.stderr,
                )
                return code
            break
        except Exception as e:
            print(f"mock-openroad: error in {script_path}: {e}", file=sys.stderr)
            if not isinstance(e, TclError):
                # Not a Tcl error: a bug in this mock. Show where.
                traceback.print_exc()
            # Tolerance for UNIMPLEMENTED commands lives in the
            # interpreter (unknown commands return ""), so an exception
            # here means the script genuinely broke. Fail the action —
            # the silent alternative once shipped a fabricated 10x10
            # abstract for every mock LEF. The old fabricate-and-succeed
            # behavior remains available as an explicit escape hatch.
            if os.environ.get("MOCK_OPENROAD_TOLERATE_TCL_ERRORS") == "1":
                _create_fallback_outputs(state)
            else:
                return 1

    # Write metrics JSON if requested (real OpenROAD writes metrics here;
    # genMetrics.py later reads these files).
    if metrics_path:
        os.makedirs(os.path.dirname(metrics_path), exist_ok=True)
        with open(metrics_path, "w") as f:
            f.write("{}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
