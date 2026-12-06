# One hardened block's memory macros where its own run put them, for the
# flat floorplan the kit gives another place-and-route tool
# (flat_macros.py): orfs_run on <block>_floorplan, macro placement being
# done by then and never moved after it. Into $::env(MACROS_CSV):
#
#   # die x0 y0 x1 y1        the block's outline, um
#   name,master,x0,y0,x1,y1,orient,status
#
# A macro the block left unplaced is no placement to hand on: it stops
# here.

read_db $::env(ODB_FILE)
set block [ord::get_db_block]
set dbu [$block getDbUnitsPerMicron]
proc um { v } { return [format "%.4f" [expr { double($v) / $::dbu }]] }

set die [$block getDieArea]
set f [open $::env(MACROS_CSV) w]
puts $f "# die [um [$die xMin]] [um [$die yMin]] [um [$die xMax]] [um [$die yMax]]"
puts $f "name,master,x0,y0,x1,y1,orient,status"
set n 0
foreach inst [$block getInsts] {
  if { ![[$inst getMaster] isBlock] } { continue }
  if { ![$inst isPlaced] } {
    utl::error FLW 4 "block_macros: [$inst getName] is not placed in the block's floorplan"
  }
  set b [$inst getBBox]
  puts $f [join [list [string map {\\ ""} [$inst getName]] [[$inst getMaster] getName] \
    [um [$b xMin]] [um [$b yMin]] [um [$b xMax]] [um [$b yMax]] \
    [$inst getOrient] [$inst getPlacementStatus]] ,]
  incr n
}
close $f
puts "block_macros: $n macros written to $::env(MACROS_CSV)"
