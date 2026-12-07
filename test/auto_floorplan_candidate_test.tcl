# auto_floorplan_candidate.tcl's measurements: no clock, no constrained
# path and no DRC report are errors, never a period of 0 or zero DRCs.
# Run by tclsh with OpenSTA's commands stubbed.
set ::af_procs_only 1
source [lindex $argv 0]

set ::clocks {}
set ::slack 0.0
proc get_clocks { } { return $::clocks }
proc get_property { clk prop } { return 400.0 }
namespace eval sta {
  proc worst_slack_cmd { minmax } { return $::slack }
  proc time_sta_ui { t } { return $t }
}

set fails 0
proc expect_error { what script pattern } {
  if { ![catch { uplevel #0 $script } msg] } {
    puts "FAIL: $what: no error, got $msg"
    incr ::fails
  } elseif { ![string match $pattern $msg] } {
    puts "FAIL: $what: error \"$msg\", want $pattern"
    incr ::fails
  } else {
    puts "ok: $what: $msg"
  }
}
proc expect_value { what script want } {
  set got [uplevel #0 $script]
  if { $got ne $want } {
    puts "FAIL: $what: $got, want $want"
    incr ::fails
  } else {
    puts "ok: $what"
  }
}

expect_error "no clock" af_measure_period "*no clock*"
set ::clocks {clk}
set ::slack 1.0e30
expect_error "no constrained path" af_measure_period "*no constrained setup path*"
set ::slack -12.5
expect_value "period and wns" af_measure_period {400.0 -12.5}

set dir [file join $::env(TEST_TMPDIR) drc]
file mkdir $dir
expect_error "no DRC report" [list af_count_drc [file join $dir none.rpt]] \
  "*DRCs are unknown*"
set f [open [file join $dir clean.rpt] w]
close $f
expect_value "clean report" [list af_count_drc [file join $dir clean.rpt]] 0
set f [open [file join $dir two.rpt] w]
puts $f "violation type: Short\nviolation type: Metal Spacing"
close $f
expect_value "two violations" [list af_count_drc [file join $dir two.rpt]] 2

exit [expr { $fails > 0 }]
