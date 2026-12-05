# POST_GLOBAL_ROUTE_TCL of every repair-scope arm, the control included:
# the worst setup slack of each path class at the end of global route,
# after the stage's own repair and final estimate_parasitics, with the
# period of the clock that captures it. The class is the path's ends, as
# repair_timing -path_group defines it; no group_path is added, so the
# arms' own timing is untouched. Slack and period are in the SDC's time
# unit. "none" when the class has no constrained path.
proc repair_scope_worst { args } {
  set paths [find_timing_paths {*}$args -sort_by_slack -group_path_count 1]
  if { [llength $paths] == 0 } {
    return "none"
  }
  set pe [lindex $paths 0]
  # An unclocked endpoint (an output without set_output_delay) has the
  # NULL object for its clock.
  set clk [get_property $pe endpoint_clock]
  if { $clk eq "" || $clk eq "NULL" } {
    return "[get_property $pe slack] - -"
  }
  return "[get_property $pe slack] [get_name $clk] [get_property $clk period]"
}

set repair_scope_regs_ck [all_registers -clock_pins]
set repair_scope_regs_d [all_registers -data_pins]
set repair_scope_ins [all_inputs -no_clocks]
set repair_scope_outs [all_outputs]
puts "repair_scope: reg2reg [repair_scope_worst -from $repair_scope_regs_ck \
  -to $repair_scope_regs_d]"
puts "repair_scope: in2reg [repair_scope_worst -from $repair_scope_ins \
  -to $repair_scope_regs_d]"
puts "repair_scope: reg2out [repair_scope_worst -from $repair_scope_regs_ck \
  -to $repair_scope_outs]"
puts "repair_scope: in2out [repair_scope_worst -from $repair_scope_ins \
  -to $repair_scope_outs]"
puts "repair_scope: all [repair_scope_worst]"
