// Memory-polynomial DPD, 1 sample/clock. orders 1,3,..,2*NP-1; memory M. Latency (no stall) = 1 + 2*NP + 2 + ceil(log2 K) + 1 + 1 + 1.
module dpd_top #(parameter integer NP = 4, parameter integer M = 5) (
  input  wire clk, rst_n,
  // AXI4-Stream (sample = {imag[15:0], real[15:0]}, Q1.15 of x/4)
  input  wire s_axis_tvalid, output wire s_axis_tready, input wire [31:0] s_axis_tdata, input wire s_axis_tlast,
  output wire m_axis_tvalid, input wire m_axis_tready, output wire [31:0] m_axis_tdata, output wire m_axis_tlast,
  // AXI4-Lite
  input  wire [11:0] s_axil_awaddr, input wire s_axil_awvalid, output wire s_axil_awready,
  input  wire [31:0] s_axil_wdata,  input wire s_axil_wvalid,  output wire s_axil_wready,
  output wire s_axil_bvalid, input wire s_axil_bready, output wire [1:0] s_axil_bresp,
  input  wire [11:0] s_axil_araddr, input wire s_axil_arvalid, output wire s_axil_arready,
  output wire [31:0] s_axil_rdata, output wire s_axil_rvalid, input wire s_axil_rready, output wire [1:0] s_axil_rresp,
  // feedback capture path (integer alignment)
  input  wire fb_valid, input wire [31:0] fb_data, output wire fb_valid_o, output wire [31:0] fb_data_o
);
  localparam integer K = NP * M, WB = 18, WC = 18, SMAX = 8;
  localparam integer WPS = WB + WC + 1 + SMAX;      // 45
  localparam integer CL = $clog2(K);                  // 5
  localparam integer WACC = WPS + CL;
  localparam integer LP = 2 * NP;                     // polynomial generator pipeline depth
  localparam integer LATENCY = 1 + LP + 2 + CL + 1 + 1 + 1;

  // ---- control plane
  wire [31:0] st_status, st_env, st_basis, st_out, st_samples, st_swaps;
  wire ctrl_enable, swap_req, clr_req, flush_req, cb_we_a; wire [7:0] cb_idx_a; wire [31:0] cb_data;
  wire [5:0] align_delay;
  wire run_en, swap_pulse, flush_pulse; wire [1:0] fsm_state;
  wire adv, stall_event;
  wire dirty;
  axi_lite_interface #(.LATENCY(LATENCY)) u_axil (
    .clk(clk), .rst_n(rst_n),
    .awaddr(s_axil_awaddr), .awvalid(s_axil_awvalid), .awready(s_axil_awready), .wdata(s_axil_wdata), .wvalid(s_axil_wvalid), .wready(s_axil_wready),
    .bvalid(s_axil_bvalid), .bready(s_axil_bready), .bresp(s_axil_bresp),
    .araddr(s_axil_araddr), .arvalid(s_axil_arvalid), .arready(s_axil_arready), .rdata(s_axil_rdata), .rvalid(s_axil_rvalid), .rready(s_axil_rready), .rresp(s_axil_rresp),
    .st_status(st_status), .st_env(st_env), .st_basis(st_basis), .st_out(st_out), .st_samples(st_samples), .st_swaps(st_swaps),
    .ctrl_enable(ctrl_enable), .swap_req(swap_req), .clr_req(clr_req), .flush_req(flush_req),
    .cb_we(cb_we_a), .cb_idx(cb_idx_a), .cb_data(cb_data), .align_delay(align_delay));
  wire [7:0] cb_idx = (cb_idx_a == 8'd255) ? 8'(2*K) : cb_idx_a;   // 0x24 shift word maps to index 2K

  // ---- stream interface and stage-1 register
  wire [31:0] in_data, res_data; wire in_valid, in_last, res_valid, res_last;
  wire pipe_empty;
  axi_stream_interface u_axis (.clk(clk), .rst_n(rst_n), .run_en(run_en),
    .s_tvalid(s_axis_tvalid), .s_tready(s_axis_tready), .s_tdata(s_axis_tdata), .s_tlast(s_axis_tlast),
    .m_tvalid(m_axis_tvalid), .m_tready(m_axis_tready), .m_tdata(m_axis_tdata), .m_tlast(m_axis_tlast),
    .adv(adv), .stall_event(stall_event), .in_data(in_data), .in_valid(in_valid), .in_last(in_last),
    .res_data(res_data), .res_valid(res_valid), .res_last(res_last));

  // ---- valid/last chain for internal stages 2..13 (12 stages)
  localparam integer NV = LP + 2 + CL + 1 + 1;
  reg [NV-1:0] vp, lp;
  always @(posedge clk) begin
    if (!rst_n) begin vp <= 0; lp <= 0; end
    else if (adv) begin vp <= {vp[NV-2:0], in_valid}; lp <= {lp[NV-2:0], in_last}; end
  end
  assign res_valid = vp[NV-1]; assign res_last = lp[NV-1];
  assign pipe_empty = ~(|vp) & ~in_valid & ~m_axis_tvalid;

  controller_fsm u_fsm (.clk(clk), .rst_n(rst_n), .ctrl_enable(ctrl_enable), .swap_req(swap_req), .flush_req(flush_req),
                        .pipe_empty(pipe_empty), .adv(adv), .run_en(run_en), .swap_pulse(swap_pulse), .flush_pulse(flush_pulse), .state(fsm_state));

  // ---- coefficient bank
  wire [K*WC-1:0] coef_re, coef_im; wire [NP*4-1:0] shifts;
  coefficient_bank #(.K(K), .NP(NP), .WC(WC)) u_bank (.clk(clk), .rst_n(rst_n), .wr_en(cb_we_a), .wr_idx(cb_idx), .wr_data(cb_data),
      .swap(swap_pulse), .coef_re(coef_re), .coef_im(coef_im), .shifts(shifts), .dirty(dirty));

  // ---- polynomial generator
  wire [NP*2*WB-1:0] terms; wire [4:0] sat_env_n, sat_basis_n;
  wire [LP-1:0] vin_poly;
  assign vin_poly[0] = in_valid;
  genvar g;
  generate for (g = 1; g < LP; g = g + 1) begin : VP assign vin_poly[g] = vp[g-1]; end endgenerate
  polynomial_generator #(.NP(NP), .WI(16), .WB(WB), .WE(21)) u_poly (.clk(clk), .rst_n(rst_n), .en(adv),
      .x_re($signed(in_data[15:0])), .x_im($signed(in_data[31:16])), .vin(vin_poly), .terms(terms), .sat_env_n(sat_env_n), .sat_basis_n(sat_basis_n));
  wire poly_valid = vp[LP-1];

  // ---- delay lines (one per order) and complex multipliers (one per tap)
  wire [K*WPS-1:0] prod_re, prod_im;
  generate
    for (g = 0; g < NP; g = g + 1) begin : ORD
      wire [M*2*WB-1:0] taps;
      delay_line #(.W(2*WB), .M(M)) u_dl (.clk(clk), .rst_n(rst_n), .en(adv & poly_valid), .clr(flush_pulse),
                                          .din({terms[g*2*WB + WB +: WB], terms[g*2*WB +: WB]}), .taps(taps));
      genvar m;
      for (m = 0; m < M; m = m + 1) begin : TAP
        wire signed [WPS-1:0] pr, pi;
        complex_multiplier #(.WA(WB), .WB(WC), .SMAX(SMAX)) u_cm (.clk(clk), .en(adv),
          .ar($signed(taps[m*2*WB +: WB])), .ai($signed(taps[m*2*WB + WB +: WB])),
          .br($signed(coef_re[(g*M+m)*WC +: WC])), .bi($signed(coef_im[(g*M+m)*WC +: WC])),
          .sh(shifts[g*4 +: 4]), .pr(pr), .pi(pi));
        assign prod_re[(g*M+m)*WPS +: WPS] = pr;
        assign prod_im[(g*M+m)*WPS +: WPS] = pi;
      end
    end
  endgenerate

  // ---- adder trees
  wire signed [WACC-1:0] acc_re, acc_im;
  accumulator #(.K(K), .W(WPS), .CL(CL)) u_acc_r (.clk(clk), .en(adv), .din(prod_re), .dout(acc_re));
  accumulator #(.K(K), .W(WPS), .CL(CL)) u_acc_i (.clk(clk), .en(adv), .din(prod_im), .dout(acc_im));

  // ---- round / saturate to Q1.15
  wire signed [15:0] o_re, o_im; wire s_re, s_im;
  reg signed [WACC-1:0] acc_re_q, acc_im_q;                 // register between adder tree and round/saturate (timing)
  always @(posedge clk) if (adv) begin acc_re_q <= acc_re; acc_im_q <= acc_im; end
  saturation_rounding #(.WIN(WACC), .SHIFT(17), .WOUT(16)) u_or (.din(acc_re_q), .dout(o_re), .sat(s_re));
  saturation_rounding #(.WIN(WACC), .SHIFT(17), .WOUT(16)) u_oi (.din(acc_im_q), .dout(o_im), .sat(s_im));
  reg [31:0] res_q;
  always @(posedge clk) if (!rst_n) res_q <= 0; else if (adv) res_q <= {o_im, o_re};
  assign res_data = res_q;
  // valid of data sitting in acc_q (input of the round/saturate stage) = vp[LP+2+CL]
  wire tree_valid = vp[LP+2+CL];
  wire [1:0] out_n = (adv & tree_valid) ? ({1'b0, s_re} + {1'b0, s_im}) : 2'd0;

  status_registers u_status (.clk(clk), .rst_n(rst_n), .clear(clr_req), .env_n(sat_env_n), .basis_n(sat_basis_n), .out_n(out_n),
      .sample_out(m_axis_tvalid & m_axis_tready), .swap_pulse(swap_pulse), .stall_event(stall_event), .dirty(dirty), .running(run_en),
      .c_env(st_env), .c_basis(st_basis), .c_out(st_out), .c_samples(st_samples), .c_swaps(st_swaps), .status(st_status));

  alignment_unit #(.W(32), .AW(6)) u_align (.clk(clk), .rst_n(rst_n), .valid_in(fb_valid), .din(fb_data), .delay(align_delay), .valid_out(fb_valid_o), .dout(fb_data_o));
endmodule
