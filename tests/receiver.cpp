#include "../firmware/src/receiver.h"
#include <cassert>
using R = v5::Receiver;
int main() {
    R r;
    r.start(10);
    assert(r.update(100,100,false)==R::ACCEPT);
    assert(r.update(110,100,false)==R::DUPLICATE);
    assert(r.update(120,99,false)==R::OLD);
    assert(r.update(130,131,false)==R::FUTURE);
    assert(!r.poll(250099));
    assert(r.poll(250100) && !r.moving && r.cause==R::EXPIRED);
    assert(r.update(250101,101,false)==R::STALE);
    for(int i=1;i<=3;++i) assert(r.update(250110+i,250110+i,true)==R::PROBE);
    assert(!r.armed && r.update(250120,250120,false)==R::PROBE);
    assert(r.update(250130,250130,true)==R::REARM && !r.moving);
    assert(r.update(250140,250130,false)==R::DUPLICATE);
    assert(r.update(250150,250150,false)==R::ACCEPT && r.moving);
    r.deadline=350150;
    assert(!r.poll(350150) && r.poll(350151) && !r.moving);
    assert(r.cause==R::DEADLINE && r.update(350160,350160,true)==R::DENIED);
    assert(r.update(350170,350170,false)==R::PROBE);
    assert(r.update(350180,0,true)==R::MISSING && r.good==0);
    r.start(400000);
    r.deadline=500000;
    assert(r.update(500001,400001,false)==R::DENIED && !r.armed);
}
