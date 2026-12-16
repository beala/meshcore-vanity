// Exercise the private arithmetic functions in the same translation unit.
#include "../src/avx.cpp"
#include <iostream>
int main() {
    unsigned op;
    while(std::cin>>op) {
        Field a,b;
        for(Field* f:{&a,&b}) for(auto& v:f->v) {
            alignas(64) uint64_t u[8];
            for(auto& d:u) std::cin>>d;
            v=_mm512_load_si512(u);
        }
        auto c=op==0?mul(a,b):op==1?sum(a,b):op==2?sub(a,b):invert(a);
        auto bottom=low(c);
        for(int i=0;i<8;i++) {
            for(auto& v:c.v) std::cout << uint64_t(v[i]) << ' ';
            std::cout << uint64_t(bottom[i]) << '\n';
        }
    }
}
