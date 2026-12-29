#include <robot/supervisor.hpp>
#include <cstdio>

int main() {
    robot::Supervisor supervisor(30, 20);
    std::puts("ms   sensor  arm  state    active  latched  command");
    for (robot::Tick t = 0; t <= 90; t += 10) {
        const bool sample = t < 30 || t >= 70;
        const bool arm = t == 10 || t == 90;
        const auto s = supervisor.step(t, sample, true, false, arm);
        const char* state = s.state == robot::State::waiting ? "waiting" :
                            s.state == robot::State::running ? "running" : "tripped";
        std::printf("%3u  %-6s  %-3s  %-7s  %6u  %7u  %s\n",
                    unsigned(t), sample ? "yes" : "-", arm ? "yes" : "-", state,
                    s.active, s.latched, s.permit_motion() ? "drive" : "zero");
    }
}
