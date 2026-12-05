"""The repair-scope study on ORFS's own designs: collect, report and plot.

    python3 -I test/repair_noise/repair_scope.py collect   # from bazel outputs
    python3 -I test/repair_noise/repair_scope.py report    # PR body tables
    bazelisk run //test/repair_noise:repair_scope_plot     # the figure

Does the setup repair that moved XiangShan's KPI move ORFS's designs by
more than a placement seed change does? Arms, each to global route:

    ctl     the design as ORFS runs it (LEGACY repair unless its config.mk
            selects PARALLEL_EVAL; TNS_END_PERCENT 100)
    pe      arm A: SETUP_REPAIR_PHASES=PARALLEL_EVAL, SETUP_REPAIR_EFFORT=high
    pe_r2r  arm B: A + SETUP_REPAIR_REG2REG_FIRST=1 (ORFS patch 0255)

`collect` asks bazel where the outputs are (cquery, exact paths, no
globbing in output trees) and writes docs/studies/repair-scope/
results.json. `report` and `plot` read only that file and noise.json (the
retime study's noise floor: per design, the sigma of grt WNS over 17-28
seed draws on ORFS's QoR dashboard, in the platform's time unit); a
design or arm missing renders as "not yet measured".

The period is the reg2reg class's: the capturing clock's period minus the
worst register-to-register setup slack at the end of global route, from
report_groups.tcl's `repair_scope:` lines. Where a design has no reg2reg
path, the worst path of all is used, and the table says so.
"""

import json
import math
import os
import re
import subprocess
import sys

PANEL = [
    "asap7/gcd",
    "asap7/ibex",
    "asap7/ethmac",
    "asap7/swerv_wrapper",
    "asap7/mock-alu",
    "asap7/jpeg",
    "nangate45/black_parrot",
    "nangate45/ariane133",
    "nangate45/swerv_wrapper",
    "nangate45/tinyRocket",
    "nangate45/jpeg",
    "sky130hd/microwatt",
    "sky130hd/ibex",
    "sky130hd/riscv32i",
    "sky130hd/aes",
    "sky130hd/jpeg",
    "sky130hs/jpeg",
    "gf180/ibex",
    "gf180/jpeg",
    "asap7/aes-mbff",
    "asap7/jpeg_lvt",
    "ihp-sg13g2/aes",
    "ihp-sg13g2/jpeg",
    "nangate45/gcd",
    "nangate45/swerv",
    "nangate45/ariane136",
    "sky130hs/gcd",
    "gf180/aes",
]
ARMS = ["ctl", "pe", "pe_r2r"]
COMPARED = ["pe", "pe_r2r"]
# (name, arm, reference): the effects tested against the noise floor.
# r2r_only is B against A: the reg2reg-first ordering alone.
COMPARISONS = [
    ("pe", "pe", "ctl"),
    ("pe_r2r", "pe_r2r", "ctl"),
    ("r2r_only", "pe_r2r", "pe"),
]
LABELS = {
    "pe": "A: PARALLEL_EVAL, effort high",
    "pe_r2r": "B: A + reg2reg first at grt",
    "r2r_only": "B against A: reg2reg first alone",
}
STAGE_LOGS = {
    "floorplan": "2_1_floorplan.log",
    "cts": "4_1_cts.log",
    "grt": "5_1_grt.log",
}
HERE = os.path.dirname(os.path.abspath(__file__))
# under `bazelisk run` the script sits in runfiles; write to the checkout
ROOT = os.environ.get("BUILD_WORKSPACE_DIRECTORY") or os.path.dirname(
    os.path.dirname(HERE)
)
DOCS = os.path.join(ROOT, "docs", "studies", "repair-scope")
RESULTS = os.path.join(DOCS, "results.json")
NOISE = os.path.join(DOCS, "noise.json")
# The retime study's base arm at its pins (OpenROAD and ORFS of
# study/retime-12304), period at grt from ORFS's per-clock fmax: how far
# this study's control drifted from the one the noise floor was taken
# beside.
RETIME_BASE = os.path.join(DOCS, "retime_base.json")
# the QoR dashboard's name where ORFS's DESIGN_NICKNAME differs
DASH = {"nangate45/black_parrot": "nangate45/bp"}


