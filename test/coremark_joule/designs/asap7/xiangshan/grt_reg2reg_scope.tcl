# PRE_GLOBAL_ROUTE_TCL of the parent: the legalization hook every parent
# stage has (legalize_out_of_blocks.tcl), and repair's endpoint scope by
# tier. With SETUP_REPAIR_REG2REG_FIRST global route repairs one path
# group at a time, reg2reg first. Here reg2reg, the only paths that can
# fail closure, is repaired at every violating endpoint (-repair_tns 100);
# the boundary groups after it, set_max_delay optimization targets, stay
# at TNS_END_PERCENT and cannot crowd it out. On run 37's CTS, with
# PARALLEL_EVAL -effort high, the parent's reg2reg period at global route
# went from 2,425 to 2,114 ps (dirty lane); the same scope without the
# tiers reached 2,327, LEGACY with them 2,200.
source $::env(XS_LEGALIZE_TCL)

rename repair_timing_helper repair_timing_helper_untiered
proc repair_timing_helper { args } {
  set i [lsearch -exact $args -path_group]
  if { $i < 0 || [lindex $args $i+1] ne "reg2reg" } {
    return [repair_timing_helper_untiered {*}$args]
  }
  set tns $::env(TNS_END_PERCENT)
  set ::env(TNS_END_PERCENT) 100
  try {
    repair_timing_helper_untiered {*}$args
  } finally {
    set ::env(TNS_END_PERCENT) $tns
  }
}
