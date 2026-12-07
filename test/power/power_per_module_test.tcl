# power_per_module.tcl's power_present_instances: missing instances are
# counted and left out; a map with none in the design is an error.
# Run by tclsh with OpenSTA's get_cells stubbed.
set ::power_procs_only 1
source [lindex $argv 0]

set ::cells {top/a top/b}
proc get_cells { args } {
  set inst [lindex $args end]
  if { [lsearch -exact $::cells $inst] >= 0 } {
    return $inst
  }
  return {}
}

set fails 0
proc check { what got want } {
  if { $got ne $want } {
    puts "FAIL: $what: $got, want $want"
    incr ::fails
  } else {
    puts "ok: $what"
  }
}

check "all present" [power_present_instances {m1 {top/a} m2 {top/b}}] {top/a top/b}
check "one missing" [power_present_instances {m1 {top/a top/gone} m2 {top/nope}}] {top/a}
if { [catch { power_present_instances {m1 {x/a} m2 {x/b}} } msg] } {
  check "none present" [string match "*none of the 2 instances*" $msg] 1
} else {
  puts "FAIL: none present: no error, got $msg"
  incr fails
}
exit [expr { $fails > 0 }]
