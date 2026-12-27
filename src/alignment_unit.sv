// Feedback-path integer-sample alignment: dout[n] = din[n - delay]. Fractional delay and phase are estimated/compensated in software
// (this unit only removes the integer part). Latency 1. Depth MAXD must be a power of two.
module alignment_unit #(parameter integer W = 32, parameter integer AW = 6) (
  input  wire clk, rst_n,
  input  wire valid_in,
  input  wire [W-1:0] din,
  input  wire [AW-1:0] delay,
  output reg  valid_out,
  output reg  [W-1:0] dout
);
  reg [W-1:0] mem [0:(1<<AW)-1];
  reg [AW-1:0] wp;
  wire [AW-1:0] rp = wp - delay;
  always @(posedge clk) begin
    if (!rst_n) begin wp <= {AW{1'b0}}; valid_out <= 1'b0; dout <= {W{1'b0}}; end
    else begin
      valid_out <= valid_in;
      if (valid_in) begin
        mem[wp] <= din; wp <= wp + 1'b1;
        dout <= (delay == 0) ? din : mem[rp];
      end
    end
  end
endmodule
