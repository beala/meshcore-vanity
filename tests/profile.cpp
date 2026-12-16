// Observe the unmodified core before each rising edge. Never record operands.
#include "Vcore.h"
#include "Vcore___024root.h"
#include <cassert>
#include <cstdio>

int main() {
    Vcore top;
    auto tick = [&]() {
        top.clk = 0;
        top.eval();
        if (top.busy) {
            auto& r = *top.rootp;
            std::printf("%u %u %u %u %u\n", r.core__DOT__pc, r.core__DOT__state,
                r.core__DOT__alu__DOT__phase, r.core__DOT__alu__DOT__done, r.core__DOT__ins);
        }
        top.clk = 1;
        top.eval();
    };
    unsigned addr, data;
    while (std::scanf("%u %u", &addr, &data) == 2) {
        top.wr = 1;
        top.wr_addr = addr;
        top.wr_data = data;
        tick();
        top.wr = 0;
        tick();
    }
    for (int i=0; i<100000 && top.busy; i++) tick();
    assert(!top.busy);
    top.rd_addr = 3;
    tick();
    assert(top.rd_data == 88149);
}