def variant(key):
    return key.replace("/", "_").replace("-", "_")


def unit_ps(key):
    """The platform's SDC time unit in ps: asap7 is in ps, the rest in ns."""
    return 1.0 if key.startswith("asap7") else 1000.0


# ------------------------------------------------------------- log parsing

GROUP = re.compile(r"^repair_scope: (reg2reg|in2reg|reg2out|in2out|all) (.*)$")
REPAIR_CMD = re.compile(r"^repair_timing (.*)$")
ELAPSED = re.compile(r"Elapsed time: (?:(\d+):)?(\d+):(\d+(?:\.\d+)?)")
# The last row of a setup repair's progress table: Iter | Removed |
# Resized | Inserted | Cloned | Pin | Area | WNS | ... (the design's WNS
# under -path_group is the group's).
FINAL_ROW = re.compile(r"^final \|(?:[^|]*\|){6}\s*(-?[\d.]+)\s*\|")
THREADS = re.compile(r"\[INFO ORD-0030\] Using (\d+) thread")


def parse_groups(path):
    """report_groups.tcl's lines: {class: {"slack", "clock", "period"}}.

    A class without a constrained path maps to None. Values are in the
    SDC's time unit.
    """
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, errors="replace") as fh:
        for line in fh:
            m = GROUP.match(line.strip())
            if not m:
                continue
            f = m.group(2).split()
            if f == ["none"]:
                out[m.group(1)] = None
                continue
            out[m.group(1)] = {
                "slack": float(f[0]),
                "clock": None if f[1] == "-" else f[1],
                "period": None if f[2] == "-" else float(f[2]),
            }
    return out


def period_ps(groups, key):
    """(period in ps, class used): reg2reg where it has a path, else all."""
    for cls in ("reg2reg", "all"):
        g = groups.get(cls)
        if g and g.get("period") is not None:
            return (g["period"] - g["slack"]) * unit_ps(key), cls
    return None, None


def design_period_ps(metrics, stage="globalroute"):
    """clk_period - WNS of the design clock, from ORFS's per-clock fmax.

    As the retime study read it (two_pass.py there): the largest period
    over the real clocks, port paths included; a vclk is left out.
    """
    best = None
    prefix = stage + "__timing__fmax__clock:"
    for k, v in metrics.items():
        if not k.startswith(prefix) or k[len(prefix) :].startswith("vclk"):
            continue
        if not v:
            continue
        p = 1e12 / v
        best = p if best is None else max(best, p)
    return best


def elapsed_s(path):
    """The stage's own wall time from the log's last 'Elapsed time' line."""
    if not path or not os.path.exists(path):
        return None
    t = None
    with open(path, errors="replace") as fh:
        for line in fh:
            m = ELAPSED.search(line)
            if m:
                t = (
                    int(m.group(1) or 0) * 3600
                    + int(m.group(2)) * 60
                    + float(m.group(3))
                )
    return t


def took(path, what):
    """Seconds of ORFS 'Took N seconds: <what>' lines (under 5 s logs none)."""
    if not path or not os.path.exists(path):
        return None
    s = 0
    with open(path, errors="replace") as fh:
        for line in fh:
            m = re.match(r"Took (\d+) seconds: (\S+)", line)
            if m and m.group(2) == what:
                s += int(m.group(1))
    return s


