// Saturation / throughput / swap counters and sticky flags (32-bit, saturating at 0xFFFFFFFF).
module status_registers (
  input  wire clk, rst_n, clear,
  input  wire [4:0] env_n, basis_n,
  input  wire [1:0] out_n,
  input  wire sample_out, swap_pulse, stall_event, dirty, running,
  output reg [31:0] c_env, c_basis, c_out, c_samples, c_swaps,
  output wire [31:0] status
);
  reg sticky_sat, sticky_stall;
  // increments are registered once (timing); counter values therefore lag the event by one cycle
  reg [4:0] env_q, basis_q; reg [1:0] out_q; reg smp_q, swp_q;
  always @(posedge clk) if (!rst_n || clear) begin env_q <= 0; basis_q <= 0; out_q <= 0; smp_q <= 0; swp_q <= 0; end
                        else begin env_q <= env_n; basis_q <= basis_n; out_q <= out_n; smp_q <= sample_out; swp_q <= swap_pulse; end
  // saturating add: no overflow -> a+b, else all-ones
  function [31:0] sadd(input [31:0] a, input [4:0] b);
    sadd = (a > 32'hFFFFFFFF - {27'b0, b}) ? 32'hFFFFFFFF : a + {27'b0, b};
  endfunction
  always @(posedge clk) begin
    if (!rst_n || clear) begin c_env <= 0; c_basis <= 0; c_out <= 0; c_samples <= 0; c_swaps <= 0; sticky_sat <= 0; sticky_stall <= 0; end
    else begin
      c_env <= sadd(c_env, env_q); c_basis <= sadd(c_basis, basis_q); c_out <= sadd(c_out, {3'b0, out_q});
      c_samples <= sadd(c_samples, {4'b0, smp_q}); c_swaps <= sadd(c_swaps, {4'b0, swp_q});
      if (env_q != 0 || basis_q != 0 || out_q != 0) sticky_sat <= 1'b1;
      if (stall_event) sticky_stall <= 1'b1;
    end
  end
  assign status = {28'b0, sticky_stall, sticky_sat, dirty, running};
endmodule
