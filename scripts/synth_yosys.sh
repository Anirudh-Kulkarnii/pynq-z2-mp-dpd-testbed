#!/bin/bash
# Open-source synthesis ESTIMATE (Yosys synth_xilinx, xc7). NOT Vivado, no timing, no place-and-route, not an RFSoC result.
cd "$(dirname "$0")/.."; mkdir -p results
yosys -q -l results/yosys_synth.log -p "read_verilog -sv src/*.sv; hierarchy -top dpd_top; synth_xilinx -family xc7 -flatten -top dpd_top; stat" > /dev/null 2>&1
grep -E "DSP48E1|LUT[0-9]|FDRE|FDCE|FDSE|FDPE|RAM|CARRY4|Number of cells" results/yosys_synth.log | tail -20