def parse_repair(path):
    """What repair_timing was asked and said in one stage log.

    commands: each repair_timing command line, as log_cmd echoes it.
    policy: PARALLEL_EVAL when a setup repair passed -phases PARALLEL_EVAL,
    else LEGACY (None when the stage ran no setup repair). path_groups:
    the -path_group of each command that had one. stops: each line that
    says how a repair ended (STOPS). threads: ORD-0030.
    """
    out = {
        "commands": [],
        "path_groups": [],
        "stops": [],
        "threads": None,
        "group_final_wns": [],
    }
    pending = None  # the -path_group of the repair whose table is open
    if not path or not os.path.exists(path):
        return out
    with open(path, errors="replace") as fh:
        for line in fh:
            s = line.strip()
            m = REPAIR_CMD.match(s)
            if m:
                out["commands"].append(s)
                pg = re.search(r"-path_group (\S+)", s)
                if pg:
                    out["path_groups"].append(pg.group(1))
                pending = pg.group(1) if pg and "-hold" not in s.split() else None
                continue
            m = FINAL_ROW.match(s)
            if m and pending:
                out["group_final_wns"].append([pending, float(m.group(1))])
                pending = None
            m = THREADS.search(s)
            if m:
                out["threads"] = int(m.group(1))
            if s.startswith("[") and _is_stop(s):
                out["stops"].append(s)
    setup = [c for c in out["commands"] if "-hold" not in c.split()]
    setup = [c for c in setup if "-recover_power" not in c]
    if setup:
        out["policy"] = (
            "PARALLEL_EVAL" if any("PARALLEL_EVAL" in c for c in setup) else "LEGACY"
        )
    else:
        out["policy"] = None
    out["effort"] = sorted(
        set(m.group(1) for c in setup for m in [re.search(r"-effort (\S+)", c)] if m)
    )
    return out


# How a repair ended: RSZ-0062 "Unable to repair all setup violations",
# RSZ-0098 "No setup violations found", RSZ-0033 "No hold violations
# found". PARALLEL_EVAL prints no reason of its own beyond these.
STOPS = ("RSZ-0062", "RSZ-0098", "RSZ-0033")


def _is_stop(line):
    return any(s in line for s in STOPS)


def stop_summary(repair):
    """'gave up' if any setup repair of the stage ended on RSZ-0062."""
    stops = repair.get("stops") or []
    if not stops:
        return None
    return "gave up" if any("RSZ-0062" in s for s in stops) else "clean"


def first_error(logs):
    for path in logs:
        if not path or not os.path.exists(path):
            continue
        with open(path, errors="replace") as fh:
            for line in fh:
                if line.startswith("[ERROR ") or line.startswith("Error:"):
                    return line.strip()
    return None


def witness(arm, repair):
    """Did the arm's variables reach the stages? A list of complaints.

    pe and pe_r2r must run PARALLEL_EVAL at effort high in cts and grt;
    pe_r2r's grt must restrict setup repair to reg2reg first, ctl's and
    pe's must not restrict it at all.
    """
    bad = []
    for stage in ("cts", "grt"):
        r = repair.get(stage) or {}
        if arm in ("pe", "pe_r2r"):
            if r.get("policy") != "PARALLEL_EVAL":
                bad.append("%s: policy %s" % (stage, r.get("policy")))
            if r.get("effort") != ["high"]:
                bad.append("%s: effort %s" % (stage, r.get("effort")))
    groups = (repair.get("grt") or {}).get("path_groups") or []
    if arm == "pe_r2r":
        if not groups or groups[0] != "reg2reg":
            bad.append("grt: path groups %s, reg2reg not first" % groups)
    elif groups:
        bad.append("grt: path groups %s in an arm without reg2reg first" % groups)
    return bad


# ------------------------------------------------------------- statistics


def binom_tail(n, w):
    """P(at least w of n better) under a fair coin."""
    return sum(math.comb(n, k) for k in range(w, n + 1)) / 2.0**n


