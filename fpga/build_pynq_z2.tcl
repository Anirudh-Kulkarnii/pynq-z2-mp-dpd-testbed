# Builds the PYNQ-Z2 overlay: Zynq PS7 -> AXI-Lite -> {AXI DMA ctrl, dpd}; DMA MM2S -> dpd -> DMA S2MM; DMA masters -> PS HP0.
# Run from the project root in the Vivado Tcl console:   source fpga/build_pynq_z2.tcl
# Output: board/overlay/dpd.bit, dpd.hwh, address_map.txt and fpga/reports/pynq/*.rpt
set part   xc7z020clg400-1
set proj   build/pynq_z2
set bd     dpd_bd
set outdir fpga/reports/pynq
set fclk   100.0
file mkdir $outdir
file mkdir board/overlay
create_project -force pynq_z2 $proj -part $part
# use the TUL PYNQ-Z2 board preset if its board files are installed, otherwise configure PS7 by hand
set board [lindex [get_board_parts -quiet *pynq-z2*] 0]
if {$board ne ""} { set_property board_part $board [current_project]; puts "INFO: using board part $board" } else { puts "INFO: PYNQ-Z2 board files not installed, PS7 configured manually" }
add_files -norecurse [glob [file normalize src]/*.sv]
add_files -norecurse [file normalize fpga/dpd_axi_wrapper.v]
set_property file_type SystemVerilog [get_files -filter {NAME =~ *.sv}]
update_compile_order -fileset sources_1

create_bd_design $bd
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:* ps7]
if {$board ne ""} {
  apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 -config {make_external "FIXED_IO, DDR" apply_board_preset "1" Master "Disable" Slave "Disable"} $ps
}
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_USE_S_AXI_HP0 {1} CONFIG.PCW_S_AXI_HP0_DATA_WIDTH {64} \
  CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ $fclk CONFIG.PCW_EN_CLK0_PORT {1} CONFIG.PCW_EN_RST0_PORT {1}] $ps
if {$board eq ""} {
  # PYNQ-Z2 DDR3 (MT41K256M16 RE-125, 32-bit). Not used at run time (the PYNQ image already initialises the PS) but recorded in the HWH.
  catch {set_property -dict [list CONFIG.PCW_UIPARAM_DDR_PARTNO {MT41K256M16 RE-125} CONFIG.PCW_UIPARAM_DDR_BUS_WIDTH {32 Bit} CONFIG.PCW_UIPARAM_DDR_FREQ_MHZ {525}] $ps} e
  make_bd_intf_pins_external [get_bd_intf_pins ps7/DDR]
  make_bd_intf_pins_external [get_bd_intf_pins ps7/FIXED_IO]
}
set rst  [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:* rst_ps7]
set dma  [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:* axi_dma_0]
set_property -dict [list CONFIG.c_include_sg {0} CONFIG.c_sg_include_stscntrl_strm {0} CONFIG.c_include_mm2s {1} CONFIG.c_include_s2mm {1} \
  CONFIG.c_m_axi_mm2s_data_width {32} CONFIG.c_m_axis_mm2s_tdata_width {32} CONFIG.c_m_axi_s2mm_data_width {32} CONFIG.c_sg_length_width {23} \
  CONFIG.c_mm2s_burst_size {16} CONFIG.c_s2mm_burst_size {16}] $dma
set dpd  [create_bd_cell -type module -reference dpd_axi_wrapper dpd]
set ic_ctl [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:* ic_ctl]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {2}] $ic_ctl
set ic_mem [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:* ic_mem]
set_property -dict [list CONFIG.NUM_SI {2} CONFIG.NUM_MI {1}] $ic_mem

# clocks / resets
connect_bd_net [get_bd_pins ps7/FCLK_CLK0] [get_bd_pins ps7/M_AXI_GP0_ACLK] [get_bd_pins ps7/S_AXI_HP0_ACLK] [get_bd_pins rst_ps7/slowest_sync_clk] \
  [get_bd_pins axi_dma_0/s_axi_lite_aclk] [get_bd_pins axi_dma_0/m_axi_mm2s_aclk] [get_bd_pins axi_dma_0/m_axi_s2mm_aclk] [get_bd_pins dpd/clk] \
  [get_bd_pins ic_ctl/aclk] [get_bd_pins ic_mem/aclk]
connect_bd_net [get_bd_pins ps7/FCLK_RESET0_N] [get_bd_pins rst_ps7/ext_reset_in]
connect_bd_net [get_bd_pins rst_ps7/peripheral_aresetn] [get_bd_pins axi_dma_0/axi_resetn] [get_bd_pins dpd/rst_n] [get_bd_pins ic_ctl/aresetn] [get_bd_pins ic_mem/aresetn]
# control: PS GP0 -> ic_ctl -> {DMA lite, dpd lite}
connect_bd_intf_net [get_bd_intf_pins ps7/M_AXI_GP0] [get_bd_intf_pins ic_ctl/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins ic_ctl/M00_AXI] [get_bd_intf_pins axi_dma_0/S_AXI_LITE]
connect_bd_intf_net [get_bd_intf_pins ic_ctl/M01_AXI] [get_bd_intf_pins dpd/S_AXI]
# data: DMA MM2S -> dpd -> DMA S2MM
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXIS_MM2S] [get_bd_intf_pins dpd/S_AXIS]
connect_bd_intf_net [get_bd_intf_pins dpd/M_AXIS] [get_bd_intf_pins axi_dma_0/S_AXIS_S2MM]
# memory: DMA masters -> HP0
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXI_MM2S] [get_bd_intf_pins ic_mem/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins axi_dma_0/M_AXI_S2MM] [get_bd_intf_pins ic_mem/S01_AXI]
connect_bd_intf_net [get_bd_intf_pins ic_mem/M00_AXI] [get_bd_intf_pins ps7/S_AXI_HP0]

assign_bd_address
validate_bd_design
save_bd_design
# record the address map (PYNQ also reads it from the HWH)
set fh [open board/overlay/address_map.txt w]
foreach seg [get_bd_addr_segs] { puts $fh "[get_property NAME $seg]  offset=[get_property OFFSET $seg]  range=[get_property RANGE $seg]" }
close $fh

make_wrapper -files [get_files $bd.bd] -top
add_files -norecurse [lindex [glob $proj/pynq_z2.*/sources_1/bd/$bd/hdl/${bd}_wrapper.v] 0]
set_property top ${bd}_wrapper [current_fileset]
update_compile_order -fileset sources_1
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
open_run impl_1
report_timing_summary -delay_type max -max_paths 10 -file $outdir/timing_summary.rpt
report_utilization -file $outdir/utilization.rpt
report_power -file $outdir/power.rpt
set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
set whs [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -hold]]
puts "=== PYNQ-Z2 BUILD  fclk=$fclk MHz  WNS=$wns ns  WHS=$whs ns ==="
file copy -force $proj/pynq_z2.runs/impl_1/${bd}_wrapper.bit board/overlay/dpd.bit
set hwh [glob -nocomplain $proj/pynq_z2.gen/sources_1/bd/$bd/hw_handoff/$bd.hwh $proj/pynq_z2.srcs/sources_1/bd/$bd/hw_handoff/$bd.hwh]
if {[llength $hwh]} { file copy -force [lindex $hwh 0] board/overlay/dpd.hwh } else { puts "WARNING: HWH not found, search $proj for *.hwh" }
puts "=== overlay files: board/overlay/dpd.bit and dpd.hwh (copy both, same base name, to the board) ==="
