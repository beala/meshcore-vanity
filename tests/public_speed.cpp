// Only the fixed, publicly reproducible 2^32-point test sequence.
// This executable has no search input, secret generator or file writer.
#include "../src/avx.hpp"
#include <chrono>
#include <iostream>
#include <cassert>
#include <cstring>
using namespace vanity;
int main(int argc,char** argv) {
    if(sodium_init()<0) return 1;
    int threads=argc==2 ? std::stoi(argv[1]) : 16;
    if(threads<1 || threads>32) return 2;
    Bytes<64> fixture;
    expand({},fixture);
    auto point=[&](uint64_t i) {
        Bytes<32> offset{},pub{};
        auto scalar=fixture;
        uint64_t n=i*8;
        std::memcpy(offset.data(),&n,8);
        sodium_add(scalar.data(),offset.data(),32);
        assert(derive(scalar,pub));
        return pub;
    };
    constexpr uint64_t total=1ull<<32, chunk=1ull<<28;
    unsigned hits=0;
    auto begin=std::chrono::steady_clock::now();
    for(uint64_t i=0;i<total;i+=chunk) {
        auto r=search_avx(point(i),"deadbeef",chunk,threads);
        auto last=point(i+chunk-WALK_SIZE);
        assert(!std::memcmp(last.data(),&r.checkpoint,6));
        if(r.matches) assert(Prefix("deadbeef").matches(point(i+r.first)));
        hits+=r.matches;
    }
    std::chrono::duration<double> elapsed=std::chrono::steady_clock::now()-begin;
    assert(hits==6);
    std::cout<<"public-only threads="<<threads<<" raw="<<total<<" hits="<<hits
             <<" seconds="<<elapsed.count()<<" raw/s="<<total/elapsed.count()<<std::endl;
}
