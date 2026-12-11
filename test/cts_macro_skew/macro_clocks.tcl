# Each macro's clock pin arrival after CTS, the registers' mean, and the
# hold-violating endpoints at macro inputs, in CTS's own model (placement
# parasitics), as JSON for macro_skew_test. FakeRAMs carry no insertion
# delay, so a pin's arrival is the macro's clock.
source $::env(SCRIPTS_DIR)/load.tcl
load_design 4_cts.odb
estimate_parasitics -placement
set_propagated_clock [all_clocks]

proc is_macro { pin } {
  set master [get_property [get_cells -of_objects $pin] ref_name]
  return [[[ord::get_db] findMaster $master] isBlock]
}

set sum 0.0
set n 0
set macros {}
foreach pin [all_registers -clock_pins] {
  set arrival [get_property $pin arrival_max_rise]
  if { [is_macro $pin] } {
    lappend macros "\"[get_full_name [get_cells -of_objects $pin]]\": $arrival"
  } else {
    set sum [expr { $sum + $arrival }]
    incr n
  }
}

set at_macros 0
foreach pe [find_timing_paths -path_delay min -slack_max 0 \
              -group_path_count 1000000 -endpoint_path_count 1] {
  if { [is_macro [get_property $pe endpoint]] } {
    incr at_macros
  }
}

set f [open $::env(OUTPUT_JSON) w]
puts $f "{"
puts $f "  \"register_mean\": [expr { $sum / $n }],"
puts $f "  \"hold_violators_at_macro_inputs\": $at_macros,"
puts $f "  \"macros\": {[join $macros {, }]}"
puts $f "}"
close $f
