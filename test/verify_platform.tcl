if {$::env(PLATFORM) eq ""} {
    puts "FAIL: PLATFORM is empty!"
    exit 1
}
puts "PASS: PLATFORM is set to $::env(PLATFORM)"
exit 0
