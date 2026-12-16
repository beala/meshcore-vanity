`default_nettype none
module board (
    input wire clk,
    output wire led_green, trx_sw_a, trx_sw_b, rx_sw_a, rx_sw_b,
    output wire m_cs, m_sclk, m_din, mr_cs, mr_sclk, mr_din
);
    // Both switches select RF2. Keep MAX2850 in the standby state
    // established by the factory image before reconfiguration.
    assign {trx_sw_a, trx_sw_b, rx_sw_a, rx_sw_b} = 4'b0000;
    assign {m_cs, m_sclk, m_din} = 3'b100;
    assign {mr_cs, mr_sclk, mr_din} = 3'b100;

    logic [31:0] ticks = 0;
    always_ff @(posedge clk) begin
        ticks <= ticks + 1'b1;
    end
    assign led_green = ticks[24];

    wire tck, capture_enable, shifting;
    wire tdi, tdo;
    wire fast_clk, locked;
    pll clock_gen(.clkin(clk), .clkout0(fast_clk), .locked(locked));
    link_bridge link(fast_clk, locked, tck, capture_enable, shifting, tdi, tdo);
    JTAGG tap(.JTCK(tck), .JCE1(capture_enable), .JSHIFT(shifting),
              .JTDI(tdi), .JTDO1(tdo), .JTDO2(1'b0));
endmodule
`default_nettype wire
