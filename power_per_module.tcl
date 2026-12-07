# Per-module SAIF-driven report_power.
#
# Unlike power.tcl (which loads from verilog + link_design and flattens
# the hierarchy), this script loads from the ODB with `-hier`, so module
# instances stay visible to `get_cells` and we can break power down by
# instance group.
#
# Required env:
#   ODB_FILE                  hierarchical ODB to load
#   POWER_STAGE               ORFS stage stem for the SDC under RESULTS_DIR
#   RESULTS_DIR               ORFS results dir for $POWER_STAGE.sdc
#   SPEFS_AND_NETLISTS        mix of .v and .spef paths (only .spef
#                             matters here; .v is read from the ODB)
#   SAIF_SCOPE                OpenSTA hierarchy scope to map the SAIF
#                             onto (e.g. `TOP/<DESIGN_NAME>`)
#   SAIF_STIMULI              path to the .saif file
#   MODULE_INSTANCE_MAP       Tcl file containing a single dict literal
#                             whose values are lists of instance paths
#                             to roll up
#   OUT_JSON                  output path for the per-module power JSON
#
# Optional env:
#   SPEF_PATHS_TCL            same per-instance SPEF scoping hook as in
#                             power_base.tcl

# The instances of the map that are in the design. The map can
# legitimately name paths that are not present at this stage
# (hardened-macro internals exposed at the model layer but not in this
# ODB), and report_power -instances raises STA-0127 on the first missing
# one, so those are left out: counted and reported, per module where a
# module lost every instance, whose power is then not in the report. A
# map none of whose instances is in the design is the wrong map, or the
# wrong scope: an error.
proc power_present_instances { module_instances } {
  set present {}
  set missing 0
  set total 0
  set lost {}
  dict for { module instances } $module_instances {
    set kept 0
    foreach inst $instances {
      incr total
      if { [get_cells -quiet $inst] ne {} } {
        lappend present $inst
        incr kept
      } else {
        incr missing
      }
    }
    if { $kept == 0 && [llength $instances] > 0 } {
      lappend lost $module
    }
  }
  if { $total > 0 && $missing == $total } {
    error "power_per_module: none of the $total instances of\
 MODULE_INSTANCE_MAP is in the design; check the map and SAIF_SCOPE"
  }
  if { $missing > 0 } {
    puts "power_per_module: $missing of $total instances of\
 MODULE_INSTANCE_MAP are not in the design and are left out"
  }
  if { [llength $lost] > 0 } {
    puts "power_per_module: [llength $lost] module(s) with no instance in\
 the design, not in the report: [join $lost {, }]"
  }
  return $present
}

# power_per_module_test.tcl sources this file for the proc above.
if { [info exists ::power_procs_only] } {
  return
}

source $::env(SCRIPTS_DIR)/util.tcl
source $::env(SCRIPTS_DIR)/read_liberty.tcl
log_cmd read_db -hier $::env(ODB_FILE)
log_cmd read_sdc $::env(RESULTS_DIR)/$::env(POWER_STAGE).sdc

if { $::env(SPEF_PATHS_TCL) ne "" } {
    source $::env(SPEF_PATHS_TCL)
} else {
    foreach file $::env(SPEFS_AND_NETLISTS) {
        if { [string match *.spef $file] } {
            log_cmd read_spef $file
        }
    }
}

report_parasitic_annotation
report_units

set_case_analysis 0 reset

log_cmd report_checks

if { $::env(SAIF_SCOPE) eq "" } {
    error "SAIF_SCOPE is required to read the SAIF onto the linked design"
}
log_cmd read_saif -scope $::env(SAIF_SCOPE) $::env(SAIF_STIMULI)

set fh [open $::env(MODULE_INSTANCE_MAP) r]
set dictData [read $fh]
close $fh
set d [dict create {*}$dictData]
set valid_instances [power_present_instances $d]
report_power -format json -instances $valid_instances > $::env(OUT_JSON)
