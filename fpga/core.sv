// Two independent centers, one common static issue schedule.
module lane(input wire clk, issue, clear, load, input wire [9:0] address,
            input wire [254:0] upload, mask, target,
            input wire [32:0] ins, output logic [191:0] hits=0,
            output logic [254:0] checkpoint);
    logic [254:0] mem[0:1023];
    initial $readmemh("table.hex",mem);
    logic [254:0] rd, prior, a, b;
    logic [9:0] second;
    logic [2:0] valid=0;
    logic [12:0] cmd[0:2];
    wire [2:0] op=cmd[2][12:10];
    wire [9:0] dst=cmd[2][9:0];
    wire [254:0] value;
    wire done;
    field alu(clk,valid[2] && op<3,op[1:0],a,b,done,value);
    logic [9:0] pipe[0:26];
    logic [254:0] delta;
    logic [7:0] index;
    logic test=0;
    logic [15:0] diff;
    logic [7:0] pos;
    logic score=0;
    integer i;
    always_ff @(posedge clk) begin
        // Single RAM read port, first operand at issue, second next cycle.
        second <= ins[9:0];
        rd <= mem[issue ? ins[19:10] : second];
        prior <= rd;
        a <= prior;
        b <= rd;
        valid <= {valid[1:0],issue};
        cmd[0] <= ins[32:20];
        cmd[1] <= cmd[0];
        cmd[2] <= cmd[1];
        // Schedule guarantees no writeback collisions.
        pipe[0] <= dst;
        for (i=1;i<27;i=i+1)
            pipe[i] <= (i==18 && valid[2] && (op==1 || op==2)) ? dst : pipe[i-1];
        if (done || load) mem[load ? address : pipe[26]] <= load ? upload : value;
        test <= valid[2] && op==3;
        index <= dst[7:0];
        delta <= ((a^target)&mask) | {254'b0,a[7:0]==0 || a[7:0]==255};
        if (valid[2] && op==3 && dst==0) checkpoint <= a;
        for (i=0;i<15;i=i+1) diff[i] <= |delta[17*i+:17];
        diff[15] <= 0;
        pos <= index;
        score <= test;
        if (clear) hits <= 0;
        else if (score) hits[pos] <= diff==0;
    end
endmodule

module core(input wire clk,wr, input wire [15:0] wr_addr, input wire [31:0] wr_data,
            input wire [8:0] rd_addr, output logic [62:0] rd_data, output logic busy=0);
    logic [38:0] rom[0:2047];
    initial $readmemh("program.hex",rom);
    logic [10:0] pc=0;
    logic [38:0] ins, fetched;
    logic [255:0] upload,mask,target;
    logic [31:0] tag,limit,batches;
    logic [62:0] cycles;
    logic [5:0] delay_count;
    wire issue=busy && delay_count==0;
    wire [383:0] hits;
    wire [511:0] last;
    wire clear=!busy && wr && wr_addr==5;
    for(genvar g=0;g<2;g=g+1) begin: engines
        assign last[256*g+255]=0;
        lane engine(clk,issue,clear,!busy && wr && wr_addr==1 && wr_data[10]==g,
                    wr_data[9:0],upload[254:0],mask[254:0],target[254:0],ins[32:0],
                    hits[192*g+:192],last[256*g+:255]);
    end
    logic [23:0] any_hits;
    logic found;
    wire [31:0] remaining=limit-batches;
    always_ff @(posedge clk) begin
        fetched <= rom[pc];
        ins <= fetched;
        for(integer i=0;i<24;i=i+1) any_hits[i] <= |hits[i*16+:16];
        found <= |any_hits;
        if (!busy && wr) begin
            case(wr_addr)
                0: upload <= {upload[223:0],wr_data};
                2: target <= upload;
                3: mask <= upload;
                4: tag <= wr_data;
                5: if (wr_data!=0) begin
                    busy <= 1;
                    limit <= wr_data;
                    batches <= 0;
                    cycles <= 0;
                    pc <= 0;
                    delay_count <= 2;
                end
                default: ;
            endcase
        end
        if (busy) begin
            cycles <= cycles+1;
            if (issue) begin
                if (ins[32:30]==4) begin
                    batches <= remaining<=12 ? limit : batches+12;
                    if (found || remaining<=12) busy <= 0;
                    pc <= 0;
                    delay_count <= 2;
                end else begin
                    pc <= pc+1;
                    delay_count <= ins[38:33];
                end
            end else delay_count <= delay_count-1;
        end
        case(rd_addr)
            0: rd_data <= {31'b0,tag};
            1: rd_data <= {31'b0,batches};
            2: rd_data <= 0;
            3: rd_data <= cycles;
            default: if (rd_addr<16) rd_data <= {31'b0,hits[rd_addr[3:0]*32-128+:32]};
                     else rd_data <= {31'b0,last[rd_addr[3:0]*32+:32]};
        endcase
    end
endmodule
