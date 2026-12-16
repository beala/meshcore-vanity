module core(input wire clk,wr, input wire [15:0] wr_addr, input wire [31:0] wr_data,
            input wire [8:0] rd_addr, output logic [62:0] rd_data, output logic busy=0);
    logic [26:0] rom[0:2047];
    initial $readmemh("program.hex",rom);
    logic [10:0] pc;
    logic [26:0] ins;
    wire [2:0] op=ins[26:24];
    wire [7:0] dst=ins[23:16];
    logic [254:0] mem[0:255];
    logic [254:0] a,b,ra,rb;
    logic [255:0] upload,mask,target,last;
    logic [31:0] tag,limit,batches,hits;
    logic [63:0] cycles;
    logic [2:0] state;
    wire done;
    wire [254:0] value;
    wire [255:0] encoded={a[0],b};
    wire match=(((encoded^target)&mask)==0) && b[7:0]!=0 && b[7:0]!=255;
    field alu(clk,busy && state==3 && op<3,op[1:0],a,b,done,value);
    always_ff @(posedge clk) begin
        ins <= rom[pc];
        ra <= mem[ins[15:8]];
        rb <= mem[ins[7:0]];
        a <= ra;
        b <= rb;
        if (done || (busy && state==3 && op==5) || (!busy && wr && wr_addr==1))
            mem[busy ? dst : wr_data[7:0]] <= busy ? (done ? value : a) : upload[254:0];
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
                    hits <= 0;
                    cycles <= 0;
                    pc <= 0;
                    state <= 0;
                end
                default: ;
            endcase
        end
        if (busy) begin
            cycles <= cycles+1;
            case(state)
                0,1,2: state <= state+1;
                3: if (op==4) begin
                    batches <= batches+1;
                    if (hits!=0 || batches+1==limit) busy <= 0;
                    pc <= 2;
                    state <= 0;
                end else if (op==5) begin
                    pc <= pc+1;
                    state <= 0;
                end else if (op==3) begin
                    hits[dst[4:0]] <= match;
                    last <= encoded;
                    pc <= pc+1;
                    state <= 0;
                end else state <= 4;
                default: if (done) begin
                    state <= 0;
                    pc <= pc+1;
                end
            endcase
        end
        case(rd_addr)
            0: rd_data <= {31'b0,tag};
            1: rd_data <= {31'b0,batches};
            2: rd_data <= {31'b0,hits};
            3: rd_data <= cycles[62:0];
            4,5,6,7,8,9,10,11: rd_data <= {31'b0,last[rd_addr[3:0]*32-128+:32]};
            default: rd_data <= 0;
        endcase
    end
endmodule
