# synth.tcl's synth_blackbox_modules: with strict set, a SYNTH_BLACKBOXES
# name not in the design is an error listing it; without, it is skipped.
# yosys's own `blackbox` only warns on a name that matches nothing.
yosys -import
read_verilog $::env(TEST_VERILOG)
hierarchy -top Top

set ::synth_procs_only 1
source $::env(SYNTH_TCL)

proc expect_error { what script pattern } {
  if { ![catch { uplevel #0 $script } msg] } {
    error "$what: FAIL: no error"
  }
  if { ![string match $pattern $msg] } {
    error "$what: FAIL: error \"$msg\", want $pattern"
  }
  puts "ok: $what: $msg"
}

expect_error "strict, a typo" \
  {synth_blackbox_modules {FooKept$top.foo Typo$top.nope} 1} \
  {SYNTH_BLACKBOXES names 1 module(s) not in the design*Typo$top.nope}

# Not strict: the missing name is skipped, the present one blackboxed.
synth_blackbox_modules {NotHere BarKept$top.bar} 0
if { [lsearch -exact [split [string trim [tee -q -s result.string select -list-mod =A:blackbox]] "\n"] {BarKept$top.bar}] < 0 } {
  error "not strict: FAIL: BarKept\$top.bar not blackboxed"
}
puts "ok: not strict, a missing name skipped"

# Strict, every name present, one of them a blackbox already.
synth_blackbox_modules {FooKept$top.foo} 1
puts "ok: strict, all present"
puts "PASS: synth_blackboxes_test"
