#include "RuntimeLabProject.hpp"
#include "RuntimeGameLabView.hpp"
#include <iostream>

using namespace kairo::player::detail;
int main(int argc,char** argv)
{
    try
    {
        if(argc<2)throw std::invalid_argument("Expected project files");
        for(int i=1;i<argc;++i)
        {
            auto project=LoadLabProject(argv[i]);
            std::visit([](const auto& doc)
            {
                auto session=doc.Make();
                if constexpr(std::is_same_v<std::decay_t<decltype(doc)>,StrategyProject>)
                {
                    const auto cursor=session.Units().front().Position;
                    const auto before=StrategyView(session,0,cursor,960,540);
                    doc.Complete(session);
                    const auto after=StrategyView(session,0,cursor,960,540);
                    LabRequire(!before.empty()&&!after.empty()&&session.Won(),"Strategy view or replay failed.");
                }
                else if constexpr(std::is_same_v<std::decay_t<decltype(doc)>,DefenseProject>)
                {
                    const auto before=DefenseView(session,{},960,540);
                    doc.Complete(session);
                    const auto after=DefenseView(session,{},960,540);
                    LabRequire(!before.empty()&&!after.empty()&&session.Won()&&session.Lives()==doc.Lives,
                               "Defense view or perfect replay failed.");
                    auto defeat=doc.Make();
                    for(unsigned wave=0;wave<doc.Waves.size()&&!defeat.Lost();++wave)
                    {
                        LabRequire(defeat.StartWave(),"Empty-board wave rejected.");
                        for(unsigned tick=0;tick<1000&&defeat.Active();++tick)defeat.Tick();
                    }
                    LabRequire(defeat.Lost()&&!defeat.Won(),"Unprotected base did not lose.");
                }
                else
                {
                    const auto before=StoryView(session,960,540);
                    doc.Complete(session);
                    const auto after=StoryView(session,960,540);
                    LabRequire(!before.empty()&&!after.empty()&&session.Won(),"Story view or replay failed.");
                }
            },project);
            std::cout<<"Authored lab objective complete: "<<argv[i]<<'\n';
        }
    }
    catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
