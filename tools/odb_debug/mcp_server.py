#!/usr/bin/env python3
"""MCP server over an odb-debug daemon (OpenROAD's web viewer on a
loaded design, see daemon.tcl).

Model Context Protocol, JSON-RPC 2.0 over stdio, one message per line.
Each tool is a thin wrapper over a daemon proc (daemon.tcl) through the
client in odbdebug.py, so an agent can ask a placed or routed design
questions -- which macros are where, is this instance inside a macro, what
does check_placement say, what is the worst path -- against a design that
stays loaded between questions.

Standard library only, Python 3.6 syntax: the agent host launches it with
whatever `python3` it has. Register it once (`.mcp.json` in the workspace
root does this for Claude Code):

    {"mcpServers": {"odb-debug": {
        "command": "python3",
        "args": ["tools/odb_debug/mcp_server.py"],
        "env": {"ODB_DEBUG_DIR": "tmp/odb-debug"}}}}

The server holds no state: every call reads daemon.json under
ODB_DEBUG_DIR and connects, so the daemon can be restarted on another ODB
without restarting the agent. Its code is the one exception: Python keeps
what it loaded at start, so a server that outlives an edit or a checkout of
its own files refuses every call until it is restarted (stale_code()).
"""

import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import odbdebug  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"


def code_fingerprint():
    """{path: sha256} of the files this server's code was loaded from;
    a missing file hashes to None."""
    out = {}
    for path in (__file__, odbdebug.__file__, odbdebug.webclient.__file__):
        path = os.path.abspath(path)
        try:
            with open(path, "rb") as f:
                out[path] = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            out[path] = None
    return out


# What this process runs. A daemon launched later runs the files on disk;
# when they have moved on, the two can disagree on the protocol, as a
# server started before web_server -token did: it sent no token and every
# call came back 401.
LOADED = code_fingerprint()


def stale_code():
    """Basenames of this server's files that changed on disk since it
    loaded them."""
    now = code_fingerprint()
    return sorted(os.path.basename(p) for p, h in LOADED.items() if now.get(p) != h)


# A reply is read into the agent's context. One report_checks or a tcl
# loop over a million instances would flood it, so a reply longer than
# this keeps its head and tail and says what was dropped.
MAX_TEXT = 16000

# name -> (description, {property: (type, description)}, required, handler)
TOOLS = []


def tool(name, description, params=None, required=()):
    def wrap(fn):
        TOOLS.append((name, description, params or {}, tuple(required), fn))
        return fn

    return wrap


@tool(
    "open",
    "Start the daemon in the background and return at once, in a session of its own that outlives this one; it stays, overnight included, until the machine needs its memory. Poll `gui` for the link. Without `odb`: the stage's own ODB, `bazelisk run <target> -- gui_<stage>` (or `bazelisk run` of an odb_debug() target), but only when the stage is cached: anything that would build is stopped the moment it starts and `gui` says so (build=true builds it, hours for a flow stage). With `odb`: that ODB file (a kept copy, another machine's), its .sdc beside it under the same ORFS name (5_1_grt.odb, 5_1_grt.sdc), on the stage's environment (config, platform, liberty, OpenROAD) through `bazelisk run @bazel-orfs//:dirty -- gui <target> <odb>`: no stage is built, not even the target's own. Use it when the stage's results are not cached.",
    {
        "target": (
            "string",
            "Bazel label of a flow stage, e.g. //my:cpu_final, or of an odb_debug() target (not with odb)",
        ),
        "arguments": (
            "array",
            'Make variables for the daemon, e.g. ["GUI_TIMING=0"]; default none',
        ),
        "odb": (
            "string",
            "An ODB file to serve on the target stage's environment instead of the stage's own; relative to workspace. Keep ORFS's file name and put the .sdc beside it (or pass GUI_TIMING=0)",
        ),
        "workspace": (
            "string",
            "The checkout bazelisk runs in, e.g. the caller's git worktree; default this server's working directory",
        ),
        "build": (
            "boolean",
            "Build whatever is not cached first (a flow stage: hours); default false, which starts nothing that is not cached",
        ),
    },
    ["target"],
)
def _open(d, a):
    return odbdebug.launch(
        a["target"],
        os.path.dirname(d.path),
        a.get("arguments") or (),
        workspace=a.get("workspace"),
        odb=a.get("odb"),
        build=bool(a.get("build", False)),
    )


@tool(
    "gui",
    "Whether the daemon is loading, ready or stopped; when ready, the GUI link (gui_url, with its token) and how to open it; while loading or after a failed or refused launch (a stage that is not cached), the end of the launch log, which says what to do instead.",
)
def _gui(d, a):
    state = odbdebug.gui_state(os.path.dirname(d.path))
    if state["state"] == "ready":
        state["how"] = odbdebug.GUI_HOW
    return state


