`timescale 1ns/1ps
// End-to-end: AXI-Lite coefficient load + swap, AXI-Stream with random gaps/back-pressure, compare every output word to the Python golden.
module tb_dpd_e2e;
  parameter string CASE = "trained";
  parameter integer STALL = 1;        // 1: random tvalid gaps and tready back-pressure, 0: continuous (also measures latency)
  localparam integer K = 20;
  reg clk = 0, rst_n = 0; always #5 clk = ~clk;
  reg s_tvalid = 0; wire s_tready; reg [31:0] s_tdata = 0; reg s_tlast = 0;
  wire m_tvalid; reg m_tready = 1; wire [31:0] m_tdata; wire m_tlast;
  reg [11:0] awaddr = 0, araddr = 0; reg awvalid = 0, wvalid = 0, bready = 1, arvalid = 0, rready = 1; reg [31:0] wdata = 0;
  wire awready, wready, bvalid, arready, rvalid; wire [1:0] bresp, rresp; wire [31:0] rdata;
  dpd_top dut (.clk(clk), .rst_n(rst_n),
    .s_axis_tvalid(s_tvalid), .s_axis_tready(s_tready), .s_axis_tdata(s_tdata), .s_axis_tlast(s_tlast),
    .m_axis_tvalid(m_tvalid), .m_axis_tready(m_tready), .m_axis_tdata(m_tdata), .m_axis_tlast(m_tlast),
    .s_axil_awaddr(awaddr), .s_axil_awvalid(awvalid), .s_axil_awready(awready), .s_axil_wdata(wdata), .s_axil_wvalid(wvalid), .s_axil_wready(wready),
    .s_axil_bvalid(bvalid), .s_axil_bready(bready), .s_axil_bresp(bresp),
    .s_axil_araddr(araddr), .s_axil_arvalid(arvalid), .s_axil_arready(arready), .s_axil_rdata(rdata), .s_axil_rvalid(rvalid), .s_axil_rready(rready), .s_axil_rresp(rresp),
    .fb_valid(1'b0), .fb_data(32'b0), .fb_valid_o(), .fb_data_o());
  reg [31:0] xin [0:65535]; reg [31:0] xexp [0:65535]; reg [31:0] coef [0:2*K]; reg [31:0] meta [0:7];
  integer N, i, mism = 0, nout = 0, errs = 0, nlast = 0, last_idx = -1; integer cyc = 0; always @(posedge clk) cyc <= cyc + 1;
  task axil_write(input [11:0] a, input [31:0] d);
    begin
      @(posedge clk); awaddr <= a; wdata <= d; awvalid <= 1; wvalid <= 1;
      @(posedge clk); while (!(awready && wready)) @(posedge clk);
      awvalid <= 0; wvalid <= 0; @(posedge clk); while (!bvalid) @(posedge clk);
    end
  endtask
  // AXI interconnects may present AW and W on different cycles and delay BREADY: AW first, W 3 cycles later, BREADY 4 cycles late
  task axil_write_split(input [11:0] a, input [31:0] d);
    begin
      @(posedge clk); bready <= 0; awaddr <= a; awvalid <= 1;
      repeat (3) @(posedge clk); wdata <= d; wvalid <= 1; @(posedge clk); while (!(awready && wready)) @(posedge clk);
      awvalid <= 0; wvalid <= 0; repeat (4) @(posedge clk); bready <= 1; @(posedge clk); while (bvalid) @(posedge clk);
    end
  endtask
  task axil_read(input [11:0] a, output [31:0] d);
    begin
      @(posedge clk); araddr <= a; arvalid <= 1; @(posedge clk); while (!arready) @(posedge clk);
      arvalid <= 0; @(posedge clk); while (!rvalid) @(posedge clk); d = rdata;
    end
  endtask
  // scoreboard
  always @(posedge clk) if (rst_n && m_tvalid && m_tready) begin
    if (nout < N) begin if (m_tdata !== xexp[nout]) begin mism = mism + 1; if (mism <= 5) $display("  MISMATCH idx %0d got %h exp %h", nout, m_tdata, xexp[nout]); end end
    if (m_tlast) begin nlast = nlast + 1; last_idx = nout; end
    nout = nout + 1;
  end
  // latency probe: continuous mode, first sample
  integer t_in = -1, t_out = -1;
  always @(posedge clk) begin
    if (t_in < 0 && s_tvalid && s_tready) t_in <= cyc;
    if (t_in >= 0 && t_out < 0 && m_tvalid) t_out <= cyc;
  end
  reg [31:0] r; integer tmo;
  initial begin
    $readmemh({"test/vectors/", CASE, "_in.hex"}, xin); $readmemh({"test/vectors/", CASE, "_exp.hex"}, xexp);
    $readmemh({"test/vectors/", CASE, "_coef.hex"}, coef); $readmemh({"test/vectors/", CASE, "_meta.hex"}, meta);
    N = meta[0];
    repeat (5) @(posedge clk); rst_n <= 1; repeat (3) @(posedge clk);
    axil_read(12'h000, r); if (r !== 32'hD0D00001) begin errs = errs + 1; $display("  ID wrong %h", r); end
    axil_read(12'h00C, r); if (r !== 32'd19) begin errs = errs + 1; $display("  LATENCY reg %0d", r); end
    axil_write_split(12'h028, 32'd5); axil_read(12'h028, r); if (r !== 32'd5) begin errs = errs + 1; $display("  split-channel write: ALIGN_DELAY read %0d expected 5", r); end
    axil_write(12'h028, 32'd0);
    if (meta[4] != 0) begin
      for (i = 0; i < 2*K; i = i + 1) axil_write(12'h040 + 4*i, coef[i]);
      axil_write(12'h024, coef[2*K]);
      axil_write(12'h004, 32'h3);        // enable + swap
    end else axil_write(12'h004, 32'h1);
    repeat (6) @(posedge clk); s_tdata <= xin[0];
    for (i = 0; i < N; i = i + 1) begin
      if (STALL) begin
        s_tvalid <= ($urandom % 10) < 8; m_tready <= ($urandom % 10) < 7;
        @(posedge clk); while (!(s_tvalid && s_tready)) begin s_tvalid <= ($urandom % 10) < 8; m_tready <= ($urandom % 10) < 7; @(posedge clk); end
      end else begin
        s_tvalid <= 1; @(posedge clk); while (!s_tready) @(posedge clk);
      end
      s_tdata <= (i + 1 < N) ? xin[i+1] : 0; s_tlast <= (i + 1 == N-1);   // tlast travels WITH the last sample's data
      if (i == 0) begin end
    end
    s_tvalid <= 0; m_tready <= 1;
    tmo = 0; while (nout < N && tmo < 200000) begin @(posedge clk); tmo = tmo + 1; end
    repeat (20) @(posedge clk);
    axil_read(12'h010, r); if (r !== meta[1]) begin errs = errs + 1; $display("  SAT_ENV rtl %0d golden %0d", r, meta[1]); end
    axil_read(12'h014, r); if (r !== meta[2]) begin errs = errs + 1; $display("  SAT_BASIS rtl %0d golden %0d", r, meta[2]); end
    axil_read(12'h018, r); if (r !== meta[3]) begin errs = errs + 1; $display("  SAT_OUT rtl %0d golden %0d", r, meta[3]); end
    axil_read(12'h01C, r); if (r !== N) begin errs = errs + 1; $display("  SAMPLES rtl %0d expected %0d", r, N); end
    if (nlast !== 1 || last_idx !== N-1) begin errs = errs + 1; $display("  TLAST: %0d pulses, at output index %0d (expected exactly 1 at %0d)", nlast, last_idx, N-1); end
    if (!STALL) $display("  latency (accept edge -> m_tvalid sampled) = %0d cycles", t_out - t_in);
    if (mism == 0 && errs == 0 && nout == N) $display("TB_E2E case=%s stall=%0d N=%0d RESULT PASS (outputs %0d, mismatches 0, counters match golden, tlast on last sample, split AW/W write ok)", CASE, STALL, N, nout);
    else $display("TB_E2E case=%s stall=%0d N=%0d RESULT FAIL (outputs %0d, mismatches %0d, reg errors %0d)", CASE, STALL, N, nout, mism, errs);
    $finish;
  end
endmodule
