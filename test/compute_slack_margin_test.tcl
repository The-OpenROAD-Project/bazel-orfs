# compute_slack_margin.tcl: no setup path and no ODB are errors; no hold
# path keeps its default. Run by tclsh.
set ::slack_margin_procs_only 1
source [lindex $argv 0]

set fails 0
proc check { what got want } {
  if { $got ne $want } {
    puts "FAIL: $what: $got, want $want"
    incr ::fails
  } else {
    puts "ok: $what"
  }
}
proc check_error { what script pattern } {
  if { ![catch { uplevel #0 $script } msg] } {
    puts "FAIL: $what: no error, got $msg"
    incr ::fails
  } else {
    check $what [string match $pattern $msg] 1
  }
}

check_error "no setup path" {setup_slack_or_error 1e30} "*no constrained setup path*"
check "setup slack" [setup_slack_or_error -12.5] -12.5
check "no hold path" [hold_slack_or_default 1e30] -1000
check "hold slack" [hold_slack_or_default 3.0] 3.0

set dir [file join $::env(TEST_TMPDIR) results]
file mkdir $dir
check_error "no ODB" [list latest_stage_odb $dir] "*no 4_cts*"
close [open [file join $dir 2_floorplan.odb] w]
close [open [file join $dir 1_synth.odb] w]
check "latest ODB" [latest_stage_odb $dir] 2_floorplan.odb

exit [expr { $fails > 0 }]
