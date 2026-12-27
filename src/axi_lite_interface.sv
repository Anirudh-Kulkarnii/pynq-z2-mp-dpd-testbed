// AXI4-Lite slave (32-bit), single outstanding transaction, always OKAY.
// 0x00 ID(RO) 0x04 CTRL(RW: b0 enable, b1 swap_req*, b2 clear_counters*, b3 flush_history*  (*self-clearing)) 0x08 STATUS(RO)
// 0x0C LATENCY(RO) 0x10 SAT_ENV 0x14 SAT_BASIS 0x18 SAT_OUT 0x1C SAMPLES 0x20 SWAPS (RO) 0x24 SHIFTS(RW, shadow) 0x28 ALIGN_DELAY(RW)
// 0x40+4*w : coefficient word w (WO): w=2k -> Re(k), 2k+1 -> Im(k), w=2K -> shift nibbles (same as 0x24)
module axi_lite_interface #(parameter integer LATENCY = 14) (
  input  wire clk, rst_n,
  input  wire [11:0] awaddr, input wire awvalid, output wire awready,
  input  wire [31:0] wdata,  input wire wvalid,  output wire wready,
  output reg  bvalid, input wire bready, output wire [1:0] bresp,
  input  wire [11:0] araddr, input wire arvalid, output wire arready,
  output reg  [31:0] rdata, output reg rvalid, input wire rready, output wire [1:0] rresp,
  input  wire [31:0] st_status, st_env, st_basis, st_out, st_samples, st_swaps,
  output reg  ctrl_enable,
  output reg  swap_req, clr_req, flush_req,
  output reg  cb_we, output reg [7:0] cb_idx, output reg [31:0] cb_data,
  output reg  [5:0] align_delay
);
  localparam [31:0] ID = 32'hD0D0_0001;
  wire wr_fire = awvalid & wvalid & ~bvalid;
  assign awready = wr_fire; assign wready = wr_fire; assign bresp = 2'b00; assign rresp = 2'b00;
  assign arready = arvalid & ~rvalid;
  wire [9:0] wword = awaddr[11:2];
  always @(posedge clk) begin
    if (!rst_n) begin
      bvalid <= 0; ctrl_enable <= 0; swap_req <= 0; clr_req <= 0; flush_req <= 0; cb_we <= 0; cb_idx <= 0; cb_data <= 0; align_delay <= 0;
    end else begin
      swap_req <= 0; clr_req <= 0; flush_req <= 0; cb_we <= 0;
      if (bvalid & bready) bvalid <= 0;
      if (wr_fire) begin
        bvalid <= 1;
        if (awaddr >= 12'h040) begin cb_we <= 1; cb_idx <= wword - 10'h010; cb_data <= wdata; end
        else case (wword)
          10'h01: begin ctrl_enable <= wdata[0]; swap_req <= wdata[1]; clr_req <= wdata[2]; flush_req <= wdata[3]; end
          10'h09: begin cb_we <= 1; cb_idx <= 8'd255; cb_data <= wdata; end     // shift shadow: index 255 is remapped by dpd_top
          10'h0A: align_delay <= wdata[5:0];
          default: ;
        endcase
      end
    end
  end
  wire [9:0] rword = araddr[11:2];
  always @(posedge clk) begin
    if (!rst_n) begin rvalid <= 0; rdata <= 0; end
    else begin
      if (rvalid & rready) rvalid <= 0;
      if (arvalid & ~rvalid) begin
        rvalid <= 1;
        case (rword)
          10'h00: rdata <= ID;
          10'h01: rdata <= {28'b0, 1'b0, 1'b0, 1'b0, ctrl_enable};
          10'h02: rdata <= st_status;
          10'h03: rdata <= LATENCY;
          10'h04: rdata <= st_env;
          10'h05: rdata <= st_basis;
          10'h06: rdata <= st_out;
          10'h07: rdata <= st_samples;
          10'h08: rdata <= st_swaps;
          10'h0A: rdata <= {26'b0, align_delay};
          default: rdata <= 32'hDEAD_BEEF;
        endcase
      end
    end
  end
endmodule
