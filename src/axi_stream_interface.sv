// AXI4-Stream slave/master with whole-pipeline back-pressure. Holds pipeline stage 1 (input register) and the last stage (output register).
// adv = ~m_tvalid | m_tready : every pipeline register in dpd_top advances only when adv=1.
module axi_stream_interface #(parameter integer WD = 32) (
  input  wire clk, rst_n, run_en,
  input  wire s_tvalid, output wire s_tready, input wire [WD-1:0] s_tdata, input wire s_tlast,
  output wire m_tvalid, input wire m_tready, output wire [WD-1:0] m_tdata, output wire m_tlast,
  output wire adv, output wire stall_event,
  output reg  [WD-1:0] in_data, output reg in_valid, output reg in_last,   // stage-1 register
  input  wire [WD-1:0] res_data, input wire res_valid, input wire res_last  // from the last internal stage
);
  reg [WD-1:0] od; reg ov, ol;
  assign adv = ~ov | m_tready;
  assign s_tready = run_en & adv;
  assign m_tvalid = ov; assign m_tdata = od; assign m_tlast = ol;
  assign stall_event = ov & ~m_tready;
  always @(posedge clk) begin
    if (!rst_n) begin in_valid <= 0; in_last <= 0; in_data <= 0; ov <= 0; ol <= 0; od <= 0; end
    else if (adv) begin
      in_valid <= s_tvalid & s_tready; in_last <= s_tlast & s_tvalid & s_tready; in_data <= s_tdata;
      ov <= res_valid; ol <= res_last; od <= res_data;
    end
  end
endmodule
