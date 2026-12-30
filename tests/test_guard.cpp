#include "../firmware/src/deadline_guard.h"
#include <cstdio>
#define REQUIRE(expr) do { if (!(expr)) { std::fprintf(stderr, "failed line %d\n", __LINE__); return 1; } } while(0)

int main() {
    v4::DeadlineGuard g;
    REQUIRE(g.closed() && !g.poll(100));
    REQUIRE(!g.begin(1,0) && !g.begin(INT64_MAX,1));
    REQUIRE(g.begin(0,100000));
    REQUIRE(!g.begin(0,100000));
    REQUIRE(!g.poll(100000));
    auto d = g.complete(100000,false);
    REQUIRE(!d.closed && !d.detected_us);
    // A hung job sends no heartbeat and never calls complete.
    REQUIRE(g.poll(200001) && g.closed());
    REQUIRE(!g.poll(200002) && !g.begin(0,100000));
    REQUIRE(!g.poll(9000000) && g.closed());
    g.stop();
    REQUIRE(!g.active() && g.closed());
    REQUIRE(g.begin(0,100000));
    // First late completion latches, even if a polling interval skipped it.
    d=g.complete(100001,false);
    REQUIRE(d.closed && !d.by_monitor && d.detected_us==100001);
    d=g.complete(150000,false);
    REQUIRE(d.closed && d.healthy==1 && !d.detected_us);
    REQUIRE(g.poll(300200));
    d=g.complete(301000,false);
    REQUIRE(d.closed && d.by_monitor && d.detected_us==300200 && d.healthy==0);
    for(int i=1; i<=4; ++i) {
        d=g.complete(300000 + i*100000,false);
        REQUIRE(d.closed && d.healthy==unsigned(i<3?i:3));
    }
    g.stop();
    REQUIRE(g.begin(5000000000LL,100000));
    REQUIRE(!g.poll(5000100000LL));
    REQUIRE(g.poll(5000100001LL));
    REQUIRE(g.complete(5000111111LL,true).by_monitor);
    REQUIRE(!g.active() && g.closed());
    // Explicit virtual-gate trial: interruptions reset the recovery streak.
    REQUIRE(g.begin(0,100,true));
    REQUIRE(g.poll(101));
    REQUIRE(g.complete(130,false).closed);
    REQUIRE(g.complete(180,false).healthy==1);
    REQUIRE(g.complete(260,false).healthy==2);
    REQUIRE(g.complete(401,false).healthy==0);
    REQUIRE(g.complete(450,false).closed);
    REQUIRE(g.complete(600,false).closed);
    d=g.complete(650,false);
    REQUIRE(!d.closed && d.healthy==3);
    REQUIRE(g.complete(780,false).healthy==0);
    REQUIRE(g.poll(901) && g.closed());
    REQUIRE(g.complete(902,true).closed && !g.active());
    std::puts("Guard checks passed including permanent stall and explicit reset");
}
