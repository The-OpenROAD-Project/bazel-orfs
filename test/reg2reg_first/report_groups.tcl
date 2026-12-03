# The worst slack of the register-to-register paths and of the boundary
# paths, at the end of global route, for reg2reg_first_test.py.
proc worst_slack { args } {
  set pe [lindex [find_timing_paths {*}$args -sort_by_slack -group_path_count 1] 0]
  return [get_property $pe slack]
}
puts "reg2reg_first: reg2reg [worst_slack -from [all_registers -clock_pins] \
  -to [all_registers -data_pins]]"
puts "reg2reg_first: in2reg [worst_slack -from [all_inputs -no_clocks] \
  -to [all_registers -data_pins]]"
puts "reg2reg_first: reg2out [worst_slack -from [all_registers -clock_pins] \
  -to [all_outputs]]"
puts "reg2reg_first: in2out [worst_slack -from [all_inputs -no_clocks] \
  -to [all_outputs]]"