def verdicts(results):
    """Per comparison: z per design, Z = sum(z)/sqrt(n), sign test.

    z = (arm - reference) / sigma, sigma the design's seed noise. Negative
    is better (a shorter period). Both sides are single runs, so the
    difference has a spread of sqrt(2) sigma: Z_pair = Z / sqrt(2) is the
    conservative reading. A against ctl leaves out the designs whose
    control already runs PARALLEL_EVAL (A's repair is the control's
    there).
    """
    out = {}
    for name, arm, ref in COMPARISONS:
        rows = []
        for r in results:
            s = r.get("sigma_ps")
            c = r["arms"].get(ref, {}).get("period_ps")
            p = r["arms"].get(arm, {}).get("period_ps")
            if not s or c is None or p is None:
                continue
            if name == "pe" and r.get("ctl_policy") == "PARALLEL_EVAL":
                continue
            d = p - c
            rows.append((r["key"], d, d / s, 100.0 * d / c))
        if not rows:
            out[name] = None
            continue
        zs = [z for _, _, z, _ in rows]
        better = sum(1 for _, d, _, _ in rows if d < 0)
        worse = sum(1 for _, d, _, _ in rows if d > 0)
        pct = sorted(p for _, _, _, p in rows)
        Z = sum(zs) / math.sqrt(len(zs))
        out[name] = {
            "n": len(rows),
            "Z": Z,
            "Z_pair": Z / math.sqrt(2),
            "better": better,
            "worse": worse,
            "beyond_2sigma_better": sum(1 for z in zs if z < -2),
            "beyond_2sigma_worse": sum(1 for z in zs if z > 2),
            # the sign test counts the designs that moved; a tie says nothing
            "p_better": binom_tail(better + worse, better),
            "p_worse": binom_tail(better + worse, worse),
            "mean_pct": sum(pct) / len(pct),
            "median_pct": pct[len(pct) // 2],
            "min_pct": pct[0],
            "max_pct": pct[-1],
            "per_design": {
                key: {"delta_ps": d, "z": z, "pct": p} for key, d, z, p in rows
            },
        }
    return out


def runtime_floor(results, stage="grt"):
    """Wall time ratios of runs that did the same work.

    On a design whose control already runs PARALLEL_EVAL at its default
    effort, high, ctl and A run the same repair; where their reg2reg slack
    agrees to the last digit, their stage time ratio is pure machine
    noise. Returns the sorted ratios.
    """
    out = []
    for r in results:
        a = r["arms"]
        if r.get("ctl_policy") != "PARALLEL_EVAL" or "pe" not in a or "ctl" not in a:
            continue
        if a["pe"].get("groups") != a["ctl"].get("groups"):
            continue
        x, y = a["pe"].get(stage + "_s"), a["ctl"].get(stage + "_s")
        if x and y:
            out.append(x / y)
    return sorted(out)


def geomean(xs):
    xs = [x for x in xs if x]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def verdict_word(v):
    """Beyond the noise only when the conservative Z_pair says so and most
    designs agree; Z alone past 2 reads as a lean."""
    if v is None:
        return "not yet measured"
    for z, side, word in (
        (v["Z_pair"], "better", "better"),
        (-v["Z_pair"], "worse", "worse"),
    ):
        if z < -2 and v[side] > v["n"] / 2:
            return word + ", beyond the noise"
    if v["Z"] < -2:
        return "leans better (Z < -2, Z_pair > -2)"
    if v["Z"] > 2:
        return "leans worse (Z > 2, Z_pair < 2)"
    return "within the noise"


# ----------------------------------------------------------------- collect


def _bazel(args):
    return subprocess.run(
        ["bazelisk"] + args, capture_output=True, text=True, cwd=ROOT, check=True
    ).stdout.split()


def _cquery(targets, groups="logs,default"):
    out = _bazel(
        [
            "cquery",
            "--keep_going",
            "--output=files",
            "--output_groups=" + groups,
            "set(%s)" % " ".join(targets),
        ]
    )
    return [os.path.join(ROOT, f) for f in out]


def collect():
    noise = {}
    if os.path.exists(NOISE):
        for n in json.load(open(NOISE)):
            noise["%s/%s" % (n["platform"], n["design"])] = n
    retime_base = json.load(open(RETIME_BASE)) if os.path.exists(RETIME_BASE) else {}
    labels = _bazel(["query", "attr(name, '_ctl_grt$', //test/repair_noise:all)"])
    results = []
    for key in PANEL:
        v = variant(key)
        ctl = [l for l in labels if l.endswith("_%s_ctl_grt" % v)]
        if not ctl:
            continue
        top = ctl[0].split(":")[1][: -len("_%s_ctl_grt" % v)]
        pre = "//test/repair_noise:%s_%s_" % (top, v)
        targets = []
        for a in ARMS:
            targets += [
                pre + a + "_floorplan",
                pre + a + "_cts",
                pre + a + "_grt",
                pre + a + "_grt_report",
            ]
        files = _cquery(targets)
        row = {"key": key, "arms": {}}
        for a in ARMS:
            d = "/%s_%s/" % (v, a)
            logs = {
                os.path.basename(f): f for f in files if d in f and f.endswith(".log")
            }
            grt_log = logs.get(STAGE_LOGS["grt"])
            if not grt_log or not os.path.exists(grt_log):
                continue  # not run yet
            groups = parse_groups(grt_log)
            arm = {"groups": groups}
            rep = [
                f
                for f in files
                if f.endswith("_%s_%s_grt_report.json" % (v, a)) and os.path.exists(f)
            ]
            if rep:
                m = json.load(open(rep[0]))
                arm["metrics"] = {
                    k: x
                    for k, x in m.items()
                    if k.startswith("globalroute__timing__")
                    or k == "globalroute__design__instance__area__stdcell"
                }
            arm["period_ps"], arm["period_class"] = period_ps(groups, key)
            for stage, name in STAGE_LOGS.items():
                arm[stage + "_s"] = elapsed_s(logs.get(name))
            arm["repair"] = {
                s: parse_repair(logs.get(n)) for s, n in STAGE_LOGS.items()
            }
            arm["witness"] = witness(a, arm["repair"])
            if arm["period_ps"] is None:
                err = first_error([logs.get(n) for n in sorted(logs)])
                row.setdefault("failed", {})[a] = err or "no repair_scope lines"
            row["arms"][a] = arm
        if not row["arms"]:
            continue
        row["ctl_policy"] = (
            (row["arms"]["ctl"]["repair"].get("grt") or {}).get("policy")
            if "ctl" in row["arms"]
            else None
        )
        n = noise.get(DASH.get(key, key))
        row["sigma_ps"] = n["sigma_ps"] * unit_ps(key) if n else None
        row["retime_base_ps"] = retime_base.get(key)
        row["ctl_fmax_period_ps"] = design_period_ps(
            row["arms"].get("ctl", {}).get("metrics") or {}
        )
        results.append(row)
    os.makedirs(DOCS, exist_ok=True)
    with open(RESULTS, "w") as fh:
        json.dump({"designs": results}, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("wrote %d designs to %s" % (len(results), os.path.relpath(RESULTS, ROOT)))


# ------------------------------------------------------------------ report


def _f(x, fmt="{:,.0f}"):
    return "–" if x is None else fmt.format(x)


def _load():
    if not os.path.exists(RESULTS):
        raise SystemExit("run the campaign first, then `repair_scope.py collect`")
    return json.load(open(RESULTS))


def _ratio(a, b):
    return a / b if a and b else None


def render(data):
    results = data["designs"]
    byk = {r["key"]: r for r in results}
    v = verdicts(results)
    L = ["### Verdicts\n"]
    L.append(
        "| Effect | Designs | Z = Σz/√n | Z/√2 | Better / worse | Beyond 2σ better / worse | p (sign) better / worse | Mean / median Δ period | Range | Verdict |"
    )
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for name, _, _ in COMPARISONS:
        x = v[name]
        if x is None:
            L.append("| %s | | | | | | | | | not yet measured |" % LABELS[name])
            continue
        L.append(
            "| %s | %d | %+.2f | %+.2f | %d / %d | %d / %d | %.2f / %.2f | %+.2f%% / %+.2f%% | %+.1f%% … %+.1f%% | %s |"
            % (
                LABELS[name],
                x["n"],
                x["Z"],
                x["Z_pair"],
                x["better"],
                x["worse"],
                x["beyond_2sigma_better"],
                x["beyond_2sigma_worse"],
                x["p_better"],
                x["p_worse"],
                x["mean_pct"],
                x["median_pct"],
                x["min_pct"],
                x["max_pct"],
                verdict_word(x),
            )
        )
    L.append(
        "\nA is counted on the designs whose control runs LEGACY repair only;"
        " on the others A's repair is the control's. Z/√2: both sides are single"
        " runs.\n"
    )
    rf = runtime_floor(results)
    L.append("### Runtime\n")
    if rf:
        L.append(
            "Runtime noise: on the %d designs where ctl and A ran the same repair"
            " to the same slacks, A's grt wall time over ctl's ranged %.2f … %.2f"
            " (median %.2f). A grt ratio inside that range does not resolve.\n"
            % (len(rf), rf[0], rf[-1], rf[len(rf) // 2])
        )
    L.append(
        "| Effect | Designs | grt ×, geometric mean | grt × range | cts ×, geometric mean |"
    )
    L.append("|---|---:|---:|---:|---:|")
    for name, arm, ref in COMPARISONS:
        g, c = [], []
        for r in results:
            a = r["arms"]
            if name == "pe" and r.get("ctl_policy") == "PARALLEL_EVAL":
                continue
            if arm in a and ref in a:
                g.append(_ratio(a[arm].get("grt_s"), a[ref].get("grt_s")))
                c.append(_ratio(a[arm].get("cts_s"), a[ref].get("cts_s")))
        g = sorted(x for x in g if x)
        if not g:
            continue
        L.append(
            "| %s | %d | %.2f | %.2f … %.2f | %s |"
            % (LABELS[name], len(g), geomean(g), g[0], g[-1], _f(geomean(c), "{:.2f}"))
        )
    L.append("")

    L.append("### Period at grt per design\n")
    L.append(
        "Period = capturing clock period − worst reg2reg setup slack at the end of"
        " global route, ps. Δ against ctl, with z = Δ/σ; bold where |z| > 2."
        " grt ×: the arm's global route wall time over ctl's.\n"
    )
    L.append(
        "| Design | ctl repair | σ (ps) | ctl (ps) | A Δ (z) | B Δ (z) | grt ctl (s) | grt × A | grt × B | cts × A | cts × B |"
    )
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in PANEL:
        r = byk.get(key)
        if not r or r["arms"].get("ctl", {}).get("period_ps") is None:
            L.append("| %s | not yet measured | | | | | | | | | |" % key)
            continue
        a = r["arms"]
        cells = []
        for arm in COMPARED:
            p = a.get(arm, {}).get("period_ps")
            if p is None:
                cells.append("failed" if arm in r.get("failed", {}) else "–")
                continue
            d = p - a["ctl"]["period_ps"]
            z = d / r["sigma_ps"] if r.get("sigma_ps") else None
            s = "%+.0f (%s)" % (d, _f(z, "{:+.1f}"))
            if arm == "pe" and r.get("ctl_policy") == "PARALLEL_EVAL":
                s += " =ctl"
            cells.append("**%s**" % s if z is not None and abs(z) > 2 else s)
        cls = a["ctl"].get("period_class")
        L.append(
            "| %s%s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
            % (
                key,
                "" if cls == "reg2reg" else " (all paths)",
                r.get("ctl_policy") or "–",
                _f(r.get("sigma_ps"), "{:,.1f}"),
                _f(a["ctl"]["period_ps"]),
                cells[0],
                cells[1],
                _f(a["ctl"].get("grt_s")),
                _f(
                    _ratio(a.get("pe", {}).get("grt_s"), a["ctl"].get("grt_s")),
                    "{:.2f}",
                ),
                _f(
                    _ratio(a.get("pe_r2r", {}).get("grt_s"), a["ctl"].get("grt_s")),
                    "{:.2f}",
                ),
                _f(
                    _ratio(a.get("pe", {}).get("cts_s"), a["ctl"].get("cts_s")),
                    "{:.2f}",
                ),
                _f(
                    _ratio(a.get("pe_r2r", {}).get("cts_s"), a["ctl"].get("cts_s")),
                    "{:.2f}",
                ),
            )
        )
    L.append("\n### What the passes after reg2reg's did to reg2reg (B)\n")
    L.append(
        "B's grt repairs one path group at a time. reg2reg WNS at the end of"
        " reg2reg's own pass, against reg2reg WNS at the end of global route,"
        " after the gated_clock, in2reg, reg2out and in2out passes, hold repair"
        " and the OPT_POST_GRT_WNS passes; and against A's final reg2reg WNS."
        " ps, negative is worse.\n"
    )
    L.append("| Design | After reg2reg's pass | Final | Lost after | A final |")
    L.append("|---|---:|---:|---:|---:|")
    for key in PANEL:
        r = byk.get(key)
        if not r:
            continue
        b = r["arms"].get("pe_r2r") or {}
        gfw = ((b.get("repair") or {}).get("grt") or {}).get("group_final_wns") or []
        own = next((w for g, w in gfw if g == "reg2reg"), None)
        fin = ((b.get("groups") or {}).get("reg2reg") or {}).get("slack")
        a_fin = (
            ((r["arms"].get("pe") or {}).get("groups") or {}).get("reg2reg") or {}
        ).get("slack")
        u = unit_ps(key)
        own, fin = (None if own is None else own * u), (
            None if fin is None else fin * u
        )
        a_fin = None if a_fin is None else a_fin * u
        L.append(
            "| %s | %s | %s | %s | %s |"
            % (
                key,
                _f(own, "{:+,.1f}"),
                _f(fin, "{:+,.1f}"),
                _f(
                    fin - own if own is not None and fin is not None else None,
                    "{:+,.1f}",
                ),
                _f(a_fin, "{:+,.1f}"),
            )
        )

    L.append("\n### The control at these pins against the retime study's\n")
    L.append(
        "Both read as the retime study did: ORFS's per-clock fmax at grt, port"
        " paths included. Drift in noise σ; the noise floor was measured on"
        " ORFS's CI, the retime base on that study's pins.\n"
    )
    L.append("| Design | retime base (ps) | ctl here (ps) | Drift (ps) | Drift (σ) |")
    L.append("|---|---:|---:|---:|---:|")
    for key in PANEL:
        r = byk.get(key)
        if not r:
            continue
        b, c = r.get("retime_base_ps"), r.get("ctl_fmax_period_ps")
        d = c - b if b and c else None
        L.append(
            "| %s | %s | %s | %s | %s |"
            % (
                key,
                _f(b),
                _f(c),
                _f(d, "{:+,.0f}"),
                _f(
                    d / r["sigma_ps"] if d is not None and r.get("sigma_ps") else None,
                    "{:+.1f}",
                ),
            )
        )
    L.append("")
    for key in PANEL:
        r = byk.get(key) or {}
        for a, err in sorted((r.get("failed") or {}).items()):
            L.append("- %s, %s failed: `%s`" % (key, a, err))
        for a, arm in sorted((r.get("arms") or {}).items()):
            for w in arm.get("witness") or []:
                L.append(
                    "- %s, %s: variables did not reach the stage: %s" % (key, a, w)
                )
    return "\n".join(L) + "\n"


def report():
    sys.stdout.write(render(_load()))


def csv_rows(data):
    """The raw samples, one row per (design, arm), for the PR's CSV comment."""
    head = [
        "design",
        "arm",
        "ctl_repair",
        "sigma_ps",
        "period_ps",
        "period_class",
        "reg2reg_slack",
        "in2reg_slack",
        "reg2out_slack",
        "in2out_slack",
        "clock_period",
        "floorplan_s",
        "cts_s",
        "grt_s",
        "grt_threads",
        "grt_stop",
    ]
    rows = [",".join(head)]
    for r in data["designs"]:
        for a in ARMS:
            arm = r["arms"].get(a)
            if not arm:
                continue
            g = arm.get("groups") or {}

            def sl(c):
                return "" if not g.get(c) else "%g" % g[c]["slack"]

            per = (g.get("reg2reg") or g.get("all") or {}).get("period")
            vals = [
                r["key"],
                a,
                r.get("ctl_policy") or "",
                "" if r.get("sigma_ps") is None else "%.2f" % r["sigma_ps"],
                "" if arm.get("period_ps") is None else "%.2f" % arm["period_ps"],
                arm.get("period_class") or "",
                sl("reg2reg"),
                sl("in2reg"),
                sl("reg2out"),
                sl("in2out"),
                "" if per is None else "%g" % per,
                _f(arm.get("floorplan_s"), "{:.0f}").replace("–", ""),
                _f(arm.get("cts_s"), "{:.0f}").replace("–", ""),
                _f(arm.get("grt_s"), "{:.0f}").replace("–", ""),
                str(((arm.get("repair") or {}).get("grt") or {}).get("threads") or ""),
                stop_summary((arm.get("repair") or {}).get("grt") or {}) or "",
            ]
            rows.append(",".join(vals))
    return "\n".join(rows) + "\n"


# -------------------------------------------------------------------- plot

INK, INK2, GRID, BAND = "#191919", "#666666", "#bdbdbd", "#e8e8e8"
S1, S2 = "#257de0", "#f47230"


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)


def plot():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = _load()
    v = verdicts(data["designs"])
    arms = [a for a in COMPARED if v.get(a)]
    if not arms:
        raise SystemExit("nothing measured yet")
    keys = sorted(
        {k for a in arms for k in v[a]["per_design"]},
        key=lambda k: (k.split("/")[0], k),
    )
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(keys) + 1.8), dpi=150)
    ax.axvspan(-2, 2, color=BAND, zorder=0, lw=0)
    ax.axvline(0, color=GRID, lw=1, zorder=1)
    allz = [0.0]
    for arm, color, off in (("pe", S1, 0.15), ("pe_r2r", S2, -0.15)):
        if arm not in arms:
            continue
        pd = v[arm]["per_design"]
        ys = [len(keys) - 1 - i + off for i, k in enumerate(keys) if k in pd]
        zs = [pd[k]["z"] for k in keys if k in pd]
        allz += zs
        ax.scatter(
            zs,
            ys,
            s=40,
            color=color,
            edgecolors="white",
            linewidths=1.2,
            zorder=3,
            label="%s   Z = %+.2f, n = %d" % (LABELS[arm], v[arm]["Z"], v[arm]["n"]),
        )
    lim = max(4.0, max(abs(z) for z in allz) + 0.8)
    ax.set_xlim(-lim, lim)
    ax.set_yticks(range(len(keys)))
    ax.set_yticklabels(list(reversed(keys)), fontsize=8, color=INK)
    ax.set_ylim(-0.7, len(keys) - 0.3)
    ax.set_xlabel(
        "period change at global route against ORFS as it runs, in seed σ"
        "   (left: faster, right: slower)",
        fontsize=9,
        color=INK2,
    )
    _style(ax)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.09), fontsize=8, frameon=False)
    ax.set_title(
        "XiangShan's setup repair on ORFS designs, against the seed noise floor",
        fontsize=11,
        color=INK,
        loc="left",
        pad=10,
    )
    ax.text(
        0,
        len(keys) - 0.45,
        "|z| < 2",
        ha="center",
        va="bottom",
        fontsize=8,
        color=INK2,
    )
    fig.tight_layout()
    os.makedirs(DOCS, exist_ok=True)
    out = os.path.join(DOCS, "period_z.png")
    fig.savefig(out, bbox_inches="tight")
    print("wrote", os.path.relpath(out, ROOT))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "report"
    if cmd == "collect":
        collect()
    elif cmd == "report":
        report()
    elif cmd == "csv":
        sys.stdout.write(csv_rows(_load()))
    elif cmd == "plot":
        plot()
    else:
        raise SystemExit("usage: repair_scope.py collect|report|csv|plot")


if __name__ == "__main__":
    main(sys.argv)
