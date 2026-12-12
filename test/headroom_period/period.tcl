# hr_period against the search it replaced, a -from of every register's
# clock pin, on top.v under three SDCs: no input delay, an input delay
# whose path hides r1 -> r2 behind it at r2/D, and the flow's own style
# (a group_path for the input's paths).
foreach lef $::env(LEFS) {
  read_lef $lef
}
foreach lib $::env(LIBS) {
  read_liberty $lib
}
read_verilog $::env(VERILOG)
link_design top
create_clock -name clk -period 1000 [get_ports clk]
source $::env(HEADROOM_TCL)

# What hr_period answered before: every endpoint's worst path from a
# register's clock pin, OpenSTA filtering the search by the -from.
proc filtered_period {} {
  set slacks {}
  foreach pe [find_timing_paths {*}[hr_r2r] -endpoint_path_count 1 \
      -group_path_count [sta::endpoint_count] -unique_paths_to_endpoint] {
    lappend slacks [get_property $pe slack]
  }
  return $slacks
}

set failed 0
proc check { what ok } {
  if { !$ok } {
    puts "FAIL: $what"
    set ::failed 1
  }
}

# hidden_expected: the pins whose worst path in some group starts off a
# register; masked: whether that hides r1 -> r2 from the unfiltered search
proc check_case { name hidden_expected masked } {
  set want [lsort -real [filtered_period]]
  lassign [hr_r2r_unfiltered] best hidden
  set hidden_names [lsort [lmap pin $hidden { get_full_name $pin }]]
  check "$name: pins whose worst path starts off a register {$hidden_names},\
    expected {$hidden_expected}" [expr { $hidden_names eq $hidden_expected }]
  # the negative control: where the input's path hides r1 -> r2 in the
  # same group, the unfiltered search alone misses r2/D
  check "$name: the unfiltered search finds [dict size $best] of\
    [llength $want] endpoints, masked $masked" \
    [expr { ([dict size $best] < [llength $want]) == $masked }]
  set got [lsort -real [hr_r2r_slacks]]
  check "$name: slacks {$got}, the filtered search {$want}" [expr { $got eq $want }]
  set p [hr_period]
  check "$name: endpoints [dict get $p endpoints], expected 2" \
    [expr { [dict get $p endpoints] == 2 }]
  check "$name: period [dict get $p period], expected\
    [expr { 1000 - [lindex $want 0] }]" \
    [expr { [dict get $p period] == 1000 - [lindex $want 0] }]
  puts "$name: period [dict get $p period], hidden {$hidden_names}"
}

check_case "no input delay" {} 0
set_input_delay 900 -clock clk [get_ports d]
check_case "input delay" {r2/D} 1
# the input's paths in a group of their own: r2/D is searched again, and
# r1 -> r2 was not hidden
group_path -name in2reg -from [get_ports d] -to [all_registers]
check_case "group_path" {r2/D} 0

if { $failed } {
  exit 1
}
puts "PASS"
