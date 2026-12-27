// M-tap delay line. taps[0] = din (combinational), taps[m] = din delayed by m accepted samples. clr zeroes history.
module delay_line #(parameter integer W = 36, parameter integer M = 5) (
  input  wire clk, rst_n, en, clr,
  input  wire [W-1:0] din,
  output wire [M*W-1:0] taps
);
  reg [W*(M-1)-1:0] sr;
  always @(posedge clk) begin
    if (!rst_n || clr) sr <= {(W*(M-1)){1'b0}};
    else if (en) sr <= (M > 2) ? {sr[W*(M-2)-1:0], din} : din;
  end
  assign taps = {sr, din};
endmodule
