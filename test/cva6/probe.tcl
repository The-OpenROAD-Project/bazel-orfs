# The study's numbers for one stage, as JSON lines (report.py reads them).
#
# Period: only a register-to-register path can fail timing closure, so the
# period is the SDC period minus the worst slack of the platform's reg2reg
# path group. in2reg, reg2out and in2out are the boundary groups: their
# slack is against set_max_delay optimization targets, reported as such.
#
# Parasitics: at grt the global routes' estimate; at final the parasitics
# ORFS extracted (6_final.spef), and the stage stops if there are none.
#
# Required env:
#   STAGE_STEM  5_1_grt or 6_final
#   OUT         output path

source $::env(SCRIPTS_DIR)/load.tcl

load_design $::env(STAGE_STEM).odb

if { $::env(STAGE_STEM) eq "6_final" } {
  set spef $::env(RESULTS_DIR)/6_final.spef
  if { ![file exists $spef] } {
    error "probe: no $spef; final's numbers are read from extracted parasitics"
  }
  log_cmd read_spef $spef
} else {
  log_cmd estimate_parasitics -global_routing
}

set out [open $::env(OUT) w]
proc emit { key value } {
  global out
  puts $out [format {{"key": "%s", "value": %s}} $key $value]
}
# A report's text as a JSON string body.
proc json_text { text } {
  return [string map {"\\" "\\\\" "\n" "\\n" "\"" "'" "\t" " " "\r" ""} $text]
}
proc emit_string { key value } {
  global out
  puts $out [format {{"key": "%s", "value": "%s"}} $key [json_text $value]]
}

emit_string stage $::env(STAGE_STEM)
set clk [lindex [all_clocks] 0]
emit_string clock [get_name $clk]
emit period_ps [get_property $clk period]

# Worst setup slack per path group, in the UI unit (ps for asap7).
foreach group {reg2reg in2reg reg2out in2out} {
  set paths [find_timing_paths -path_group $group -sort_by_slack -group_path_count 1]
  if { [llength $paths] == 0 } {
    emit_string "setup_ws_$group" none
  } else {
    emit "setup_ws_$group" [get_property [lindex $paths 0] slack]
    emit_string "setup_worst_endpoint_$group" \
      [get_full_name [get_property [lindex $paths 0] endpoint]]
  }
}

# Hold, over every path.
set paths [find_timing_paths -path_delay min -sort_by_slack -group_path_count 1]
emit hold_ws [get_property [lindex $paths 0] slack]
emit setup_tns [expr { [sta::total_negative_slack_cmd max] * 1e12 }]
emit hold_tns [expr { [sta::total_negative_slack_cmd min] * 1e12 }]

# Power with OpenSTA's default activity (vectorless), at the corner the
# flow read.
sta::redirect_string_begin
report_power
emit_string power_report [sta::redirect_string_end]

# Registers the timer does not see, by check_setup's own report.
sta::redirect_string_begin
check_setup -verbose
emit_string check_setup [sta::redirect_string_end]

# Areas and counts from the database.
set block [ord::get_db_block]
set die [$block getDieArea]
set core [$block getCoreArea]
set dbu [expr { double([$block getDbUnitsPerMicron]) }]
emit die_area_um2 [expr { [$die dx] * [$die dy] / $dbu / $dbu }]
emit core_area_um2 [expr { [$core dx] * [$core dy] / $dbu / $dbu }]
set std_area 0.0
set macro_area 0.0
set std_cells 0
set macros 0
set buffers 0
set inverters 0
set fill 0
foreach inst [$block getInsts] {
  set master [$inst getMaster]
  set area [expr { [$master getWidth] * [$master getHeight] / $dbu / $dbu }]
  if { [$master isBlock] } {
    incr macros
    set macro_area [expr { $macro_area + $area }]
    continue
  }
  if { [$master isFiller] || [$master getType] eq "CORE_SPACER" } {
    incr fill
    continue
  }
  if { [$master isEndCap] || [string match "TAPCELL*" [$master getName]] } {
    continue
  }
  incr std_cells
  set std_area [expr { $std_area + $area }]
  set lib_cell [get_lib_cells -quiet */[$master getName]]
  if { $lib_cell ne "" } {
    if { [get_property $lib_cell is_buffer] } {
      incr buffers
    } elseif { [get_property $lib_cell is_inverter] } {
      incr inverters
    }
  }
}
set flops 0
foreach reg [all_registers -cells] {
  if { ![[[sta::sta_to_db_inst $reg] getMaster] isBlock] } {
    incr flops
  }
}
emit std_cell_area_um2 $std_area
emit macro_area_um2 $macro_area
emit std_cells $std_cells
emit macros $macros
emit flops $flops
emit buffers $buffers
emit inverters $inverters

close $out
