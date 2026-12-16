// F_(2^255-19). Fifteen radix-2^17 lanes, one rotated row per cycle.
// op 0 multiply, 1 add, 2 subtract. All inputs and outputs canonical.
module field(input wire clk, start, input wire [1:0] op,
             input wire [254:0] a,b, output logic done=0, output logic [254:0] value);
    // One new multiply every 15 clocks. Adds share the output normalizer.
    logic [26:0] mult=0;
    logic [8:0] add=0;
    logic [42:0] raw[0:14], rows[0:14];
    logic [18:0] sum[0:14];
    logic [33:0] soft1[0:5],soft2[0:1];
    function automatic [33:0] group3(input [17:0] x,input [16:0] y,input integer off);
        integer j;
        begin
            group3=0;
            for (j=0;j<3;j=j+1)
                if (x[off+j]) group3=group3+({17'b0,y}<<(off+j));
        end
    endfunction
    logic [254:0] u,v;
    logic [14:0] wrap, delayed;
    logic [33:0] prod[0:14];
    logic [42:0] acc[0:14];
    logic [42:0] row[0:14];
    // Fold carries in parallel. After two passes each excess fits one bit.
    logic [30:0] t[0:14];
    logic [42:0] prev[0:14];
    logic [30:0] tprev[0:14];
    logic [17:0] w[0:14];
    logic [30:0] fold1;
    logic [17:0] fold2;
    wire [30:0] top1 = {5'b0,acc[14][42:17]};
    wire [17:0] top2 = {4'b0,t[14][30:17]};
    logic [254:0] digits;
    logic [14:0] genbits, prop;
    logic [17:0] plus19;
    // For disjoint generate and propagate masks, binary addition
    // propagates the incoming generates through runs of all-one limbs.
    function automatic [15:0] carries(input [14:0] g, input [14:0] p);
        carries = ({g,1'b0}+{1'b0,p}) ^ {1'b0,p};
    endfunction
    wire [15:0] normal = carries(genbits,prop);
    wire [15:0] reduced = carries({genbits[14:1],plus19[17]},{prop[14:1],1'b0});
    logic [14:0] inc;
    logic [254:0] selected;
    integer k;
    always_ff @(posedge clk) begin
        mult <= {mult[25:0],start && op==0};
        add <= {add[7:0],start && op!=0};
        done <= mult[25] || add[7];
        if (start && op==0) begin
            u <= a;
            v <= b;
            wrap <= 0;
        end else begin
            u <= u>>17;
            v <= {v[237:0],v[254:238]};
            wrap <= {wrap[13:0],1'b1};
        end
        delayed <= wrap;
        // One LUT multiplier lets two engines fit the 28 physical DSPs.
        for(k=0;k<6;k=k+1) soft1[k]<=group3({1'b0,u[16:0]},v[254:238],3*k);
        soft2[0]<=soft1[0]+soft1[1]+soft1[2];
        soft2[1]<=soft1[3]+soft1[4]+soft1[5];
        for (k=0;k<15;k=k+1) begin
            prod[k] <= u[16:0]*v[17*k+:17];
            row[k] <= delayed[k] ? ({9'b0,prod[k]}<<4)+({9'b0,prod[k]}<<1)+{9'b0,prod[k]} : {9'b0,prod[k]};
            rows[k] <= k==14 ? {9'b0,soft2[0]+soft2[1]} : row[k];
            raw[k] <= (mult[3] ? 43'b0 : raw[k])+rows[k];
            sum[k] <= op==1 ? {2'b0,a[17*k+:17]}+{2'b0,b[17*k+:17]} :
                {2'b0,a[17*k+:17]}+(k==0 ? 19'd262106 : 19'd262142)-{2'b0,b[17*k+:17]};
            acc[k] <= add[0] ? {24'b0,sum[k]} : raw[k];
            prev[k] <= acc[k];
            tprev[k] <= t[k];
            t[k] <= {14'b0,prev[k][16:0]} +
                (k==0 ? fold1 : {5'b0,prev[(k+14)%15][42:17]});
            w[k] <= {1'b0,tprev[k][16:0]} +
                (k==0 ? fold2 : {4'b0,tprev[(k+14)%15][30:17]});
            genbits[k] <= w[k][17];
            prop[k] <= &w[k][16:0];
            digits[17*k+:17] <= w[k][16:0];
            value[17*k+:17] <= selected[17*k+:17] + {16'b0,inc[k]};
        end
        fold1 <= (top1<<4)+(top1<<1)+top1;
        fold2 <= (top2<<4)+(top2<<1)+top2;
        plus19 <= w[0]+18'd19;
        // Adding 19 overflows exactly when reduction modulo p is needed.
        inc <= reduced[15] ? reduced[14:0] : normal[14:0];
        selected <= {digits[254:17],reduced[15] ? plus19[16:0] : digits[16:0]};
    end
endmodule
