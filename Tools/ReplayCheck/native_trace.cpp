// Export deterministic native defense state as JSON Lines.
#include "RuntimeLabProject.hpp"
#include <iostream>
#include <string_view>

namespace {
using namespace kairo::player::detail;

void snapshot(const RuntimeTowerDefense& game, unsigned tick, unsigned rejected)
{
    unsigned hp=0, levels=0;
    for(const auto& enemy:game.Enemies()) hp+=enemy.Health;
    for(const auto& tower:game.Towers()) levels+=tower.Level;
    std::cout << "{\"tick\":" << tick << ",\"state\":{\"rejected\":" << rejected
              << ",\"lives\":" << game.Lives() << ",\"gold\":" << game.Gold()
              << ",\"wave\":" << game.Wave() << ",\"defeated\":" << game.Defeated()
              << ",\"spawned\":" << game.Spawned() << ",\"enemies\":" << game.Enemies().size()
              << ",\"enemy_hp\":" << hp << ",\"towers\":" << game.Towers().size()
              << ",\"tower_levels\":" << levels << ",\"active\":" << game.Active()
              << ",\"won\":" << game.Won() << ",\"ended\":" << (game.Won()||game.Lost())
              << "}}\n";
}
}

int main(int argc,char** argv)
{
    try {
        if(argc!=2 && argc!=4)
            throw std::invalid_argument("Usage: kairo-trace path.klab [--health 1..20]");
        unsigned health=0;
        if(argc==4) {
            if(std::string_view(argv[2])!="--health")
                throw std::invalid_argument("Unknown option.");
            const std::string_view value(argv[3]);
            const auto parsed=std::from_chars(value.data(),value.data()+value.size(),health);
            if(parsed.ec!=std::errc{}||parsed.ptr!=value.data()+value.size()||health<1||health>20)
                throw std::invalid_argument("Health must be an integer from 1 to 20.");
        }
        auto project=LoadLabProject(argv[1]);
        auto* defense=std::get_if<DefenseProject>(&project);
        if(!defense) throw std::invalid_argument("Expected a defense project.");
        if(health) defense->Waves.front().Health=health;
        auto game=defense->Make();
        std::cout << std::boolalpha << "{\"format\":\"kairo.trace.v1\",\"scenario\":\"defense\",\"step_hz\":10}\n";
        unsigned tick=0,rejected=0;
        snapshot(game,tick,rejected);
        for(const auto& order:defense->Replay) {
            if(order.Type=="tick") {
                for(unsigned i=0;i<order.Ticks;++i) {
                    game.Tick();
                    snapshot(game,++tick,rejected);
                }
            } else {
                bool accepted=false;
                if(order.Type=="start") accepted=game.StartWave();
                else if(order.Type=="build") accepted=game.Build({order.X,order.Y});
                else if(order.Type=="upgrade") accepted=game.Upgrade({order.X,order.Y});
                if(!accepted) ++rejected;
            }
        }
        std::cout.flush();
        if(!std::cout) throw std::runtime_error("Trace write failed.");
        return 0;
    } catch(const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
