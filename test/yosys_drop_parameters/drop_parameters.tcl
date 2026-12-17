# ORFS's AUTO_MEMORIES parameter drop on a black-boxed memory module, then
# synthesis through abc_new, as ORFS's synth.tcl runs it.
yosys -import
read_slang --top top --blackboxed-module sram $::env(SRC)
source $::env(DROP)
auto_memories_drop_parameters {sram}
# No parameter may be left on u_sram: abc_new's box_derive stops on one
# ("is used with parameters but is not parametric"), and a netlist that
# keeps it (`sram #(.AW(6)) u_sram`) stops OpenROAD's reader (STA-0171).
tee -o $::env(DUMP) dump -readable t:sram
synth -top top
abc_new {*}$::env(LIBERTY_ARGS)
