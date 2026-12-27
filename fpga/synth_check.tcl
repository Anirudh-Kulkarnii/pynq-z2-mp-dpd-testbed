# Vivado check: synthesize + implement dpd_top (out-of-context) for the PYNQ-Z2 Zynq-7020 and report utilization / timing.
# Run from the project root, in the Vivado Tcl Console:   cd <path>/RFSoC_DPD_Testbed ; source fpga/synth_check.tcl
# Optional clock period in ns:  set ::period 8.0 ; source fpga/synth_check.tcl      (default 10.0 = 100 MHz)
set part xc7z020clg400-1
if {![info exists ::period]} { set ::period 10.0 }
set outdir fpga/reports/p[string map {. _} $::period]
file mkdir $outdir
# the clock constraint, written as a file so synthesis and implementation both see it
set fh [open $outdir/clk.xdc w]; puts $fh "create_clock -name clk -period $::period \[get_ports clk\]"; close $fh
read_verilog -sv [glob src/*.sv]
read_xdc $outdir/clk.xdc
synth_design -top dpd_top -part $part -mode out_of_context
report_utilization -file $outdir/utilization_synth.rpt
opt_design
place_design
route_design
report_utilization -file $outdir/utilization_impl.rpt
report_timing_summary -delay_type max -max_paths 10 -file $outdir/timing_summary.rpt
report_power -file $outdir/power.rpt
set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
puts "=== RESULT  part=$part  period=$::period ns  worst setup slack=$wns ns ==="
puts "Reports in $outdir : utilization_synth.rpt utilization_impl.rpt timing_summary.rpt power.rpt"
