// MP basis terms t_p = x|x|^(p-1), p = 1,3,5,.. (NP orders). Timing-driven pipeline, 2*NP stages (latency 2*NP):
//   stage 0: register x and m2 = |x|^2 (raw, 33b)                     -> DSP multiply absorbs its output register
//   stage 1: env = sat(round(m2 >> 12)) (Q2.18), t1 = x<<2 (Q1.17)
//   stage 2s   (s=1..NP-1): product registers pr = t_{2s-1} * env     (39b)
//   stage 2s+1 (s=1..NP-1): t_{2s+1} = sat(round(pr >> 18))
// Arithmetic is identical to the earlier 1-cycle-per-order version (bit-true); only the register placement changed.
// vin[n] = valid of the sample at the INPUT of stage n (n = 0 .. 2*NP-1).
module polynomial_generator #(parameter integer NP = 4, parameter integer WI = 16, parameter integer WB = 18, parameter integer WE = 21) (
  input  wire clk, rst_n, en,
  input  wire signed [WI-1:0] x_re, x_im,
  input  wire [2*NP-1:0]      vin,
  output wire [NP*2*WB-1:0]   terms,      // per order o: [o*2*WB +: WB] = re, [o*2*WB+WB +: WB] = im
  output wire [4:0]           sat_env_n,
  output wire [4:0]           sat_basis_n
);
  localparam integer FRAC_IN = 15, FRAC_B = 17, FRAC_E = 18, WP = WB + WE;
  // ---- stage 0
  reg signed [WI-1:0] xr0, xi0; reg signed [2*WI:0] m2q;
  always @(posedge clk) if (en) begin xr0 <= x_re; xi0 <= x_im; m2q <= x_re * x_re + x_im * x_im; end
  // ---- stage 1
  wire signed [WE-1:0] env0; wire env_sat;
  saturation_rounding #(.WIN(2*WI+1), .SHIFT(2*FRAC_IN-FRAC_E), .WOUT(WE)) u_env (.din(m2q), .dout(env0), .sat(env_sat));
  assign sat_env_n = {4'b0, (vin[1] & en & env_sat)};
  reg signed [WE-1:0] e1; reg signed [WB-1:0] t1r, t1i;
  always @(posedge clk) if (en) begin e1 <= env0; t1r <= $signed(xr0) <<< (FRAC_B - FRAC_IN); t1i <= $signed(xi0) <<< (FRAC_B - FRAC_IN); end
  // ---- orders 3..: stage pair (P, R). Carried data: env and all lower-order terms.
  genvar s, o;
  generate
    for (s = 1; s < NP; s = s + 1) begin : S
      // input to the pair: previous R-stage outputs (for s==1: stage-1 regs)
      wire signed [WE-1:0] e_in;  wire signed [WB-1:0] a_re, a_im;
      if (s == 1) begin : I1
        assign e_in = e1; assign a_re = t1r; assign a_im = t1i;
      end else begin : IN
        assign e_in = S[s-1].eR; assign a_re = S[s-1].O[s-1].r; assign a_im = S[s-1].O[s-1].i;
      end
      // P stage
      reg signed [WE-1:0] eP; reg signed [WP-1:0] pr, pi;
      always @(posedge clk) if (en) begin eP <= e_in; pr <= a_re * e_in; pi <= a_im * e_in; end
      for (o = 0; o < s; o = o + 1) begin : OP   // lower orders pass through P
        reg signed [WB-1:0] r, i;
        wire signed [WB-1:0] sr, si;
        if (s == 1) begin : F  assign sr = t1r; assign si = t1i; end
        else        begin : G  assign sr = S[s-1].O[o].r; assign si = S[s-1].O[o].i; end
        always @(posedge clk) if (en) begin r <= sr; i <= si; end
      end
      // R stage
      wire signed [WB-1:0] nr, ni; wire sat_r, sat_i;
      saturation_rounding #(.WIN(WP), .SHIFT(FRAC_E), .WOUT(WB)) u_r (.din(pr), .dout(nr), .sat(sat_r));
      saturation_rounding #(.WIN(WP), .SHIFT(FRAC_E), .WOUT(WB)) u_i (.din(pi), .dout(ni), .sat(sat_i));
      reg signed [WE-1:0] eR;
      for (o = 0; o <= s; o = o + 1) begin : O
        reg signed [WB-1:0] r, i;
        if (o == s) begin : N  always @(posedge clk) if (en) begin r <= nr; i <= ni; end end
        else begin : C         always @(posedge clk) if (en) begin r <= S[s].OP[o].r; i <= S[s].OP[o].i; end end
      end
      always @(posedge clk) if (en) eR <= eP;
    end
    for (s = 1; s < NP; s = s + 1) begin : CNT
      wire [1:0] n = (vin[2*s+1] & en) ? ({1'b0, S[s].sat_r} + {1'b0, S[s].sat_i}) : 2'd0;
      wire [4:0] a;
      if (s == 1) begin : A1 assign a = {3'b0, n}; end
      else begin : AN assign a = CNT[s-1].a + {3'b0, n}; end
    end
    if (NP > 1) begin : SB
      assign sat_basis_n = CNT[NP-1].a;
      for (o = 0; o < NP; o = o + 1) begin : OUT
        assign terms[o*2*WB +: WB]      = S[NP-1].O[o].r;
        assign terms[o*2*WB + WB +: WB] = S[NP-1].O[o].i;
      end
    end else begin : SB0
      assign sat_basis_n = 5'd0;
      assign terms = {t1i, t1r};
    end
  endgenerate
endmodule
