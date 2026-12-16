#include "Vcore.h"
#include "Vfield.h"
#include <iostream>
#include <cassert>

template<class T> void tick(T& top) {
    top.clk=0; top.eval(); top.clk=1; top.eval();
}
int main() {
    Vcore core;
    Vfield field("field");
    unsigned op, data;
    while (std::cin >> op >> data) {
        if (op==10) {
            field.op=data;
            for(int i=0;i<8;i++) std::cin >> field.a[i];
            for(int i=0;i<8;i++) std::cin >> field.b[i];
            field.start=1; tick(field); field.start=0;
            for(int i=0;i<60 && !field.done;i++) tick(field);
            assert(field.done);
            for(int i=0;i<8;i++) std::cout << field.value[i] << " ";
            std::cout << "\n";
        } else if(op==11) {
            core.rd_addr=data; tick(core);
            std::cout << core.rd_data << "\n";
        } else {
            core.wr=1; core.wr_addr=op; core.wr_data=data;
            tick(core); core.wr=0; tick(core);
            if(op==5) {
                for(int i=0;i<2000000 && core.busy;i++) tick(core);
                assert(!core.busy);
            }
        }
    }
}
