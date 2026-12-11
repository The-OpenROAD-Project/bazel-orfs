#!/usr/bin/env python3
"""Run `bazelisk run ...` only when what it needs is cached.

    python3 cached_run.py --workspace W --groups G --target T -- run ARGS...

The MCP `open` tool starts a daemon through `bazelisk run`, which builds
whatever is not up to date first: on a flow stage whose results were
evicted from the remote cache, hours of flow nobody asked for, started
from a tool call that looked like it would only open a GUI. This builds
T's output groups G first with every action that would run stopped the
moment it starts (tools/cache_evidence/killer.py, as `//:export
--cached-only` does): a remote cache hit or an up-to-date local output
never starts a process, a miss dies at once. Only when all of it was
cached does it go on to `bazelisk run ARGS`, which then builds nothing.
Otherwise it says what to do instead and exits 3; `gui` shows the end of
the log, where that is.

Standard library only, Python 3.6 syntax: the MCP server's host python3
runs it.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "cache_evidence"))
from killer import Killer  # noqa: E402

NOT_CACHED = 3


def refusal(target, groups, killed):
    why = (
        "%s is not all cached here: the actions Bazel reports above as"
        " failed were stopped the moment they started, and nothing ran." % target
        if killed
        else "bazelisk build of %s failed before anything ran; see above." % target
    )
    instead = (
        "Instead: `open` with `odb` set to a copy of the stage's ODB, its .sdc"
        " beside it, loads it on the stage's environment without building any"
        " stage (bazelisk run @bazel-orfs//:dirty -- gui <stage target>"
        " <file.odb> from a shell); or `open` with build=true to build what is"
        " missing first, hours for a flow stage; /cache-miss says what missed."
        if groups == "default"
        else "The stage's environment (the tools, the platform, the config) is"
        " not cached: `open` with build=true builds it; no flow stage is"
        " among it."
    )
    return "odb-debug: not started. %s\n%s\n" % (why, instead)


def main(argv, bazelisk="bazelisk"):
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--groups", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--bazelisk", default=bazelisk)
    parser.add_argument("run", nargs=argparse.REMAINDER)
    a = parser.parse_args(argv[1:])
    run = a.run[1:] if a.run[:1] == ["--"] else a.run
    output_base = subprocess.check_output(
        [a.bazelisk, "info", "output_base"], cwd=a.workspace
    )
    killer = Killer(output_base.decode().strip())
    killer.start()
    try:
        rc = subprocess.call(
            [
                a.bazelisk,
                "build",
                "--keep_going",
                "--spawn_strategy=sandboxed",
                "--output_groups=" + a.groups,
                a.target,
            ],
            cwd=a.workspace,
        )
    finally:
        killer.stop()
    sys.stdout.flush()
    if rc != 0 or killer.killed:
        sys.stdout.write(refusal(a.target, a.groups, bool(killer.killed)))
        sys.stdout.flush()
        return NOT_CACHED
    os.chdir(a.workspace)
    os.execvp(a.bazelisk, [a.bazelisk] + run)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
