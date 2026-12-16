#include "../src/avx.hpp"
#include <chrono>
#include <cstring>
#include <iostream>
#include <cassert>
using namespace vanity;
int main(int argc,char** argv) {
    assert(sodium_init()>=0);
    Bytes<64> key;
    expand({},key);
    Bytes<32> pub;
    assert(derive(key,pub));
    unsigned n=argc>1 ? std::stoul(argv[1]) : 1048576;
    int threads=argc>2 ? std::stoi(argv[2]) : 1;
    auto prefix=argc>3 ? argv[3] : "dead";
    search_avx(pub,prefix,32,1);
    auto start=std::chrono::steady_clock::now();
    auto result=search_avx(pub,prefix,n,threads);
    std::chrono::duration<double> elapsed=std::chrono::steady_clock::now()-start;
    std::cout << "threads=" << threads << " raw=" << n << " hits=" << result.matches
              << " first=" << result.first << " raw/s=" << n/elapsed.count() << std::endl;
    uint64_t offset=8ull*((n-1)/WALK_SIZE*WALK_SIZE);
    Bytes<32> delta{};
    std::memcpy(delta.data(),&offset,8);
    sodium_add(key.data(),delta.data(),32);
    assert(derive(key,pub));
    assert(!memcmp(pub.data(),&result.checkpoint,6));
}
