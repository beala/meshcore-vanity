// Fresh temporary exports only. The sole argument is the expected public key.
// The caller opens the binary file as stdin. Never print key material.
#include "../src/reference.hpp"
#include <Identity.h>
#include <sys/resource.h>
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace vanity;

struct Storage : Stream {
    Bytes<96> data{};
    size_t used=0, cursor=0;
    size_t write(uint8_t byte) override {
        if(used==data.size()) return 0;
        data[used++]=byte;
        return 1;
    }
    int available() override { return used-cursor; }
    int read() override { return available() ? data[cursor++] : -1; }
};

int main(int argc,char** argv) {
    rlimit none{0,0};
    assert(setrlimit(RLIMIT_CORE,&none)==0 && sodium_init()>=0);
    Bytes<32> expected{};
    assert(argc==2 && strlen(argv[1])==64);
    assert(sodium_hex2bin(expected.data(),32,argv[1],64,nullptr,nullptr,nullptr)==0);
    Bytes<64> secret{},parsed{},exported{};
    assert(fread(secret.data(),1,64,stdin)==64 && fgetc(stdin)==EOF && !ferror(stdin));
    assert((secret[0]&7)==0 && (secret[31]&192)==64);

    // Companion import consumes the raw payload. CommonCLI decodes hex first.
    assert(mesh::LocalIdentity::validatePrivateKey(secret.data()));
    mesh::LocalIdentity imported,cli,restored;
    imported.readFrom(secret.data(),64);
    assert(imported.matches(expected.data()));
    char text[129];
    mesh::Utils::toHex(text,secret.data(),64);
    assert(mesh::Utils::fromHex(parsed.data(),64,text) && parsed==secret);
    cli.readFrom(parsed.data(),64);
    assert(cli.matches(expected.data()));

    // Exercise the Stream methods used by IdentityStore, then export again.
    Storage storage;
    assert(imported.writeTo(storage) && storage.used==96);
    assert(restored.readFrom(storage) && restored.matches(expected.data()));
    assert(restored.writeTo(exported.data(),64)==64 && exported==secret);

    const unsigned char message[]="MeshCore walked identity after reload";
    Bytes<64> sig{},again{};
    restored.sign(sig.data(),message,sizeof message);
    cli.sign(again.data(),message,sizeof message);
    assert(sig==again && imported.verify(sig.data(),message,sizeof message));
    assert(crypto_sign_verify_detached(sig.data(),message,sizeof message,expected.data())==0);
    sig[0]^=1;
    assert(!restored.verify(sig.data(),message,sizeof message));

    // Public test peer generated from a fixed seed, independent of the walk.
    Bytes<32> peer_pub{},ab{},ba{},xpub{},reference{};
    Bytes<64> peer_secret{};
    expand({},peer_secret);
    mesh::LocalIdentity peer;
    peer.readFrom(peer_secret.data(),64);
    assert(derive(peer_secret,peer_pub) && peer.matches(peer_pub.data()));
    restored.calcSharedSecret(ab.data(),peer);
    peer.calcSharedSecret(ba.data(),restored);
    assert(ab==ba && !sodium_is_zero(ab.data(),32));
    assert(crypto_sign_ed25519_pk_to_curve25519(xpub.data(),expected.data())==0);
    assert(crypto_scalarmult_curve25519(reference.data(),peer_secret.data(),xpub.data())==0);
    assert(reference==ab);

    // A conventional seed loader would hash these scalar bytes again.
    Bytes<32> wrong{};
    Bytes<64> conventional{};
    assert(crypto_sign_ed25519_seed_keypair(wrong.data(),conventional.data(),secret.data())==0);
    assert(wrong!=expected);
    puts("Walked file passed binary/hex import, stream reload, signing, ECDH and seed negative control");
}
