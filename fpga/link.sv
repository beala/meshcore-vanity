`default_nettype none
module link_bridge(input wire clk, locked, tck, ce, shifting, tdi, output wire tdo);
    // ER1 scans are LSB first. A leading marker and trailing padding
    // accommodate the registered TDI path. Accept one command per scan.
    logic [71:0] scan = 0;
    logic [63:0] rx = 0;
    logic [47:0] payload = 0;
    logic request = 0, write_cmd = 0, accepted = 0;
    wire busy;
    logic [2:0] lock_sync = 0;
    always_ff @(posedge clk) lock_sync <= {lock_sync[1:0], locked};
    wire ready = lock_sync[2];
    wire [62:0] data;
    logic [63:0] sample = 0, result = 0;
    always_ff @(negedge tck) begin
        // Only busy is significant until the core has drained. Read addresses
        // stay constant from the command scan through the following reply.
        sample <= {busy, data};
        result <= sample;
        if (ce && !shifting) begin
            scan <= {!ready ? 8'h00 : 8'hA5, result};
            rx <= 0;
            accepted <= 0;
        end else if (ce && shifting) begin
            scan <= scan >> 1;
            rx <= {tdi, rx[63:1]};
            if (!accepted && rx[7:0] == 8'hD3 && (rx[63:56] == "W" || rx[63:56] == "R")) begin
                accepted <= 1;
                payload <= rx[55:8];
                write_cmd <= rx[63:56] == "W";
                request <= !request;
            end
        end
    end
    assign tdo = scan[0];

    // Bundled data is held until the next scan, many clk cycles later.
    logic [2:0] sync = 0;
    logic [8:0] addr = 0;
    wire strobe = sync[2] != sync[1];
    always_ff @(posedge clk) begin
        sync <= {sync[1:0], request};
        if (strobe && !write_cmd) addr <= payload[40:32];
    end
    core engine (
        .clk(clk), .wr(ready && strobe && write_cmd), .wr_addr(payload[47:32]),
        .wr_data(payload[31:0]), .rd_addr(addr), .rd_data(data), .busy(busy));
endmodule
`default_nettype wire
