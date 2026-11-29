# KLayout Integration

GDS generation is separated from the main flow (`orfs_flow`) into the
standalone `orfs_gds` rule, so designs can complete synthesis through
final reporting without building a GDS.

The GDS merge runs ORFS's `def2stream.py` on the klayout Python module
(ORFS #4757), under the flow's hermetic Python (`PYTHON_EXE`,
`//pythonwrapper:python3`), which carries the `klayout` wheel. It needs
no klayout binary.

The klayout binary (`KLAYOUT_CMD`) is used only by ORFS's Ruby DRC/LVS
decks and the layout viewer. By default it is a mock, materialized by the
`orfs_repositories` extension; override it via `orfs.default()` or
per-target on `orfs_gds`.

## Configuration

KLayout is configured through the `orfs_repositories` module extension in your
`MODULE.bazel`:

```starlark
orfs = use_extension("@bazel-orfs//:extension.bzl", "orfs_repositories")
orfs.default(
    # Override klayout globally; otherwise the mock is used.
    # klayout = "@my_klayout//:klayout",
)
```

To use a locally installed klayout from your system PATH instead:

```starlark
orfs.default(
    klayout = "@bazel-orfs//:klayout",
)
```

Note: the `@bazel-orfs//:klayout` wrapper executes whichever `klayout`
binary is found on the system `PATH`. For hermetic builds, pin a real
klayout via `http_archive`.

## GDS Generation

Every `orfs_flow()` that runs to `final` also creates `<name>_gds`
(`<name>_<variant>_gds` with a variant), which runs the ORFS `do-gds`
make target over the final stage:

```sh
bazelisk build //my/pkg:my_design_gds
# bazel-bin/my/pkg/results/<pdk>/my_design/base/6_final.gds
```

That GDS is real whichever klayout binary is configured. It is only
written when the target is built; `//examples:mac_gds_test` reads one
back. `orfs_flow(gds = False)` leaves the target out, and
`orfs_flow(klayout = ...)` overrides the klayout for this flow's GDS.

For a final stage declared elsewhere, such as a design in another package,
instantiate the `orfs_gds` rule yourself:

```starlark
load("@bazel-orfs//:openroad.bzl", "orfs_gds")

orfs_gds(
    name = "my_design_gds",
    src = "//other/pkg:my_design_final",
)
```

The `klayout` attribute can be overridden per-target. When not set, it
defaults to the global klayout configured in `orfs.default()`:

```starlark
orfs_gds(
    name = "my_design_gds",
    src = ":my_design_final",
    klayout = "@mock-klayout//src/bin:klayout",
)
```

## Assembling Macros with `orfs_macro`

Use `orfs_macro` to assemble `.lef`, `.lib`, and optionally `.gds` files
from different sources into a single macro target. GDS is optional:

```starlark
load("@bazel-orfs//:openroad.bzl", "orfs_gds", "orfs_macro")

# Without GDS (klayout not required)
orfs_macro(
    name = "my_macro",
    lef = ":my_design_generate_abstract",
    lib = ":my_design_generate_abstract",
    module_top = "my_design",
)

# With GDS
orfs_macro(
    name = "my_macro_with_gds",
    gds = ":my_design_gds",
    lef = ":my_design_generate_abstract",
    lib = ":my_design_generate_abstract",
    module_top = "my_design",
)
```

## Mock KLayout for Testing

For CI and development, a mock klayout binary is provided that generates
dummy GDS files without requiring a real klayout installation. The mock
is created as `@mock_klayout` by the `orfs_repositories` extension — no
`bazel_dep` is needed in the consumer.

The mock klayout handles `-v` (version query), `-rd out=<path>`, and
`-rd out_file=<path>` arguments, creating minimal dummy GDS files at
the specified output paths. This allows the GDS generation step to
complete without a real klayout installation.

`orfs.default()` picks it up automatically when no `klayout =` override
is supplied.

## Testing

Run the tests to verify klayout integration:

```sh
# Mock klayout unit test
bazel test //test/klayout:mock_klayout_test

# End-to-end macro assembly test (uses mock klayout for GDS)
bazel test //test:lb_32x128_sky130hd_macro_test

# Smoke test (flow without GDS)
bazel test //test/smoketest:lb_32x128_sky130hd_build_test
```
