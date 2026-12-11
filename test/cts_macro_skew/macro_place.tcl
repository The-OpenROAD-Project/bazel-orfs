# The sixteen small SRAMs on a 4 x 4 grid 120 um apart, the large one
# between the middle columns: macros all over the die, as in a flat tile.
set small {}
set big {}
foreach inst [[ord::get_db_block] getInsts] {
  if { ![[$inst getMaster] isBlock] } {
    continue
  }
  if { [[$inst getMaster] getName] eq "fakeram7_2048x39" } {
    lappend big $inst
  } else {
    lappend small $inst
  }
}
set small [lsort -command { apply { { a b } {
  string compare [$a getName] [$b getName]
} } } $small]
set i 0
foreach inst $small {
  set x [expr { 40 + ($i % 4) * 120 }]
  set y [expr { 40 + ($i / 4) * 120 }]
  place_macro -macro_name [$inst getName] -location [list $x $y] -orientation R0
  incr i
}
foreach inst $big {
  place_macro -macro_name [$inst getName] -location {220 170} -orientation R0
}
