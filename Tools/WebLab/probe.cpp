// Standalone oracle for the .klab web adapter. The native parser enforces the
// replay before we expose any state. No platform SDK or sibling checkout needed.
#include "RuntimeLabProject.hpp"
#include <iostream>
#include <string_view>
#include <type_traits>

namespace {
using namespace kairo::player::detail;
void snapshot(const RuntimeTowerDefense& g) {
    std::cout << "D " << g.Gold() << ' ' << g.Lives() << ' ' << g.Wave()
              << ' ' << g.Defeated() << ' ' << g.Active() << ' ' << g.Won();
    for (const auto& t : g.Towers())
        std::cout << " T " << t.Position.X << ' ' << t.Position.Y << ' ' << t.Level;
    for (const auto& e : g.Enemies()) std::cout << " E " << e.PathIndex << ' ' << e.Health;
    std::cout << '\n';
}
void snapshot(const RuntimeStrategy& g) {
    std::cout << "S " << g.Stored() << ' ' << g.Won();
    for (const auto& u : g.Units())
        std::cout << " U " << u.Position.X << ' ' << u.Position.Y << ' ' << u.Cargo << ' '
                  << static_cast<int>(u.Order) << ' ' << u.Target.X << ' ' << u.Target.Y;
    for (std::size_t y=0; y<g.Rows().size(); ++y)
        for (std::size_t x=0; x<g.Rows()[y].size(); ++x)
            if (g.Rows()[y][x]=='R')
                std::cout << " R " << g.Stock({static_cast<int>(x),static_cast<int>(y)});
    std::cout << '\n';
}
void snapshot(const StorySession& s) {
    std::cout << "N " << s.Dialogue.Position().value_or("-") << ' ' << s.Won() << ' '
              << s.Dialogue.Available(0,s.Book) << ' ' << s.Dialogue.Available(1,s.Book);
    for (const auto& objective : s.Book.Snapshot()) std::cout << ' ' << objective;
    std::cout << '\n';
}
template<class Project>
void trace(const Project& p) {
    auto game = p.Make();
    snapshot(game);
    for (const auto& command : p.Replay) {
        if constexpr (std::is_same_v<Project, StoryProject>) {
            LabRequire(game.Choose(command), "Choice failed.");
        } else {
            if (command.Type=="tick") {
                for (unsigned i=0; i<command.Ticks; ++i) {
                    game.Tick();
                    snapshot(game);
                }
                continue;
            }
            if constexpr (std::is_same_v<Project, StrategyProject>) {
                if (command.Type=="move") game.Move(command.Unit,{command.X,command.Y});
                else game.Gather(command.Unit,{command.X,command.Y});
            } else {
                if (command.Type=="start") LabRequire(game.StartWave(),"Wave failed.");
                else if (command.Type=="build") LabRequire(game.Build({command.X,command.Y}),"Build failed.");
                else LabRequire(game.Upgrade({command.X,command.Y}),"Upgrade failed.");
            }
        }
        snapshot(game);
    }
    LabRequire(game.Won(),"Incomplete replay.");
}
}
int main(int argc,char** argv) {
    try {
        const bool show=argc==3 && std::string_view(argv[1])=="--trace";
        if (argc!=2 && !show) throw std::invalid_argument("Usage: kairo-lab-check [--trace] Project.klab");
        const auto p=kairo::player::detail::LoadLabProject(argv[argc-1]);
        if (show) std::visit([](const auto& doc){trace(doc);},p);
        else std::cout << "Native Kairo .klab replay passed.\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
