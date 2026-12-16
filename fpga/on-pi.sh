#!/bin/bash
# Run as root from the staged directory on DietPi. Only use our freshly built SVF.
set -euo pipefail
cd "$(dirname "$0")"
. /usr/share/quadrf/functions.sh
echo "e40f4e379d6d62478170838b3e4187cb188493629299f0b3a5a2e6878d138191  top.svf" | sha256sum -c -
exec 9>/run/lock/slot-quadrf.lock
flock -n 9 || { echo 'QuadRF already in use' >&2; exit 1; }
limit=600
ocd=$(quadrf_openocd)
dir=/usr/share/quadrf/openocd
factory=fc514129aa5adf88cdb7c8acb9d356020626601e405e05caba5cc65a068cd3f9
check_factory() {
    echo "$factory  /usr/share/quadrf/fpga/quadrf-25.svf" | sha256sum -c -
}
standby() {
    quadrf-jtag --tx off || return 1
    local status
    status=$(quadrf-jtag --status tx) || return 1
    echo "$status"
    grep -q 'Tx is OFF' <<<"$status" && grep -q 'Antennas enabled: None' <<<"$status"
}
restore() {
    check_factory && timeout -k 5 90 /usr/sbin/quadrf-load && test -d /sys/module/fpga_csi &&
        test -c /dev/csi_stream0 && standby && check_factory
}
boost_fan() {
    local zone=/sys/class/thermal/thermal_zone0 fan unit=slot-quadrf-fan.service
    local trip=$zone/trip_point_4_temp old
    # Only adjust the Pi 5 active cooling trip. Leave critical trips alone.
    test "$(<"$zone/type")" = cpu-thermal
    test "$(<"$zone/trip_point_4_type")" = active
    test "$(<"$zone/cdev4/type")" = pwm-fan
    test "$(<"$zone/cdev4_trip_point")" = 4
    for fan in /sys/class/hwmon/hwmon*; do
        if [[ $(<"$fan/name") == pwmfan ]]; then break; fi
    done
    test "$(<"$fan/name")" = pwmfan
    # A new run during cooldown replaces the old timer. Stop waits for
    # ExecStopPost to restore the original threshold before we read it.
    if systemctl is-active --quiet "$unit"; then systemctl stop "$unit"; fi
    old=$(<"$trip")
    [[ $old =~ ^[0-9]+$ && $old -gt 10000 ]]
    # PID 1 owns the cleanup even if SSH dies. FD 9 stays locked through
    # factory restoration, so cooldown starts only after the run exits.
    systemd-run --quiet --collect --unit="$unit" \
        -p "ExecStopPost=/bin/sh -c 'echo $old > $trip'" \
        /bin/sh -ec 'echo 10000 > "$1"; echo 255 > "$2/pwm1"
            flock -s /run/lock/slot-quadrf.lock true
            sleep 120' fan "$trip" "$fan"
    for _ in {1..20}; do
        sleep 0.2
        if [[ $(<"$trip") == 10000 && $(<"$fan/pwm1") == 255 && $(<"$fan/fan1_input") -gt 0 ]]; then
            echo "QuadRF fan at full PWM, 120 s cooldown after release" >&2
            return 0
        fi
    done
    echo 'QuadRF fan failed to start' >&2
    return 1
}
check_factory
test -x "$ocd"
test -d /sys/module/fpga_csi
systemctl is-active --quiet load-quadrf.service
gui=0
systemctl is-active --quiet quadrf-gui.service && gui=1
released=0
cleanup() {
    rc=$?
    trap - EXIT
    trap "" HUP INT TERM PIPE
    if (( released )); then
        restore >restore.log 2>&1 || { echo 'Factory restore failed, leaving GUI stopped' >&2; exit 1; }
    fi
    if (( gui )); then systemctl start quadrf-gui.service; fi
    if (( released )); then echo "RESTORED gui=$gui"; fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
if (( gui )); then systemctl stop quadrf-gui.service; fi
if fuser /dev/csi_stream0 /dev/dsi_stream0; then echo 'Stream busy' >&2; exit 1; fi
standby
boost_fan
released=1
rmmod fpga_csi || { released=0; exit 1; }
test ! -d /sys/module/fpga_csi
test "$(timeout -k 5 55 /usr/sbin/quadrf-load --detect 2>detect.log)" = 25 || { cat detect.log >&2; exit 1; }
test ! -d /sys/module/fpga_csi
timeout -k 5 "$limit" "$ocd" -c 'tcl port disabled; telnet port disabled; gdb port disabled' \
    -s "$dir" -f "$dir/board/rpi5_lfe5u25f.cfg" -f probe.tcl