@tool(
    "status",
    "Design, ODB, workspace commit, whether timing is loaded, instance/net/row counts, die and core boxes in um.",
)
def _status(d, a):
    return d.status()


@tool(
    "macros",
    "Every macro instance: name, master, box [x0,y0,x1,y1] in um, orientation, placement status.",
)
def _macros(d, a):
    return d.macros()


@tool(
    "cell_info",
    "One instance: master, box in um, orientation, placement status, and the macro whose footprint its centre lies in, if any.",
    {"name": ("string", "Instance name (hierarchical, as in the netlist)")},
    ["name"],
)
def _cell(d, a):
    return d.cell_info(a["name"])


@tool(
    "net_info",
    "One net: driver pin, pin count, the box its pins span in um, and up to 64 pin names.",
    {"name": ("string", "Net name")},
    ["name"],
)
def _net(d, a):
    return d.net_info(a["name"])


@tool(
    "check_placement",
    "Placement legality: unplaced count, instances whose centre lies inside a macro, and the check_placement -verbose report.",
)
def _check(d, a):
    return d.check_placement()


@tool(
    "dump_geometry",
    "Write summary/rows/macros/blockages(/insts).txt to a directory for offline analysis with tools/odb_debug/geometry.py.",
    {
        "dir": (
            "string",
            "Output directory (created); relative paths resolve against the server's cwd",
        ),
        "insts": (
            "boolean",
            "Also write every non-macro instance (insts.txt); default true",
        ),
    },
    ["dir"],
)
def _dump(d, a):
    return d.dump_geometry(a["dir"], a.get("insts", True))


@tool(
    "wns",
    "Worst setup slack and its start/end points. Needs timing loaded (GUI_TIMING=1).",
)
def _wns(d, a):
    return d.wns()


@tool(
    "worst_paths",
    "The N worst setup paths: slack, startpoint, endpoint. Needs timing loaded.",
    {"count": ("integer", "How many paths; default 10")},
)
def _worst(d, a):
    return d.worst_paths(a.get("count", 10))


@tool(
    "check_setup",
    "check_setup -verbose, summarized: each warning (unclocked register pins, multiple clocks, unconstrained endpoints, loops, missing input/output delays, unconnected generated clocks) with its count, example pins and the instance prefixes they cluster in. Needs timing loaded.",
    {
        "examples": ("integer", "Example pins per warning; default 10"),
        "depth": ("integer", "Hierarchy levels in a prefix; default 3"),
        "top": ("integer", "Prefixes per warning, most common first; default 20"),
        "out": (
            "string",
            "File for every line of the verbose report, as the daemon sees paths; default none",
        ),
    },
)
def _check_setup(d, a):
    return d.check_setup(
        a.get("examples", 10), a.get("depth", 3), a.get("top", 20), a.get("out", "")
    )


ENDS = (
    "integer",
    "Scope: the cones of this many worst reg2reg endpoints; default 0, every endpoint. Limit it only when a very large design does not answer otherwise: skew needs the flops around the violations free to move",
)


SKEW_SECONDS = (
    "integer",
    "Cap on useful skew's balancing rounds, in seconds; default 900, 0 for no cap. Each round is a full timing update: on a design of millions of instances sixty rounds take hours. Capped, the answer is the best round so far and says capped",
)
TARGET = (
    "number",
    "A target period in the liberty's time unit: also count the reg2reg endpoints at or over it and their total excess, the mass a move has to shift. Use it when the SDC asks far less than the goal, so nearly every endpoint violates and TNS says nothing. Stays set for the measurements after it",
)


@tool(
    "period",
    "The stage's reg2reg period (clock period minus the worst reg2reg slack over every endpoint), its violating reg2reg endpoints and their TNS; with a target, the endpoints at or over it and their excess. The measure the headroom tools compare against. Needs timing loaded.",
    {"target": TARGET},
)
def _period(d, a):
    return d.period(a.get("target", 0))


@tool(
    "floor_wire",
    "Zero-wire bound: the reg2reg period with every wire's R and C near zero (clock wires too), at the clock arrivals as they are, then the stage's RC put back. What placement, buffering or reseating could win at today's arrivals; no floor, useful skew passes it (floor_wire_skew). Needs timing loaded.",
)
def _floor_wire(d, a):
    return d.floor_wire()


