# Boundary budgets no repair can meet: a path is a wire or one gate, its
# budget negative. The multiplier between registers is the period.
set clk_name clk
set clk_port_name clk
set clk_period 250

set in2reg_max -1000
set reg2out_max -1000
set in2out_max -1000

source $::env(PLATFORM_DIR)/constraints.sdc
