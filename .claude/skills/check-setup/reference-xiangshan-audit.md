# check_setup on XiangShan, binary by binary

The patch numbers name the OpenSTA changes while bazel-orfs carried them: 0108 is parallaxsw/OpenSTA@fdb00f48 (resolves #532), 0109 is OpenSTA #455, 0110 is OpenSTA 8dd7ba8. OpenROAD's OpenSTA has all three.

## The blocks

`check_setup` on each block's floorplan, with a binary carrying 0109 only and one carrying both patches. The counts were the same with both binaries. `ICGs` counts the integrated clock gates in the netlist and how many have an enable tied to a constant:

| block | ICGs (tied) | unclocked | multiple clocks | loops | inputs / outputs missing a delay | unconstrained endpoints (input-only / classified) |
|---|---|---|---|---|---|---|
| FltRegionModule | 0 | 0 | 0 | 0 | 3729 / 2979 | 137 (137 / 137) |
| VecRegionModule | 0 | 0 | 0 | 0 | 4986 / 3211 | 636 (500 / 500) |
| CoupledL2 | 4 (0) | 0 | 0 | 0 | 1345 / 1183 | 48 (48 / 48) |
| Frontend | 214 (0) | 0 | 0 | 0 | 2085 / 1175 | 410 (410 / 410) |
| MemBlock | 43 (0) | 0 | 0 | 0 | 5151 / 4344 | 1089 (500 / 500) |

Every warning is one the SDC style produces by design. No block has a tied-enable ICG, so #532 leaves the blocks' periods alone.

## The parent

`XSTile` is where #532 bites. Its floorplan has 7 ICGs; the two in `core/backend/inner_intRegion/intExuBlock/exuALU0_AluCsrFenceLink` (`ClockGate`, `ClockGate_1`) have their enable tied high and gate 20,878 register clock pins:

| XSTile binary | unclocked | unconstrained inputs / outputs | unconstrained endpoints (input-only / with a register, of 500 classified) |
|---|---|---|---|
| stock (the floorplan log) | 0 | 687 / 952 | 4621 |
| 0109 only | 20878 | 687 / 952 | 4621 (0 / 500) |
| 0108 + 0109 | 0 | 687 / 952 | 800 (221 / 279) |
| 0108 + 0109 + 0110 | 0 | 0 / 0 | 280 (0 / 280, all classified) |

The two gates are XiangShan's own: `ExeUnit` gives every function unit a clock gate and sets the CSR and fence units' enable to `true.B` (`ckAlwaysEn`). Utility's `ClockGate` was a black box firtool could not fold, so `xs_icg.ys` mapped them onto the ICG. `test/coremark_joule/xiangshan/patches/0010` makes it CIRCT's clock gate, which firtool folds when an enable is constant: `xstile_clock_gates` counts 268 gates under XSTile, 2 always on, before it and 263, none always on, after (the other 3 are `GatedSplittedSRAM` gates with the same inputs, merged into one).

Stock `check_setup` says nothing about the 20,878 untimed flops; it shows them only as part of 4,621 unconstrained endpoints, a warning this SDC style always raises. With 0108 they are timed and the count drops to 800. With 0110 the port warnings and the input-only endpoints are gone: 280 endpoints are left, each with a register in its fan-in, 230 of them under `core/backend` (hardened-block input pins such as `inner_fpRegion/in_fromVecRegion_wbM3Wakeup_*`).
