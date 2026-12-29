#include <robot/supervisor.hpp>
using namespace robot;
int main() {
    Supervisor s(30,20);
    if (s.step(0,true,false,false,true).permit_motion()) return 1;
    if (!s.step(10,true,true,false,true).permit_motion()) return 2;
    if (s.step(30,true,true,false,true).latched != control) return 3;
    if (s.step(31,true,true,false).permit_motion()) return 4;
    if (!s.step(32,true,true,false,true).permit_motion()) return 5;
    if (s.step(33,true,true,true).latched != inhibit) return 6;
    Supervisor wrap(30,20);
    wrap.step(0xfffffffau,true,true,false,true);
    if (!wrap.step(3,false,false,false).permit_motion()) return 7;
    if (wrap.step(14,false,false,false).active != control) return 8;
}
