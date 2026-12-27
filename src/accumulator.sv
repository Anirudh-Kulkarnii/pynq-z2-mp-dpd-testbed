// Pipelined binary adder tree over K signed inputs of width W, one register level per tree level. Latency = ceil(log2 K).
module accumulator #(parameter integer K = 20, parameter integer W = 45, parameter integer CL = 5) (
  input  wire clk, en,
  input  wire [K*W-1:0] din,
  output wire signed [W+CL-1:0] dout
);
  localparam integer WO = W + CL;
  function integer nl(input integer lv);
    integer j, n;
    begin n = K; for (j = 1; j <= lv; j = j + 1) n = (n + 1) / 2; nl = n; end
  endfunction
  genvar l, i;
  generate
    for (l = 1; l <= CL; l = l + 1) begin : LVL
      localparam integer NC = nl(l);
      localparam integer NP_ = nl(l-1);
      for (i = 0; i < NC; i = i + 1) begin : E
        reg signed [WO-1:0] q;
        wire signed [WO-1:0] a, b;
        if (l == 1) begin : L1
          assign a = $signed(din[(2*i)*W +: W]);
          if (2*i+1 < K) begin : B1 assign b = $signed(din[(2*i+1)*W +: W]); end
          else begin : B0 assign b = {WO{1'b0}}; end
        end else begin : LN
          assign a = LVL[l-1].E[2*i].q;
          if (2*i+1 < NP_) begin : B1 assign b = LVL[l-1].E[2*i+1].q; end
          else begin : B0 assign b = {WO{1'b0}}; end
        end
        always @(posedge clk) if (en) q <= a + b;
      end
    end
  endgenerate
  assign dout = LVL[CL].E[0].q;
endmodule
