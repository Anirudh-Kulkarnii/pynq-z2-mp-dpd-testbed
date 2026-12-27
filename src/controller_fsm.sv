// Run/drain controller and swap sequencer.
module controller_fsm (
  input  wire clk, rst_n,
  input  wire ctrl_enable, swap_req, flush_req, pipe_empty, adv,
  output wire run_en,
  output reg  swap_pulse, flush_pulse,
  output reg  [1:0] state
);
  localparam [1:0] S_IDLE = 2'd0, S_RUN = 2'd1, S_DRAIN = 2'd2;
  reg swap_pend;
  assign run_en = (state == S_RUN);
  always @(posedge clk) begin
    if (!rst_n) begin state <= S_IDLE; swap_pend <= 1'b0; swap_pulse <= 1'b0; flush_pulse <= 1'b0; end
    else begin
      swap_pulse <= 1'b0; flush_pulse <= 1'b0;
      if (swap_req) swap_pend <= 1'b1;
      if (swap_pend && adv) begin swap_pulse <= 1'b1; swap_pend <= 1'b0; end   // swap only on a cycle where the pipeline advances
      if (flush_req) flush_pulse <= 1'b1;
      case (state)
        S_IDLE:  if (ctrl_enable) state <= S_RUN;
        S_RUN:   if (!ctrl_enable) state <= S_DRAIN;
        S_DRAIN: if (pipe_empty) state <= S_IDLE;
        default: state <= S_IDLE;
      endcase
    end
  end
endmodule
