set clk_name clock
set clk_port_name clock
set clk_period 1000

source $::env(PLATFORM_DIR)/constraints.sdc

# Tight enough that place's repair_design buffers the nets the blocks'
# outputs drive: the slew at a block's y comes from its combinational arcs.
set_max_transition 25 [current_design]
