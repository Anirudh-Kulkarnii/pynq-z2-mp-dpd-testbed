`timescale 1ns/1ps
// Unit tests. Vector-driven (Python golden): saturation_rounding, complex_multiplier, polynomial_generator.
// Directed / self-consistency: delay_line, accumulator (reference = behavioural sum), alignment_unit, coefficient_bank, controller_fsm.
module tb_units;
  reg clk = 0; always #5 clk = ~clk; reg rst_n = 0;
  integer fails = 0, i, n;
  // ---------------- saturation_rounding
  reg [38:0] sat_in [0:3999]; reg [18:0] sat_exp [0:3999];
  reg signed [38:0] sdin; wire signed [17:0] sdout; wire ssat;
  saturation_rounding #(.WIN(39), .SHIFT(18), .WOUT(18)) u_sr (.din(sdin), .dout(sdout), .sat(ssat));
  // ---------------- complex_multiplier
  reg [75:0] cm_in2 [0:2999]; reg [89:0] cm_exp [0:2999];   // in: ar,ai,br,bi (18b) + sh(4b) = 76 bits; exp: pr,pi (45b each)
  reg signed [17:0] ar, ai, br, bi; reg [3:0] shq; wire signed [44:0] cpr, cpi;
  complex_multiplier #(.WA(18), .WB(18), .SMAX(8)) u_cm (.clk(clk), .en(1'b1), .ar(ar), .ai(ai), .br(br), .bi(bi), .sh(shq), .pr(cpr), .pi(cpi));
  // ---------------- polynomial_generator
  reg [31:0] pin [0:1999]; reg [35:0] pt1 [0:1999], pt3 [0:1999], pt5 [0:1999], pt7 [0:1999];
  reg signed [15:0] px_re, px_im; reg [7:0] pvin; wire [4*36-1:0] pterms; wire [4:0] pse, psb;
  polynomial_generator #(.NP(4)) u_poly (.clk(clk), .rst_n(rst_n), .en(1'b1), .x_re(px_re), .x_im(px_im), .vin(pvin), .terms(pterms), .sat_env_n(pse), .sat_basis_n(psb));
  // ---------------- delay_line
  reg [7:0] dl_in; reg dl_en, dl_clr; wire [5*8-1:0] dl_taps;
  delay_line #(.W(8), .M(5)) u_dl (.clk(clk), .rst_n(rst_n), .en(dl_en), .clr(dl_clr), .din(dl_in), .taps(dl_taps));
  // ---------------- accumulator (K=20, W=16)
  reg [20*16-1:0] acc_in; wire signed [20:0] acc_out; reg signed [20:0] acc_ref [0:7];
  accumulator #(.K(20), .W(16), .CL(5)) u_acc (.clk(clk), .en(1'b1), .din(acc_in), .dout(acc_out));
  // ---------------- alignment_unit
  reg al_v; reg [31:0] al_d; reg [5:0] al_delay; wire al_vo; wire [31:0] al_do;
  alignment_unit #(.W(32), .AW(6)) u_al (.clk(clk), .rst_n(rst_n), .valid_in(al_v), .din(al_d), .delay(al_delay), .valid_out(al_vo), .dout(al_do));
  // ---------------- coefficient_bank
  reg cb_we; reg [7:0] cb_idx; reg [31:0] cb_data; reg cb_swap; wire [20*18-1:0] cb_re, cb_im; wire [15:0] cb_sh; wire cb_dirty;
  coefficient_bank #(.K(20), .NP(4), .WC(18)) u_cb (.clk(clk), .rst_n(rst_n), .wr_en(cb_we), .wr_idx(cb_idx), .wr_data(cb_data), .swap(cb_swap), .coef_re(cb_re), .coef_im(cb_im), .shifts(cb_sh), .dirty(cb_dirty));
  // ---------------- controller_fsm
  reg f_en, f_swap, f_flush, f_empty, f_adv; wire f_run, f_sp, f_fp; wire [1:0] f_st;
  controller_fsm u_fsm (.clk(clk), .rst_n(rst_n), .ctrl_enable(f_en), .swap_req(f_swap), .flush_req(f_flush), .pipe_empty(f_empty), .adv(f_adv), .run_en(f_run), .swap_pulse(f_sp), .flush_pulse(f_fp), .state(f_st));

  task check(input ok, input [255:0] what); begin if (!ok) begin fails = fails + 1; $display("  FAIL: %0s", what); end end endtask
  task tick; begin @(posedge clk); #1; end endtask      // inputs are driven 1 ns after the edge: no TB/DUT race
  integer nbad, k, w, q, m2; reg signed [20:0] refq [0:15];
  initial begin
    $readmemh("test/vectors/sat_in.hex", sat_in); $readmemh("test/vectors/sat_exp.hex", sat_exp);
    $readmemh("test/vectors/cm_in.hex", cm_in2); $readmemh("test/vectors/cm_exp.hex", cm_exp);
    $readmemh("test/vectors/poly_in.hex", pin); $readmemh("test/vectors/poly_t1.hex", pt1); $readmemh("test/vectors/poly_t3.hex", pt3);
    $readmemh("test/vectors/poly_t5.hex", pt5); $readmemh("test/vectors/poly_t7.hex", pt7);
    dl_en = 0; dl_clr = 0; dl_in = 0; acc_in = 0; al_v = 0; al_d = 0; al_delay = 0; cb_we = 0; cb_idx = 0; cb_data = 0; cb_swap = 0;
    f_en = 0; f_swap = 0; f_flush = 0; f_empty = 1; f_adv = 1; pvin = 8'b0; px_re = 0; px_im = 0; ar = 0; ai = 0; br = 0; bi = 0; shq = 0; sdin = 0;
    repeat (4) tick; rst_n = 1; repeat (2) tick;
    // ---- saturation_rounding (combinational)
    nbad = 0; for (i = 0; i < 4000; i = i + 1) begin sdin = sat_in[i]; #1; if ({sdout, ssat} !== sat_exp[i]) nbad = nbad + 1; end
    $display("UNIT saturation_rounding: 4000 vectors (random + corners), mismatches %0d", nbad); check(nbad == 0, "saturation_rounding");
    // ---- complex_multiplier (2 register stages)
    nbad = 0; for (i = 0; i < 3003; i = i + 1) begin
      if (i < 3000) {ar, ai, br, bi, shq} = cm_in2[i]; tick;
      if (i >= 1 && i < 3001) if ({cpr, cpi} !== cm_exp[i-1]) nbad = nbad + 1;
    end
    $display("UNIT complex_multiplier: 3000 vectors, mismatches %0d", nbad); check(nbad == 0, "complex_multiplier");
    // ---- polynomial_generator (8 register stages), all orders vs Python bit-true terms
    nbad = 0; for (i = 0; i < 2008; i = i + 1) begin
      if (i < 2000) begin px_re = pin[i][15:0]; px_im = pin[i][31:16]; end tick;
      if (i >= 7 && i < 2007) if (pterms[0*36 +: 36] !== pt1[i-7] || pterms[1*36 +: 36] !== pt3[i-7] || pterms[2*36 +: 36] !== pt5[i-7] || pterms[3*36 +: 36] !== pt7[i-7]) nbad = nbad + 1;
    end
    $display("UNIT polynomial_generator: 2000 samples x 4 orders (t1,t3,t5,t7), mismatches %0d", nbad); check(nbad == 0, "polynomial_generator");
    // ---- delay_line
    dl_clr = 1; tick; dl_clr = 0; dl_en = 1; for (i = 1; i <= 6; i = i + 1) begin dl_in = i; tick; end dl_in = 7; #1;
    check(dl_taps[7:0] === 8'd7 && dl_taps[15:8] === 8'd6 && dl_taps[23:16] === 8'd5 && dl_taps[31:24] === 8'd4 && dl_taps[39:32] === 8'd3, "delay_line taps");
    dl_en = 0; dl_in = 99; tick; check(dl_taps[15:8] === 8'd6 && dl_taps[7:0] === 8'd99, "delay_line holds history when en=0");
    dl_clr = 1; tick; dl_clr = 0; check(dl_taps[39:8] === 32'd0, "delay_line clr");
    $display("UNIT delay_line: tap order, enable gating, clear checked");
    // ---- accumulator (5 register stages) vs behavioural sum (self-consistency reference)
    nbad = 0; for (q = 0; q < 20; q = q + 1) begin
      refq[q % 16] = 0; for (m2 = 0; m2 < 20; m2 = m2 + 1) begin w = $urandom_range(0, 65535); acc_in[m2*16 +: 16] = w[15:0]; refq[q % 16] = refq[q % 16] + $signed(w[15:0]); end
      tick; if (q >= 4) if (acc_out !== refq[(q-4) % 16]) nbad = nbad + 1;
    end
    $display("UNIT accumulator (K=20, 5 stages): 16 random sums vs behavioural reference, mismatches %0d", nbad); check(nbad == 0, "accumulator");
    // ---- alignment_unit: dout[n] = din[n-delay]
    al_delay = 6'd7; al_v = 1; nbad = 0;
    for (i = 0; i < 100; i = i + 1) begin al_d = 32'h1000 + i; tick; if (i >= 8) if (al_do !== 32'h1000 + i - 7) nbad = nbad + 1; end
    al_delay = 6'd0; for (i = 0; i < 10; i = i + 1) begin al_d = 32'h2000 + i; tick; if (al_do !== 32'h2000 + i) nbad = nbad + 1; end
    al_v = 0; $display("UNIT alignment_unit: integer delay 7 and 0 checked, mismatches %0d", nbad); check(nbad == 0, "alignment_unit");
    // ---- coefficient_bank
    check(cb_re[17:0] === 18'h08000 && cb_re[35:18] === 18'd0 && cb_im === 0 && cb_sh === 0, "bank reset identity");
    cb_we = 1; cb_idx = 8'd2; cb_data = 32'h00012345; tick; cb_we = 0; tick;
    check(cb_re[35:18] === 18'd0 && cb_dirty === 1'b1, "bank shadow write hidden until swap");
    cb_swap = 1; tick; cb_swap = 0; tick;
    check(cb_re[35:18] === 18'h12345 && cb_dirty === 1'b0, "bank swap publishes shadow");
    $display("UNIT coefficient_bank: reset identity, shadow isolation, swap checked");
    // ---- controller_fsm
    f_adv = 0; f_swap = 1; tick; f_swap = 0; repeat (3) tick; check(f_sp === 1'b0, "swap deferred while pipeline stalled");
    f_adv = 1; tick; check(f_sp === 1'b1, "swap fires when adv"); tick;
    f_en = 1; repeat (2) tick; check(f_st === 2'd1 && f_run === 1'b1, "fsm RUN");
    f_en = 0; f_empty = 0; repeat (2) tick; check(f_st === 2'd2 && f_run === 1'b0, "fsm DRAIN");
    f_empty = 1; repeat (2) tick; check(f_st === 2'd0, "fsm IDLE");
    $display("UNIT controller_fsm: state sequence and swap gating checked");
    if (fails == 0) $display("TB_UNITS RESULT PASS"); else $display("TB_UNITS RESULT FAIL (%0d failing checks)", fails);
    $finish;
  end
endmodule
