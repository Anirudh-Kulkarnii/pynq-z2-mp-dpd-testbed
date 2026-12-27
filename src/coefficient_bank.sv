// Double-buffered coefficient store. Writes go to the shadow copy; `swap` copies shadow -> active in one cycle (atomic per sample).
// Word index: 2k = re(k), 2k+1 = im(k), 2K = packed shift nibbles (order i at bits [4i+:4]). Reset state = identity (a[p=1,m=0] = 1.0, shifts 0).
module coefficient_bank #(parameter integer K = 20, parameter integer NP = 4, parameter integer WC = 18) (
  input  wire clk, rst_n,
  input  wire wr_en,
  input  wire [7:0] wr_idx,
  input  wire [31:0] wr_data,
  input  wire swap,
  output wire [K*WC-1:0] coef_re, coef_im,
  output wire [NP*4-1:0] shifts,
  output reg  dirty
);
  localparam signed [WC-1:0] ONE = (1 << 15);
  reg [WC-1:0] sre [0:K-1];
  reg [WC-1:0] sim [0:K-1];
  reg [NP*4-1:0] ssh;
  reg [WC-1:0] are [0:K-1];
  reg [WC-1:0] aim [0:K-1];
  reg [NP*4-1:0] ash;
  integer n;
  always @(posedge clk) begin
    if (!rst_n) begin
      for (n = 0; n < K; n = n + 1) begin sre[n] <= (n == 0) ? ONE : {WC{1'b0}}; sim[n] <= {WC{1'b0}}; are[n] <= (n == 0) ? ONE : {WC{1'b0}}; aim[n] <= {WC{1'b0}}; end
      ssh <= {(NP*4){1'b0}}; ash <= {(NP*4){1'b0}}; dirty <= 1'b0;
    end else begin
      if (wr_en) begin
        if (wr_idx < 2*K) begin
          if (wr_idx[0]) sim[wr_idx >> 1] <= wr_data[WC-1:0]; else sre[wr_idx >> 1] <= wr_data[WC-1:0];
          dirty <= 1'b1;
        end else if (wr_idx == 2*K) begin ssh <= wr_data[NP*4-1:0]; dirty <= 1'b1; end
      end
      if (swap) begin
        for (n = 0; n < K; n = n + 1) begin are[n] <= sre[n]; aim[n] <= sim[n]; end
        ash <= ssh; dirty <= 1'b0;
      end
    end
  end
  genvar g;
  generate for (g = 0; g < K; g = g + 1) begin : O
    assign coef_re[g*WC +: WC] = are[g];
    assign coef_im[g*WC +: WC] = aim[g];
  end endgenerate
  assign shifts = ash;
endmodule
