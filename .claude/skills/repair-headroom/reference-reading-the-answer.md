# Reading the answer: what each headroom measure found

The study behind this skill (aes-block, riscv32i-mock-sram, uart-blocks
with BLOCKS; ISPD 2026's aes, jpeg and ariane), each at the period where
repair stalled:

- **Repair itself**: running `repair_timing` harder (`-repair_tns 100
  -max_passes 10000`) after the contest's baseline found 0.6–2.3 %. Repeating
  the flow's own grt repair on riscv32i fixed endpoints (752 to 301
  violating) but moved the period 0.5 %.
- **Useful skew** is the big missing move: up to 20 % (0.8 % on ISPD aes, 4–12 % on the rest, jpeg 438.8 to 349.1 ps
  with hold kept), and it lands within about 1 % of the one-flop-loop
  floor. OpenROAD has no useful-skew optimization; the gain needs a clock
  tree that delivers the arrivals, which nobody built here.
- **The one-flop-loop floor** is the hard limit for skew and retiming:
  aes-block has 296 flops on one-flop loops (its round state), so neither
  can pass 347.5 ps there. Yosys retiming (`SYNTH_RETIME_MODULES`, `abc
  -dff`, unverified) made aes-block worse: 406 against 386 ps. Read it
  against the target first. On XiangShan's tile at grt, scoped to the
  flops of the 1,000 worst endpoints (a lower bound), one register in
  the decode buffer loops back to itself in 2,151 ps: above the 2,000 ps
  target, so conclusive, and the work moves to that loop's wire, cells
  or logic before any skew or retiming arm (ideas/xiangshan-timing.md
  entry 55). Read it at grt, after the last repair that changes cells;
  `floor_cycles_nowire` then splits off the loop's wire.
- **Retiming** has something to work with only where `floor_retime` is
  below the period. Moving a register through its logic shifts the same
  path delays a clock arrival does, in whole gates, and the hold it breaks
  can be padded; so it cannot pass the balance skew reaches with hold
  ignored, set by the loops through the registers (their delay per
  register), and the one-flop-loop floor is a floor of that floor. The gap
  between `floor_retime` and `skew` is what hold costs skew and does not
  cost retiming. `top_moved` lists the instances whose flops the balance
  moves most ("instance flops ps"): a retiming tool works inside one
  module, never across a hardened block or a memory, so these are the
  `SYNTH_RETIME_MODULES` candidates, each with its loops inside it or not
  worth trying. A retimed module is not the RTL's state: prove it
  equivalent (sequential equivalence with a negative control, `surgery`),
  or do not ship it.
- **VT** that repair left: riscv32i −4.9 % in the parent's own cells;
  aes-block −6.9 %, all of it inside its sbox blocks. A block is repaired
  against its own SDC; when that SDC asks less than the parent's paths
  need, the block stops early, and the parent's repair cannot reach in.
  Flows that load one VT (ORFS's asap7 default is RVT only) leave all of it.
  `vt_headroom` reports what the swap costs in leakage (before, with it,
  after the undo); weigh the gain against it.
- **Wire**: zero wire is worth 10–24 % (ariane 24 %); what of it any
  placement or buffering could recover is not answered here.
- **Zero wire is a bound at today's clock arrivals, not a floor** (`SKILL.md`,
  "The bounds"): read the gap from `floor_wire` down to `floor_wire_skew` as
  what skew adds once the wires are gone, and `floor_cycles_nowire` as
  the floor under both.
- **Block abstracts at grt** timed riscv32i's parent 5 % pessimistic
  against the stitched view (668 against 634.9 ps).
- **Skew cannot finish on a stitched tile of XSTile's size**: each move
  sets a clock latency, and OpenSTA re-times all 761,301 endpoints for
  it (`Search::deleteTags` in a profile); 8 hours in, it had not. The
  period and the floors come out within about an hour. Skew there needs
  one re-time per round first.
