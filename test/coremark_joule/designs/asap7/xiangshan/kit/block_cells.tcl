# A design's standard-cell area, for the compacted flat floorplans
# (compact.py): orfs_run on a hardened block's floorplan, or on the flat
# netlist's synthesis. Into $::env(CELLS_TXT), one line:
#
#   std_um2 <area>     every instance that is not a macro, um^2

read_db $::env(ODB_FILE)
set block [ord::get_db_block]
set dbu [$block getDbUnitsPerMicron]
set area 0.0
set n 0
foreach inst [$block getInsts] {
  set master [$inst getMaster]
  if { [$master isBlock] } { continue }
  set area [expr { $area + double([$master getWidth]) * [$master getHeight] / $dbu / $dbu }]
  incr n
}
set f [open $::env(CELLS_TXT) w]
puts $f [format "std_um2 %.1f" $area]
close $f
puts [format "block_cells: %d standard cells, %.1f um^2, to %s" $n $area $::env(CELLS_TXT)]
