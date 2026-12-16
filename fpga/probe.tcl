init
if {[jtag cget lfe5u25f.tap -idcode] ne "0x41111043"} {shutdown error}
svf -tap lfe5u25f.tap -quiet top.svf
irscan lfe5u25f.tap 0x32
proc read_result {} {
    runtest 16
    set fields [drscan lfe5u25f.tap 32 0 32 0 8 0]
    if {[lindex $fields 2] ne "a5"} {error "Bad ER1 header"}
    return "[lindex $fields 1][lindex $fields 0]"
}
read_result
puts READY
flush stdout
while {[gets stdin line] >= 0} {
    if {$line eq "EXIT"} {break}
    if {$line eq "RUN"} {
        set polls 0
        while {[regexp {^[89a-f]} [read_result]]} {
            incr polls
            if {$polls > 15000} {error "Core timeout"}
            sleep 1
        }
        for {set i 0} {$i < 32} {incr i} {
            drscan lfe5u25f.tap 8 0xd3 32 0 16 $i 8 0x52 8 0
            puts "WORD $i [read_result]"
        }
        puts DONE
        flush stdout
    } elseif {[regexp {^W [0-5] [a-f0-9]{8}$} $line]} {
        drscan lfe5u25f.tap 8 0xd3 32 0x[lindex $line 2] 16 [lindex $line 1] 8 0x57 8 0
    } else {error "Unexpected command"}
}
shutdown
