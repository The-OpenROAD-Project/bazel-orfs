# Tool configuration

bazel-orfs builds all EDA tools from source by default. This works on all
platforms and requires only Bazelisk — no Docker, no system packages.
This page covers the knobs; [openroad.md](openroad.md) covers the
from-source OpenROAD build in depth.


The GDS merge runs on the klayout Python module in the flow's Python. A
klayout binary is only for ORFS's Ruby DRC/LVS decks and the layout
viewer, and defaults to the one on `PATH`.

#### Build OpenROAD from source (default)

Add OpenROAD, ORFS and the slang frontend to your `MODULE.bazel`, with the
toolchain, overrides and `.bazelrc` lines in
[openroad.md](openroad.md#root-modulebazel-requirements). Start from the
commits bazel-orfs pins; `bazelisk run @bazel-orfs//:bump` keeps them
current after that.

First build takes 30-60 minutes; subsequent builds are incremental.
See [docs/openroad.md](openroad.md) for details and gotchas, and
[docs/debugging.md](debugging.md) for debugging tips (synthesis, bumps,
from-source toolchain, overrides, host platform).

#### Use locally installed tools

To use OpenROAD, yosys, or klayout from your system PATH:

```starlark
orfs.default(
    openroad = "@bazel-orfs//:openroad",  # uses `openroad` from PATH
)
```

The `@bazel-orfs//:openroad` and `@bazel-orfs//:klayout` targets are thin
wrappers that `exec` the corresponding binary from PATH.

#### Configure klayout

The klayout binary defaults to `@bazel-orfs//:klayout`, which runs
`klayout` from the action's `PATH`; `--incompatible_strict_action_env`
sets that to `/bin:/usr/bin:/usr/local/bin`. For an install elsewhere,
or a pinned klayout, point the flag at a label of your own for one build,
without touching `MODULE.bazel` (handy when hacking on bazel-orfs
itself), on the command line or in `user.bazelrc`:

```
build --@bazel-orfs//:klayout_tool=@my_klayout//:klayout
```

To make it the default, override it globally in `MODULE.bazel`:

```starlark
orfs.default(
    klayout = "@my_klayout//:klayout",
)
```

#### Per-target overrides

Any tool can be overridden on individual targets:

```starlark
orfs_flow(
    name = "my_design",
    openroad = "@openroad//:openroad",
    klayout = "@my_klayout//:klayout",
    verilog_files = ["my_design.v"],
)
```
