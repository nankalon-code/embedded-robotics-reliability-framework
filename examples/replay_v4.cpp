// Ideal periodic polls against previously measured timestamps, not hardware V4 data.
#include "../firmware/src/deadline_guard.h"
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

struct Cycle {
    int trial, seq;
    int64_t due, start, end;
    int warning, late;
};

int main(int argc,char **argv) {
    if(argc!=2) return 2;
    std::ifstream file(argv[1]);
    std::string line;
    std::getline(file,line);
    std::vector<Cycle> rows;
    while(std::getline(file,line)) {
        std::replace(line.begin(),line.end(),',',' ');
        std::istringstream in(line);
        Cycle r{};
        uint32_t boot;
        int64_t inference, response;
        if(!(in>>boot>>r.trial>>r.seq>>r.due>>r.start>>r.end>>r.warning>>r.late>>inference>>response)) return 3;
        if(r.trial!=200+int(rows.size()/80) || r.seq!=int(rows.size()%80) ||
           r.end-r.due!=response || r.start<r.due || r.start>=r.end ||
           (r.seq && (rows.back().end>r.start || r.due-rows.back().due!=100000))) return 4;
        rows.push_back(r);
    }
    if(rows.size()!=1440) return 5;
    std::puts("V4 | Simulated polling on V3 measurements (no hardware latency claim)");
    std::puts("Period   Episodes caught before finish    Fallback   Median time gained");
    for(int interval : {1000,5000,10000,20000}) {
        v4::DeadlineGuard g;
        int64_t tick=0;
        int episodes=0, late=0, caught=0;
        bool previousLate=false;
        std::vector<int64_t> gains;
        for(auto r:rows) {
            if(!r.seq) {
                if(!g.begin(r.due,100000)) return 6;
                previousLate=false;
                tick=r.due;
            }
            while(tick<r.end) {
                g.poll(tick);
                tick+=interval;
            }
            auto d=g.complete(r.end,r.seq==79);
            if(bool(d.detected_us)!=bool(r.late)) return 7;
            if(r.late) ++late;
            if(r.late && !previousLate) {
                ++episodes;
                if(d.by_monitor) ++caught;
                gains.push_back(r.end-d.detected_us);  // Fallback at completion gains zero.
            }
            previousLate=r.late;
        }
        if(episodes!=9 || gains.empty()) return 8;
        std::sort(gains.begin(),gains.end());
        const auto n=gains.size();
        double median=(gains[(n-1)/2]+gains[n/2])/2000.;
        std::printf("%3d ms             %d / %d                     %d          %7.3f ms\n",interval/1000,caught,episodes,episodes-caught,median);
        if(interval==1000) std::printf("                    %d late cycles matched across all 1440 samples\n",late);
    }
}
