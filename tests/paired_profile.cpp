#include "Vcore.h"
#include "Vcore___024root.h"
#include <cassert>
#include <cstdio>

// Observe issue and product pipeline occupancy on the unmodified paired design.
int main() {
    Vcore top;
    auto tick = [&]() {
        top.clk=0; top.eval();
        if(top.busy) {
            auto& r=*top.rootp;
            auto m=r.core__DOT__engines__BRA__0__KET____DOT__engine__DOT__alu__DOT__mult;
            assert(m==r.core__DOT__engines__BRA__1__KET____DOT__engine__DOT__alu__DOT__mult);
            std::printf("%d,%d,%d,%d\n",r.core__DOT__pc,r.core__DOT__issue,
                        int((r.core__DOT__ins>>30)&7), (m&32767)?28:0);
        }
        top.clk=1; top.eval();
    };
    unsigned addr,data;
    while (std::scanf("%u %u",&addr,&data)==2) {
        top.wr=1; top.wr_addr=addr; top.wr_data=data; tick();
        top.wr=0; tick();
    }
    for(int i=0;i<100000 && top.busy;i++) tick();
    assert(!top.busy);
    top.rd_addr=3; tick();
    assert(top.rd_data==24765*3);
}
