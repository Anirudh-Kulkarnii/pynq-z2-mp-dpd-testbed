// Round-half-up arithmetic right shift followed by saturation. Combinational.
module saturation_rounding #(parameter integer WIN = 39, parameter integer SHIFT = 18, parameter integer WOUT = 18) (
  input  wire signed [WIN-1:0]  din,
  output wire signed [WOUT-1:0] dout,
  output wire                   sat
);
  localparam signed [WIN:0] RND = (SHIFT > 0) ? (1 << (SHIFT-1)) : 0;
  localparam signed [WIN:0] MAXV = (1 << (WOUT-1)) - 1;
  localparam signed [WIN:0] MINV = -(1 << (WOUT-1));
  wire signed [WIN:0] sum = $signed({din[WIN-1], din}) + RND;
  wire signed [WIN:0] shd = sum >>> SHIFT;
  wire hi = (shd > MAXV);
  wire lo = (shd < MINV);
  assign sat  = hi | lo;
  assign dout = hi ? MAXV[WOUT-1:0] : (lo ? MINV[WOUT-1:0] : shd[WOUT-1:0]);
endmodule
