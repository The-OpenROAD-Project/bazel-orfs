# CVA6 cv32a60x on ASAP7: one clock, clk_i, the core's only clock input.
#
# The period is the study's chosen target, not a result: the study
# reports the period reached, the SDC period minus the reg2reg WNS.
set clk_name core_clock
set clk_port_name clk_i
set clk_period 1000

# The boundary as optimization targets, never as closure: only a
# register-to-register path can fail timing closure, and
# set_input_delay/set_output_delay would assume a clock insertion latency
# (the platform constraints.sdc says why). The fractions are those of
# ORFS's asap7 designs (aes-block, jpeg, tage_update): 0.8 of the period
# for a path with a register at one end, leaving 0.2 for the register
# assumed outside, and 0.6 for a combinational path straight through.
set in2reg_max [expr { $clk_period * 0.8 }]
set reg2out_max [expr { $clk_period * 0.8 }]
set in2out_max [expr { $clk_period * 0.6 }]

source $::env(PLATFORM_DIR)/constraints.sdc
