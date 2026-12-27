// Complex-by-real fixed-point scaling used by each polynomial stage: out = sat(round(t * env >> SH)).
module fixed_point_unit #(parameter integer WT = 18, parameter integer WE = 21, parameter integer SH = 18) (
  input  wire signed [WT-1:0] t_re, t_im,
  input  wire signed [WE-1:0] env,
  output wire signed [WT-1:0] o_re, o_im,
  output wire                 sat_re, sat_im
);
  wire signed [WT+WE-1:0] pr = t_re * env;
  wire signed [WT+WE-1:0] pi = t_im * env;
  saturation_rounding #(.WIN(WT+WE), .SHIFT(SH), .WOUT(WT)) u_r (.din(pr), .dout(o_re), .sat(sat_re));
  saturation_rounding #(.WIN(WT+WE), .SHIFT(SH), .WOUT(WT)) u_i (.din(pi), .dout(o_im), .sat(sat_im));
endmodule
