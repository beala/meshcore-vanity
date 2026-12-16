// One private starting scalar per public job. Pipes carry public data only.
#include "reference.hpp"
#if defined(WITH_AVX) || defined(PUBLIC_CLIENT)
#include "avx.hpp"
#include <chrono>
#include <cstring>
#endif
#include <Identity.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/resource.h>
#include <iostream>
#include <filesystem>

using namespace vanity;
namespace fs = std::filesystem;
static void check(bool ok, const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}
static std::string hex(const Bytes<32>& pub) {
    char out[65];
    sodium_bin2hex(out,sizeof out,pub.data(),pub.size());
    return out;
}
static void save(const fs::path& path,const Bytes<64>& key) {
    auto parent=fs::canonical(path.parent_path());
    auto rel=parent.lexically_relative(fs::canonical("."));
    check(!rel.empty() && *rel.begin()=="..","choose an output outside the project");
    int fd=open(path.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    check(fd>=0,"cannot exclusively create output file");
    bool ok=write(fd,key.data(),64)==64 && fsync(fd)==0;
    if (close(fd)!=0 || !ok) {
        unlink(path.c_str());
        throw std::runtime_error("failed to save verified identity");
    }
}
static void verify(const Bytes<64>& key,const Bytes<32>& pub) {
    check(mesh::LocalIdentity::validatePrivateKey(key.data()),"firmware rejected key");
    mesh::LocalIdentity id;
    id.readFrom(key.data(),key.size());
    check(id.matches(pub.data()),"firmware public mismatch");
    const uint8_t message[]="MeshCore vanity self-test";
    Bytes<64> sig;
    id.sign(sig.data(),message,sizeof message);
    check(id.verify(sig.data(),message,sizeof message) &&
          crypto_sign_verify_detached(sig.data(),message,sizeof message,pub.data())==0,
          "signature verification failed");
    sodium_memzero(&id,sizeof id);
}
struct Secret {
    Bytes<64> bytes{};
    ~Secret() { sodium_memzero(bytes.data(),bytes.size()); }
};
int main(int argc,char** argv) try {
    rlimit none{0,0};
    check(setrlimit(RLIMIT_CORE,&none)==0 && sodium_init()>=0,"initialization failed");
#ifdef PUBLIC_CLIENT
    check(argc==3,"expected prefix and output");
    constexpr unsigned max_batches=1u<<23;
#elif defined(WITH_AVX)
    check(argc==4,"expected prefix, output and thread count");
    check(__builtin_cpu_supports("avx512ifma") && __builtin_cpu_supports("avx512bw")
          && __builtin_cpu_supports("avx512dq"),"AVX-512 IFMA, BW and DQ required");
    int threads=std::stoi(argv[3]);
    check(threads>=1 && threads<=256,"bad thread count");
    constexpr unsigned max_batches=1u<<23;
#else
    check(argc==3,"expected prefix and output");
    constexpr unsigned max_batches=24576;
#endif
    Prefix prefix(argv[1]);
    const bool benchmark=std::string(argv[2])=="-";
    uint64_t base=0;
    uint32_t requested;
    while (std::cin>>requested) {
        check(requested && requested<=max_batches,"bad job size");
        Secret start;
        do {
            Bytes<32> seed{};
            if (!benchmark) randombytes_buf(seed.data(),seed.size());
            expand(seed,start.bytes);
            sodium_memzero(seed.data(),seed.size());
            if (benchmark) {
                Bytes<32> offset{};
                for(int i=0;i<8;i++) offset[i]=(base*8)>>(8*i);
                sodium_add(start.bytes.data(),offset.data(),32);
            }
            // Reserve enough space to avoid leaving the clamped range.
        } while (start.bytes[31]==127 && start.bytes[30]==255 && start.bytes[29]==255 &&
                 start.bytes[28]==255 && start.bytes[27]==255);
        auto point=[&](uint32_t index,Secret& out) {
            out.bytes=start.bytes;
            Bytes<32> offset{},pub{};
            for(int j=0;j<4;j++) offset[j]=(index*8)>>(8*j);
            sodium_add(out.bytes.data(),offset.data(),32);
            check(derive(out.bytes,pub),"invalid scalar");
            return hex(pub);
        };
        Secret tmp;
#if defined(WITH_AVX) || defined(PUBLIC_CLIENT)
        const unsigned count=requested*32;
#ifdef PUBLIC_CLIENT
        std::cout << point(0,tmp) << std::endl;
        WalkResult result{};
        uint64_t ns;
        if (!(std::cin>>result.first>>result.matches>>result.checkpoint>>ns)) return 1;
        check(result.matches<=count && result.first<=count-result.matches &&
              (result.matches || result.first==count) && ns>0 && ns<30000000000ull &&
              result.checkpoint<(1ull<<48),"invalid public search result");
#else
        Bytes<32> origin{};
        check(derive(start.bytes,origin),"invalid start");
        auto begin=std::chrono::steady_clock::now();
        auto result=search_avx(origin,argv[1],count,threads);
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(
                    std::chrono::steady_clock::now()-begin).count();
#endif
        auto last=point(((count-1)/WALK_SIZE)*WALK_SIZE,tmp);
        char checkpoint[13];
        sodium_bin2hex(checkpoint,sizeof checkpoint,
                       reinterpret_cast<unsigned char*>(&result.checkpoint),6);
        check(last.compare(0,12,checkpoint)==0,"AVX checkpoint mismatch");
        base+=count;
        std::string first="none";
        if (result.matches) {
            check(result.first<count,"out-of-range AVX result");
            first=point(result.first,tmp);
            Bytes<32> pub{};
            check(derive(tmp.bytes,pub) && prefix.matches(pub),"AVX verification failed");
            if(!benchmark) randombytes_buf(tmp.bytes.data()+32,32);
            verify(tmp.bytes,pub);
            if(!benchmark) save(argv[2],tmp.bytes);
        }
        std::cout << first << " " << result.matches << " " << ns << std::endl;
        if(result.matches && !benchmark) return 0;
#else
        std::cout << point(0,tmp) << std::endl;
        uint32_t n;
        std::string mask,checkpoints[2];
        if (!(std::cin>>n>>mask>>checkpoints[0]>>checkpoints[1])) return 1;
        check(n && n<=requested && (n==requested || n%12==0),"incomplete result");
        unsigned offset=((n-1)/12)*384;
        for(unsigned lane=0;lane<2;lane++) {
            auto y=point(offset+lane*192,tmp);
            y[62]="01234567"[std::stoi(y.substr(62,1),nullptr,16)&7];
            check(y==checkpoints[lane],"FPGA checkpoint mismatch");
        }
        Bytes<48> bits{};
        check(mask.size()==96 && sodium_hex2bin(bits.data(),48,mask.data(),96,nullptr,nullptr,nullptr)==0,
              "bad FPGA mask");
        check(n==requested || !sodium_is_zero(bits.data(),48),"empty early result");
        base+=n*32;
        {
            std::string first;
            Secret winner;
            for(unsigned i=0;i<384;i++) if(bits[47-i/8]&(1u<<(i%8))) {
                check(offset+i<n*32,"hit beyond limit");
                auto candidate=point(offset+i,tmp);
                Bytes<32> pub{};
                check(sodium_hex2bin(pub.data(),32,candidate.data(),64,nullptr,nullptr,nullptr)==0,
                      "invalid public encoding");
                if (!prefix.matches(pub)) {
                    // Hardware compares y only. A sign-only difference is possible
                    // for 63 or 64 digits. Reject that candidate on the host.
                    pub[31]^=128;
                    check(prefix.matches(pub),"invalid FPGA match");
                    continue;
                }
                if (!benchmark) randombytes_buf(tmp.bytes.data()+32,32);
                verify(tmp.bytes,pub);
                if (first.empty()) { first=candidate; winner.bytes=tmp.bytes; }
            }
            if (first.empty()) { std::cout << "none" << std::endl; continue; }
            if (!benchmark) save(argv[2],winner.bytes);
            std::cout << first << std::endl;
            if (!benchmark) return 0;
        }
#endif
    }
    return 0;
} catch(const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
