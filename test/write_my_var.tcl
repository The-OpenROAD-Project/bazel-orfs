set f [open $::env(OUTPUT) w]
puts $f "MY_CUSTOM_VAR is $::env(MY_CUSTOM_VAR)"
close $f
