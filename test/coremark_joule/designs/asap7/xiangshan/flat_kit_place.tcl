# MACRO_PLACEMENT_TCL for the flat tile on the kit's floorplan
# (XSTile_flat_kit): every macro where the flat floorplan another
# place-and-route tool is given puts it (kit/EXPORT.md, "Flat"), each
# hardened block of the planned parent dissolved, its memory macros where
# the block's own run put them, squeezed into the block's footprint at the
# block's origin, the parent's register files where the plan put them.
# The positions are XS_KIT_MACROS, written by kit/flat_macros.py from the
# blocks' floorplans.
#
# A hard stop, not a warning, at the floorplan: every macro of the flat
# netlist matched by name exactly once, placed where the kit says,
# FIXED, inside the core and overlapping no other. rtl_macro_placer, which
# ORFS runs next, then has nothing left to place.
#
# Names. A block's macro is named inside the block, and the flat netlist
# names it under the block's instance; a module the block's synthesis
# flattened and the flat one kept, or the other way round, changes a
# separator (internalBanks_0/m against internalBanks_0.m) and nothing else.
# Names are compared with the escapes dropped and every / read as a dot,
# and every macro of one block must sit under the one instance.

source $::env(XS_KIT_MACROS)

set block [ord::get_db_block]
proc kit_norm { name } { return [string map {\\ "" / .} $name] }

# the flat netlist's macros by normalised name
array set flat {}
set n_flat 0
foreach inst [$block getInsts] {
  if { ![[$inst getMaster] isBlock] } { continue }
  set key [kit_norm [$inst getName]]
  if { [info exists flat($key)] } {
    utl::error FLW 10 "flat_kit_place: two macros named $key once separators are ignored"
  }
  set flat($key) $inst
  incr n_flat
}
set flat_keys [array names flat]

array set used {}
proc kit_place { inst x0 y0 orient } {
  global used
  set name [$inst getName]
  if { [info exists used($name)] } {
    utl::error FLW 11 "flat_kit_place: $name is placed twice by the kit's floorplan"
  }
  set used($name) 1
  place_macro -macro_name $name -location [list $x0 $y0] -orientation $orient -exact
  $inst setPlacementStatus FIRM
  set b [$inst getBBox]
  set dbu [[ord::get_db_tech] getDbUnitsPerMicron]
  if { abs([$b xMin] - round($x0 * $dbu)) > 1 || abs([$b yMin] - round($y0 * $dbu)) > 1 } {
    utl::error FLW 20 "flat_kit_place: $name is at [expr { double([$b xMin]) / $dbu }] [expr { double([$b yMin]) / $dbu }] um, the kit's floorplan says $x0 $y0"
  }
}

# each block's macros, under the one instance they all share
foreach b $xs_kit_blocks {
  lassign $b bname ox oy fw fh count
  set prefixes {}
  set first 1
  foreach m $xs_kit_macros {
    if { [lindex $m 0] ne $bname } { continue }
    set local [kit_norm [lindex $m 1]]
    set master [lindex $m 2]
    set tail .$local
    set len [string length $tail]
    set here {}
    foreach key $flat_keys {
      if { [string range $key end-[expr { $len - 1 }] end] ne $tail } { continue }
      if { [[$flat($key) getMaster] getName] ne $master } { continue }
      lappend here [string range $key 0 end-$len]
    }
    if { $first } {
      set prefixes [lsort -unique $here]
      set first 0
    } else {
      set keep {}
      foreach p $prefixes {
        if { $p in $here } { lappend keep $p }
      }
      set prefixes $keep
    }
    if { [llength $prefixes] == 0 } {
      utl::error FLW 12 "flat_kit_place: $bname's macro [lindex $m 1] ($master) has no instance in the flat netlist under the instance its block's other macros share"
    }
  }
  if { [llength $prefixes] != 1 } {
    utl::error FLW 13 "flat_kit_place: $bname's macros sit under [llength $prefixes] instances of the flat netlist: [lrange $prefixes 0 4]"
  }
  set prefix [lindex $prefixes 0]
  set placed 0
  foreach m $xs_kit_macros {
    if { [lindex $m 0] ne $bname } { continue }
    lassign $m _ local master x0 y0 x1 y1 orient
    kit_place $flat($prefix.[kit_norm $local]) $x0 $y0 $orient
    incr placed
  }
  if { $placed != $count } {
    utl::error FLW 14 "flat_kit_place: $bname places $placed macros, the kit's floorplan has $count"
  }
  puts "flat_kit_place: $bname dissolved at $ox $oy um, footprint $fw x $fh um: $placed macros under $prefix"
}

# the parent's register files, by the plan's instance
foreach r $xs_kit_regfiles {
  lassign $r name x0 y0
  set hit {}
  foreach key [list $name $name/ram $name.ram] {
    set key [kit_norm $key]
    if { [info exists flat($key)] } { lappend hit $flat($key) }
  }
  if { [llength $hit] != 1 } {
    utl::error FLW 15 "flat_kit_place: register file $name matches [llength $hit] macros of the flat netlist"
  }
  kit_place [lindex $hit 0] $x0 $y0 R0
  puts "flat_kit_place: register file $name at $x0 $y0 um"
}

# the gate: every macro placed once, where the kit says, FIXED, inside
# the core, overlapping no other
set unplaced {}
foreach key $flat_keys {
  if { ![info exists used([$flat($key) getName])] } { lappend unplaced $key }
}
if { [llength $unplaced] > 0 } {
  utl::error FLW 16 "flat_kit_place: [llength $unplaced] of the flat netlist's $n_flat macros are not in the kit's floorplan: [lrange [lsort $unplaced] 0 9]"
}
set core [$block getCoreArea]
set boxes {}
foreach key $flat_keys {
  set inst $flat($key)
  if { [$inst getPlacementStatus] ne "FIRM" } {
    utl::error FLW 17 "flat_kit_place: [$inst getName] is [$inst getPlacementStatus], not FIRM (DEF FIXED)"
  }
  set b [$inst getBBox]
  if { [$b xMin] < [$core xMin] || [$b yMin] < [$core yMin] || [$b xMax] > [$core xMax] || [$b yMax] > [$core yMax] } {
    utl::error FLW 18 "flat_kit_place: [$inst getName] is outside the core"
  }
  lappend boxes [list [$b xMin] [$b yMin] [$b xMax] [$b yMax] [$inst getName]]
}
set boxes [lsort -integer -index 0 $boxes]
set i 0
foreach a $boxes {
  incr i
  lassign $a ax0 ay0 ax1 ay1 aname
  foreach c [lrange $boxes $i end] {
    lassign $c cx0 cy0 cx1 cy1 cname
    if { $cx0 >= $ax1 } { break }
    if { $cy0 < $ay1 && $ay0 < $cy1 } {
      utl::error FLW 19 "flat_kit_place: $aname overlaps $cname"
    }
  }
}
puts "flat_kit_place: all $n_flat macros of the flat netlist placed from the kit's floorplan, FIXED, inside the core, no overlap"
