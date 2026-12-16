#!/bin/bash
set -eo pipefail
if [[ -f /opt/oss-cad-suite/environment ]]; then source /opt/oss-cad-suite/environment; fi
python3 program.py
ecppll -i 40 -o "$1" -f pll.v
yosys -ql synth.log -p 'read_verilog -sv board.sv pll.v link.sv core.sv field.sv; synth_ecp5 -top board -no-rw-check -json top.json'
nextpnr-ecp5 --25k --package CABGA256 --speed 7 --freq "$1" --lpf board.lpf --seed "$2" --router router1 --json top.json --textcfg top.config --report report.json -l pnr.log -q
grep -q "Derived frequency constraint of $1.0 MHz for net clock_gen.clkout0" pnr.log
ecppack --compress --svf top.svf top.config top.bit
grep -E 'TRELLIS_(FF|COMB):|DP16KD:|MULT18X18D:|Max frequency' pnr.log
