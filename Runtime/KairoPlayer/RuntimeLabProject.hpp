#pragma once
#include "RuntimeStrategy.hpp"
#include "RuntimeQuestDialogue.hpp"
#include "RuntimeTowerDefense.hpp"
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <variant>

namespace kairo::player::detail
{
    // A bounded, portable authoring document for the specialized native
    // game host. No script evaluation, file references or executable paths.
    struct LabOrder { std::string Type; unsigned Unit=0; int X=0,Y=0; unsigned Ticks=0; };
    struct StrategyProject
    {
        std::vector<std::string> Rows;
        unsigned Goal=0;
        std::vector<LabOrder> Replay;
        [[nodiscard]] RuntimeStrategy Make() const { return RuntimeStrategy(Rows,Goal); }
        void Complete(RuntimeStrategy& game) const
        {
            for(const auto& order:Replay)
            {
                if(order.Type=="move")game.Move(order.Unit,{order.X,order.Y});
                else if(order.Type=="gather")game.Gather(order.Unit,{order.X,order.Y});
                else for(unsigned i=0;i<order.Ticks;++i)game.Tick();
            }
            if(!game.Won())throw std::invalid_argument("Strategy replay does not achieve objective.");
        }
    };
    struct StorySession
    {
        RuntimeQuestBook Book;
        RuntimeDialogue Dialogue;
        bool Choose(unsigned choice){return Dialogue.Choose(choice,Book);}
        [[nodiscard]] bool Won() const{return Book.Won()&&!Dialogue.Current();}
    };
    struct StoryProject
    {
        RuntimeQuestBook Book;
        std::vector<RuntimeDialogueNode> Nodes;
        std::string Entry;
        std::vector<unsigned> Replay;
        [[nodiscard]] StorySession Make() const {return {Book,RuntimeDialogue(Nodes,Entry,Book)};}
        void Complete(StorySession& session) const
        {
            for(unsigned choice:Replay)
                if(!session.Choose(choice))throw std::invalid_argument("Story replay choice rejected.");
            if(!session.Won())throw std::invalid_argument("Story replay does not achieve a complete ending.");
        }
    };
    struct DefenseProject
    {
        std::vector<std::string> Rows;
        unsigned Gold=0,Lives=0;
        std::vector<DefenseWave> Waves;
        std::vector<LabOrder> Replay;
        [[nodiscard]] RuntimeTowerDefense Make() const{return RuntimeTowerDefense(Rows,Gold,Lives,Waves);}
        void Complete(RuntimeTowerDefense& game) const
        {
            for(const auto& order:Replay)
            {
                bool accepted=true;
                if(order.Type=="build")accepted=game.Build({order.X,order.Y});
                else if(order.Type=="upgrade")accepted=game.Upgrade({order.X,order.Y});
                else if(order.Type=="start")accepted=game.StartWave();
                else for(unsigned i=0;i<order.Ticks;++i)game.Tick();
                if(!accepted)throw std::invalid_argument("Defense replay order rejected.");
            }
            if(!game.Won()||game.Lives()!=Lives)
                throw std::invalid_argument("Defense replay must defeat all waves without leaks.");
        }
    };
    using LabProject=std::variant<StrategyProject,StoryProject,DefenseProject>;
    inline void LabRequire(bool ok,const char* message){if(!ok)throw std::invalid_argument(message);}
    inline void LabToken(std::istream& stream,const char* expected)
    {
        std::string token;
        LabRequire(bool(stream>>token)&&token==expected,"Unexpected lab document record.");
    }
    inline unsigned LabCount(std::istream& stream,unsigned minimum,unsigned maximum)
    {
        // Formatted unsigned extraction may wrap negative text into a valid
        // count. Require a complete unsigned decimal token on every host.
        std::string token;
        LabRequire(bool(stream>>token),"Missing lab count.");
        unsigned value=0;
        const auto* end=token.data()+token.size();
        const auto parsed=std::from_chars(token.data(),end,value);
        LabRequire(parsed.ec==std::errc{}&&parsed.ptr==end&&value>=minimum&&value<=maximum,
                   "Lab count outside allowed range.");
        return value;
    }
    inline std::string LabWord(std::istream& stream)
    {
        std::string value;
        LabRequire(bool(stream>>value)&&!value.empty()&&value.size()<=32,"Invalid lab identifier.");
        for(unsigned char c:value)LabRequire((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-',"Invalid lab identifier.");
        return value;
    }
    inline std::string LabText(std::istream& stream,unsigned limit)
    {
        std::string value;
        stream>>std::ws;
        LabRequire(stream.peek()=='"'&&bool(stream>>std::quoted(value))&&!value.empty()&&value.size()<=limit,"Invalid quoted lab text.");
        for(unsigned char c:value)LabRequire(c>=32&&c<=126,"Lab text must be printable ASCII.");
        return value;
    }
    inline std::optional<std::string> LabOptional(std::istream& stream)
    {
        auto value=LabWord(stream);
        if(value=="-")return {};
        return value;
    }
    inline LabProject ParseLabProject(std::string_view bytes)
    {
        LabRequire(!bytes.empty()&&bytes.size()<=16384,"Lab document exceeds byte limit.");
        std::istringstream stream{std::string(bytes)};
        LabToken(stream,"kairo-lab");LabRequire(LabCount(stream,1,1)==1,"Unsupported lab version.");
        LabToken(stream,"kind");const auto kind=LabWord(stream);
        if(kind=="strategy")
        {
            StrategyProject p;
            LabToken(stream,"size");const auto w=LabCount(stream,4,20),h=LabCount(stream,4,16);
            LabToken(stream,"goal");p.Goal=LabCount(stream,1,120);
            LabToken(stream,"map");
            for(unsigned y=0;y<h;++y)
            {
                std::string row;
                LabRequire(bool(stream>>row)&&row.size()==w,"Invalid strategy map row.");
                p.Rows.push_back(std::move(row));
            }
            auto game=p.Make();
            LabRequire(game.Units().size()==2,"This host requires exactly two workers.");
            LabToken(stream,"replay");const auto n=LabCount(stream,1,64);
            unsigned totalTicks=0;
            for(unsigned i=0;i<n;++i)
            {
                LabOrder order;order.Type=LabWord(stream);
                if(order.Type=="tick")
                {
                    order.Ticks=LabCount(stream,1,1000);totalTicks+=order.Ticks;
                    LabRequire(totalTicks<=4000,"Replay tick budget exceeded.");
                }
                else
                {
                    LabRequire(order.Type=="move"||order.Type=="gather","Unknown strategy order.");
                    order.Unit=LabCount(stream,0,1);
                    order.X=static_cast<int>(LabCount(stream,0,w-1));
                    order.Y=static_cast<int>(LabCount(stream,0,h-1));
                }
                p.Replay.push_back(std::move(order));
            }
            stream>>std::ws;LabRequire(stream.eof(),"Trailing lab document content.");
            p.Complete(game);return p;
        }
        if(kind=="defense")
        {
            DefenseProject p;
            LabToken(stream,"size");const auto w=LabCount(stream,4,20),h=LabCount(stream,4,16);
            LabToken(stream,"gold");p.Gold=LabCount(stream,0,200);
            LabToken(stream,"lives");p.Lives=LabCount(stream,1,20);
            LabToken(stream,"map");
            for(unsigned y=0;y<h;++y)
            {
                std::string row;
                LabRequire(bool(stream>>row)&&row.size()==w,"Invalid defense map row.");
                p.Rows.push_back(std::move(row));
            }
            LabToken(stream,"waves");const auto waves=LabCount(stream,1,16);
            for(unsigned i=0;i<waves;++i)
            {
                LabToken(stream,"wave");
                const auto count=LabCount(stream,1,60),health=LabCount(stream,1,20),interval=LabCount(stream,1,20);
                p.Waves.push_back({count,health,interval});
            }
            auto game=p.Make();
            LabToken(stream,"replay");const auto n=LabCount(stream,1,128);
            unsigned ticks=0;
            for(unsigned i=0;i<n;++i)
            {
                LabOrder order;order.Type=LabWord(stream);
                if(order.Type=="tick")
                {
                    order.Ticks=LabCount(stream,1,1000);ticks+=order.Ticks;
                    LabRequire(ticks<=8000,"Defense replay tick budget exceeded.");
                }
                else if(order.Type!="start")
                {
                    LabRequire(order.Type=="build"||order.Type=="upgrade","Unknown defense order.");
                    order.X=static_cast<int>(LabCount(stream,0,w-1));
                    order.Y=static_cast<int>(LabCount(stream,0,h-1));
                }
                p.Replay.push_back(std::move(order));
            }
            stream>>std::ws;LabRequire(stream.eof(),"Trailing defense document content.");
            p.Complete(game);return p;
        }
        LabRequire(kind=="story","Unknown lab kind.");
        StoryProject p;
        LabToken(stream,"objectives");const auto count=LabCount(stream,1,32);
        for(unsigned i=0;i<count;++i)
        {
            LabToken(stream,"objective");auto id=LabWord(stream);auto dependency=LabOptional(stream);
            LabRequire(id!="-","Invalid objective identifier.");
            p.Book.Add({std::move(id),dependency?std::vector<std::string>{*dependency}:std::vector<std::string>{}});
        }
        LabToken(stream,"entry");p.Entry=LabWord(stream);
        LabToken(stream,"nodes");const auto nodes=LabCount(stream,1,32);
        for(unsigned i=0;i<nodes;++i)
        {
            LabToken(stream,"node");auto id=LabWord(stream);auto words=LabText(stream,54);
            LabRequire(id!="-","Invalid story node identifier.");
            const auto choices=LabCount(stream,1,2);
            RuntimeDialogueNode node{std::move(id),std::move(words),{}};
            for(unsigned j=0;j<choices;++j)
            {
                LabToken(stream,"choice");auto label=LabText(stream,24);
                auto next=LabOptional(stream);auto prerequisite=LabOptional(stream);auto award=LabOptional(stream);
                node.Choices.push_back({std::move(label),next.value_or(""),std::move(prerequisite),std::move(award)});
            }
            p.Nodes.push_back(std::move(node));
        }
        auto session=p.Make();
        LabToken(stream,"replay");const auto n=LabCount(stream,1,128);
        for(unsigned i=0;i<n;++i)p.Replay.push_back(LabCount(stream,0,1));
        stream>>std::ws;LabRequire(stream.eof(),"Trailing lab document content.");
        p.Complete(session);return p;
    }
    inline LabProject LoadLabProject(const std::filesystem::path& path)
    {
        LabRequire(std::filesystem::is_regular_file(path)&&!std::filesystem::is_symlink(path),"Expected regular lab document.");
        std::ifstream file(path,std::ios::binary);
        std::string data(16385,'\0');file.read(data.data(),static_cast<std::streamsize>(data.size()));
        LabRequire(!file.bad()&&file.gcount()>0&&file.gcount()<=16384,"Invalid lab document size.");
        data.resize(static_cast<std::size_t>(file.gcount()));return ParseLabProject(data);
    }
}