@tool(
    "floor_cycles",
    "One-flop-loop floor, wires as built: the worst path from a flop back to itself. Launch and capture are the same flop, so neither useful skew nor retiming can go below it; only the loop's own cells, wires or logic can. Exact by default, cheap by a bound: endpoints worst first, stopping below the worst loop found (visited, stop). ends>0 searches only the flops of the worst ends, a lower bound labelled in `scope`. `binds` says whether the floor sets the period (`period`); `buffers` and `through` give the worst loop's buffers and the worst path through them: a buffer carrying a path worse than the loop is a trade repair made, not a mistake. Needs timing loaded.",
    {"ends": ENDS},
)
def _floor_cycles(d, a):
    return d.floor_cycles(a.get("ends", 0))


@tool(
    "floor_wire_skew",
    "Zero wire, then useful skew on it, hold kept: what wire and skew together could give, the logic alone clocked at its best. floor_cycles_nowire bounds it. Needs timing loaded.",
    {"ends": ENDS},
)
def _floor_wire_skew(d, a):
    return d.floor_wire_skew(a.get("ends", 0))


@tool(
    "floor_cycles_nowire",
    "One-flop-loop floor at zero wire: each loop's logic alone. No skew, retiming or wire change passes it; only the loop's own cells (sizing, VT) or its logic. Exact by default, as floor_cycles. Needs timing loaded.",
    {"ends": ENDS},
)
def _floor_cycles_nowire(d, a):
    return d.floor_cycles_nowire(a.get("ends", 0))


@tool(
    "skew_headroom",
    "Useful skew in timing only: the reg2reg period if each flop of the worst paths got the clock arrival that balances its paths in and out, hold kept, then removed. Not a clock tree anyone built. Needs timing loaded.",
    {
        "ends": ENDS,
        "hold": ("boolean", "Keep hold slack >= 0; default true"),
        "seconds": SKEW_SECONDS,
    },
)
def _skew_headroom(d, a):
    return d.skew_headroom(a.get("ends", 0), a.get("hold", True), a.get("seconds", 900))


@tool(
    "floor_retime",
    "Retiming floor: useful skew with hold ignored, which no retiming can pass; the gap to the period is the most retiming could win, none means it has nothing to work with. top_moved names the instances whose flops would move: a retiming tool works inside one module. Needs timing loaded.",
    {"ends": ENDS},
)
def _floor_retime(d, a):
    return d.floor_retime(a.get("ends", 0))


@tool(
    "vt_headroom",
    "Threshold-voltage headroom: the reg2reg period with every data cell of the worst cones at the fastest VT the stage loaded, then put back. Reports which VTs the cones use (one VT loaded means nothing to swap to) and the design's leakage before, with the swap and after the undo. Needs timing loaded.",
    {"ends": ENDS},
)
def _vt_headroom(d, a):
    return d.vt_headroom(a.get("ends", 0))


@tool(
    "headroom",
    "All repair-headroom measurements on the loaded stage in one table: the period, the zero-wire, one-flop-loop and retiming floors, useful skew and VT, each with its gain in percent, and how each flow stage ended (setup WNS, TNS, violations from its metrics): a stage that met timing measures nothing. The stage alone: a block is its abstract; across blocks, use the stitched view (.claude/skills/repair-headroom). Minutes to hours on a large design. Needs timing loaded.",
    {"ends": ENDS, "target": TARGET, "seconds": SKEW_SECONDS},
)
def _headroom(d, a):
    return d.headroom(a.get("ends", 0), a.get("target", 0), a.get("seconds", 900))


@tool(
    "report",
    "Run an OpenROAD command and return what it printed: report_checks -path_delay max, report_design_area, report_wire_length ...",
    {"command": ("string", "The Tcl command line to run")},
    ["command"],
)
def _report(d, a):
    return d.report(a["command"])


@tool(
    "tcl",
    "Evaluate arbitrary Tcl in the OpenROAD session (odb API, sta, gpl/dpl/grt commands). Returns the result and captured stdout. The session has the trust model of an interactive openroad shell.",
    {"code": ("string", "Tcl code, evaluated at global scope")},
    ["code"],
)
def _tcl(d, a):
    result, out = d.tcl_verbose(a["code"])
    return {"result": result, "stdout": out}


@tool(
    "pin_access",
    "Why a pin has (or has no) access points: runs pin_access under detailed_route_debug -pa -pa_markers for that pin and returns the markers DRT logged for every rejected candidate, grouped by constraint (planar: frcLef58RectOnlyConstraint, frcLef58EolKeepOutConstraint ...; via: Short on M4, RECTONLY on M3 ...), boxes in DBU, and whether DRT-0073 was raised. pin_access runs over the whole design, so on a large one ask a whittled copy; the logger prints a message id at most 1000 times per process, see message_limit_hit.",
    {
        "pin": (
            "string",
            "inst:term, e.g. u_blk:din[0]; PIN:<port> for a top-level port",
        )
    },
    ["pin"],
)
def _pin_access(d, a):
    return d.pin_access(a["pin"])


