// 2-stage pipelined complex multiply a*b, then left shift by sh (per-order coefficient scaling). Latency 2.
module complex_multiplier #(parameter integer WA = 18, parameter integer WB = 18, parameter integer SMAX = 8) (
  input  wire clk, en,
  input  wire signed [WA-1:0] ar, ai,
  input  wire signed [WB-1:0] br, bi,
  input  wire [3:0] sh,
  output reg  signed [WA+WB+SMAX:0] pr, pi
);
  reg signed [WA+WB-1:0] rr, ii, ri, ir;
  reg [3:0] sh_q;
  wire signed [WA+WB:0] dre = rr - ii;
  wire signed [WA+WB:0] dim = ri + ir;
  wire signed [WA+WB+SMAX:0] ere = dre;
  wire signed [WA+WB+SMAX:0] eim = dim;
  always @(posedge clk) if (en) begin
    rr <= ar * br; ii <= ai * bi; ri <= ar * bi; ir <= ai * br; sh_q <= sh;
    pr <= ere <<< sh_q; pi <= eim <<< sh_q;
  end
endmodule