@tool(
    "image",
    "Render the design headless to a PNG (save_image -web): an area in um, a width in pixels, display overrides. Returns the file's path; read it to look. "
    "An override key is a display option (stdcells, macros, routing, special_nets, pins, blockages, tracks_pref, detailed ...) or a display-control path, wildcards allowed, as `tcl` `gui::display_control_paths` lists them: "
    '"Instances/StdCells/*", "Nets/Clock", "Layers/*"; heat maps by their full names, "Heat Maps/Placement Density", "Heat Maps/Pin Density", "Heat Maps/Power Density", "Heat Maps/Estimated Congestion (RUDY)", "Heat Maps/Routing Congestion" (after global route). '
    'Cells under 5 px are not drawn unless "Misc/Detailed view" is on, so a whole large die shows none either way. '
    "To show one net or a path, highlight it first through `tcl` (select -type Net -name clk -highlight 0; gui::clear_highlights -1 after).",
    {
        "path": (
            "string",
            "Output PNG; relative paths resolve against the server's cwd",
        ),
        "area": ("array", "[x0, y0, x1, y1] in um; default the whole design"),
        "width": ("integer", "Image width in pixels; default 1024"),
        "options": (
            "object",
            'Display overrides, e.g. {"tracks_pref": true, "Heat Maps/Placement Density": true}',
        ),
    },
    ["path"],
)
def _image(d, a):
    return d.image(a["path"], a.get("area"), a.get("width", 1024), a.get("options"))


def tool_list():
    items = []
    for name, desc, params, required, _ in TOOLS:
        props = {}
        for p, (typ, pdesc) in params.items():
            props[p] = {"type": typ, "description": pdesc}
        schema = {"type": "object", "properties": props}
        if required:
            schema["required"] = list(required)
        items.append({"name": name, "description": desc, "inputSchema": schema})
    return items


def call_tool(name, arguments, odb_debug_dir=None):
    """Run one tool; returns an MCP tools/call result dict."""
    for tname, _, _, required, fn in TOOLS:
        if tname != name:
            continue
        stale = stale_code()
        if stale:
            return _error_result(
                "stale MCP server: %s changed on disk since this odb-debug"
                " server started, so it runs older code than a daemon launched"
                " now and its requests may be refused (a 401 handshake is the"
                " usual sign). The daemon is fine; restart this server (/mcp in"
                " Claude Code, reconnect odb-debug)." % ", ".join(stale)
            )
        missing = [r for r in required if r not in arguments]
        if missing:
            return _error_result("missing argument(s): %s" % ", ".join(missing))
        try:
            value = fn(odbdebug.Daemon(odb_debug_dir), arguments)
        except odbdebug.DaemonError as e:
            return _error_result(str(e))
        except Exception as e:  # noqa: BLE001
            # Anything else a tool raises is a tool error too: escaping
            # serve() would end the server, and every tool with it, for
            # the rest of the agent's session.
            return _error_result("%s: %s" % (type(e).__name__, e))
        text = value if isinstance(value, str) else json.dumps(value, indent=1)
        return {"content": [{"type": "text", "text": cap(text)}], "isError": False}
    return _error_result("unknown tool %r" % name)


def cap(text, limit=MAX_TEXT):
    """text, or its head and tail on line boundaries with a note between."""
    if len(text) <= limit:
        return text
    half = limit // 2
    head = text[:half]
    head = head[: head.rfind("\n") + 1] or head
    tail = text[-half:]
    tail = tail[tail.find("\n") + 1 :] or tail
    dropped = text[len(head) : len(text) - len(tail)]
    return (
        "%s\n[odb-debug: %d of %d characters (%d lines) dropped; narrow the"
        " query, or redirect it to a file (report_checks ... > file) and read"
        " the part you need]\n\n%s"
        % (head, len(dropped), len(text), dropped.count("\n"), tail)
    )


def _error_result(message):
    return {"content": [{"type": "text", "text": message}], "isError": True}


def handle(message, odb_debug_dir=None):
    """One JSON-RPC request -> response dict, or None for a notification."""
    method = message.get("method", "")
    msg_id = message.get("id")
    params = message.get("params") or {}
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "odb-debug", "version": "1"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_list()}
    elif method == "tools/call":
        result = call_tool(
            params.get("name", ""), params.get("arguments") or {}, odb_debug_dir
        )
    else:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": "method not found: %s" % method},
        }
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve(stdin, stdout, odb_debug_dir=None):
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            response = handle(message, odb_debug_dir)
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()


def main(argv):
    odb_debug_dir = argv[1] if len(argv) > 1 else None
    serve(sys.stdin, sys.stdout, odb_debug_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
