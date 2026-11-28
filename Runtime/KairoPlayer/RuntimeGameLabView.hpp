#pragma once
#include "RuntimeGridCanvas.hpp"
#include "RuntimePlatformer.hpp"
#include "RuntimeStrategy.hpp"
#include "RuntimeRpgSession.hpp"
#include "RuntimeLabProject.hpp"
#include "RuntimePoseLab.hpp"
#include "RuntimeMenuFocus.hpp"
#include <array>
#include <string>
#include <string_view>
#include <vector>

namespace kairo::player::detail
{
    using GameLabColor=std::array<float,3>;
    struct GameLabRect{GridPixelRect Box;GameLabColor Tint;};
    using GameLabRects=std::vector<GameLabRect>;
    // Renderer-neutral painter order: background, map, actors and HUD.
    // A tiny viewport can yield zero scale; do not submit empty rectangles.
    inline void AddGameRect(GameLabRects& rects,GridPixelRect r,GameLabColor color)
    {
        if(r.W>0&&r.H>0)rects.push_back({r,color});
    }
    // Bound text to the authored canvas width, even on narrow levels.
    inline void GameLabText(GameLabRects& rects,const RuntimeGridCanvas& canvas,int x,int y,int available,
        std::string_view value,GameLabColor color)
    {
        for(char c:value)
        {
            if(available<6)break;
            const auto glyph=MenuGlyph(c);
            for(unsigned row=0;row<7;++row)for(unsigned col=0;col<5;++col)
                if(glyph[row]&(1u<<(4-col)))AddGameRect(rects,canvas.Rect(x+int(col),y+int(row)),color);
            x+=6;available-=6;
        }
    }
    // Translate the exact independently tested pose overlay, then add labels.
    [[nodiscard]] inline GameLabRects AnimationView(double phase,unsigned w,unsigned h)
    {
        GameLabRects result;
        for(const auto& r:PoseLabView(phase,w,h))result.push_back({r.Box,r.Color});
        RuntimeGridCanvas canvas(w,h,216,90);
        GameLabText(result,canvas,5,4,65,"SOURCE",{1,1,1});
        GameLabText(result,canvas,77,4,65,"RETARGET",{1,1,1});
        GameLabText(result,canvas,149,4,65,"IK",{1,1,1});
        GameLabText(result,canvas,149,80,65,SamplePoseLab(phase).Reached?"REACHED":"CLAMPED",{1,1,1});
        return result;
    }
    [[nodiscard]] inline GameLabRects PlatformerView(const RuntimePlatformer& game,unsigned w,unsigned h)
    {
        const auto& rows=game.Rows();
        const int columns=int(rows.front().size())*16,boardHeight=int(rows.size())*16;
        RuntimeGridCanvas canvas(w,h,columns,boardHeight+12);
        GameLabRects rects;AddGameRect(rects,canvas.Rect(0,0,columns,boardHeight+12),{.035f,.055f,.08f});
        for(int y=0;y<int(rows.size());++y)for(int x=0;x<int(rows[y].size());++x)
        {
            switch(rows[y][x])
            {
                case '#':AddGameRect(rects,canvas.Rect(x*16,y*16,16,16),{.23f,.31f,.42f});break;
                case 'H':AddGameRect(rects,canvas.Rect(x*16+1,y*16+3,14,13),{.95f,.15f,.12f});break;
                case 'C':AddGameRect(rects,canvas.Rect(x*16+5,y*16+5,6,6),{1,.75f,.15f});break;
                case 'G':AddGameRect(rects,canvas.Rect(x*16+2,y*16,12,16),{.12f,.65f,.35f});break;
                default:break;
            }
        }
        const auto& s=game.Current();
        AddGameRect(rects,canvas.Rect(s.X,s.Y,RuntimePlatformer::Width,RuntimePlatformer::Height),{.2f,.75f,1});
        const auto label=s.Won?std::string("LEVEL COMPLETE"):("COINS "+std::to_string(s.Coins)+"/"+std::to_string(game.CoinCount()));
        GameLabText(rects,canvas,4,boardHeight+2,columns-8,label,{1,1,1});return rects;
    }
    // The strategy host owns selection and cursor; the simulation owns worker
    // position, cargo and resources. Draw the exact current simulation values.
    [[nodiscard]] inline GameLabRects StrategyView(const RuntimeStrategy& game,std::size_t selected,StrategyCell cursor,unsigned w,unsigned h)
    {
        const auto& rows=game.Rows();
        const int columns=int(rows.front().size())*16,boardHeight=int(rows.size())*16;
        RuntimeGridCanvas canvas(w,h,columns,boardHeight+12);GameLabRects rects;
        AddGameRect(rects,canvas.Rect(0,0,columns,boardHeight+12),{.035f,.055f,.08f});
        for(int y=0;y<int(rows.size());++y)for(int x=0;x<int(rows[y].size());++x)
        {
            const auto c=rows[y][x];
            const GameLabColor color=c=='#'?GameLabColor{.22f,.27f,.33f}:c=='B'?GameLabColor{.1f,.55f,.8f}:
                c=='R'&&game.Stock({x,y})?GameLabColor{.8f,.55f,.1f}:GameLabColor{.12f,.17f,.15f};
            AddGameRect(rects,canvas.Rect(x*16,y*16,15,15),color);
        }
        for(std::size_t i=0;i<game.Units().size();++i)
        {
            const auto& u=game.Units()[i];const auto p=u.Position;
            AddGameRect(rects,canvas.Rect(p.X*16+2,p.Y*16+2,12,12),i==selected?GameLabColor{.3f,1,.6f}:GameLabColor{.7f,.85f,.9f});
            if(u.Cargo)AddGameRect(rects,canvas.Rect(p.X*16+3,p.Y*16+3,int(u.Cargo)*3,3),{1,.7f,.1f});
        }
        const int x=cursor.X*16,y=cursor.Y*16;
        AddGameRect(rects,canvas.Rect(x,y,16,1),{1,1,1});AddGameRect(rects,canvas.Rect(x,y+15,16,1),{1,1,1});
        AddGameRect(rects,canvas.Rect(x,y,1,16),{1,1,1});AddGameRect(rects,canvas.Rect(x+15,y,1,16),{1,1,1});
        const auto label=game.Won()?std::string("OBJECTIVE COMPLETE"):("STORED "+std::to_string(game.Stored())+"/"+std::to_string(game.Goal()));
        GameLabText(rects,canvas,3,boardHeight+2,columns-6,label,{1,1,1});return rects;
    }
    [[nodiscard]] inline GameLabRects QuestView(const QuestLab& q,unsigned w,unsigned h)
    {
        RuntimeGridCanvas canvas(w,h,180,100);GameLabRects rects;
        AddGameRect(rects,canvas.Rect(0,0,180,100),{.055f,.07f,.13f});
        if(const auto* node=q.Dialogue().Current())
        {
            GameLabText(rects,canvas,4,12,172,node->Text,{1,1,1});
            for(std::size_t i=0;i<node->Choices.size();++i)
            {
                const bool enabled=q.Available(i);
                AddGameRect(rects,canvas.Rect(4,28+int(i)*20,172,16),enabled?GameLabColor{.12f,.35f,.3f}:GameLabColor{.24f,.24f,.24f});
                GameLabText(rects,canvas,7,32+int(i)*20,166,std::to_string(i+1)+" "+node->Choices[i].Label,enabled?GameLabColor{1,1,1}:GameLabColor{.55f,.55f,.55f});
            }
            GameLabText(rects,canvas,4,83,172,"1 2 CHOOSE S SAVE L LOAD",{.75f,.85f,1});
        }
        else GameLabText(rects,canvas,4,40,172,q.Book().Won()?"QUEST COMPLETE":"CONVERSATION ENDED",{.3f,1,.6f});
        // Inventory is real session state, not an inferred objective label.
        GameLabText(rects,canvas,4,70,172,"CRYSTAL "+std::to_string(q.Bag().Count("crystal"))+" GOLD "+std::to_string(q.Bag().Count("gold")),{1,.75f,.2f});
        return rects;
    }
    // Present the actual authored branching graph, including locked choices.
    // Two 27-character lines fit the same native bitmap font and canvas.
    [[nodiscard]] inline GameLabRects StoryView(const StorySession& story,unsigned w,unsigned h)
    {
        RuntimeGridCanvas canvas(w,h,180,108);GameLabRects rects;
        AddGameRect(rects,canvas.Rect(0,0,180,108),{.055f,.07f,.13f});
        AddGameRect(rects,canvas.Rect(3,3,174,23),{.12f,.19f,.28f});
        GameLabText(rects,canvas,7,11,166,"STORY CAMPAIGN",{.6f,.87f,1});
        if(const auto* node=story.Dialogue.Current())
        {
            const auto& text=node->Text;
            const std::size_t first=std::min<std::size_t>(27,text.size());
            GameLabText(rects,canvas,6,31,168,std::string_view(text).substr(0,first),{1,1,1});
            if(text.size()>first)GameLabText(rects,canvas,6,40,168,std::string_view(text).substr(first),{1,1,1});
            for(std::size_t i=0;i<node->Choices.size();++i)
            {
                const auto y=53+static_cast<int>(i)*16;
                const bool active=story.Dialogue.Available(i,story.Book);
                AddGameRect(rects,canvas.Rect(5,y,170,13),active?GameLabColor{.13f,.34f,.35f}:GameLabColor{.22f,.24f,.28f});
                GameLabText(rects,canvas,9,y+3,162,std::to_string(i+1)+" "+node->Choices[i].Label,active?GameLabColor{1,1,1}:GameLabColor{.55f,.57f,.6f});
            }
        }
        else GameLabText(rects,canvas,6,42,168,story.Won()?"STORY COMPLETE":"ENDING REACHED",{.3f,1,.6f});
        GameLabText(rects,canvas,6,94,168,"1 2 CHOOSE R RESTART",{.75f,.85f,1});
        return rects;
    }

    [[nodiscard]] inline GameLabRects DefenseView(const RuntimeTowerDefense& game,DefenseCell cursor,unsigned w,unsigned h)
    {
        const int columns=game.Width()*16,boardHeight=game.Height()*16;
        RuntimeGridCanvas canvas(w,h,columns,boardHeight+24);
        GameLabRects rects;
        AddGameRect(rects,canvas.Rect(0,0,columns,boardHeight+24),{.035f,.055f,.08f});
        for(int y=0;y<game.Height();++y)for(int x=0;x<game.Width();++x)
        {
            const char tile=game.Rows()[y][x];
            const GameLabColor color=tile=='#'?GameLabColor{.2f,.24f,.30f}:
                tile=='P'?GameLabColor{.18f,.38f,.42f}:
                tile=='S'?GameLabColor{.7f,.25f,.2f}:
                tile=='E'?GameLabColor{.22f,.65f,.38f}:
                tile=='='?GameLabColor{.38f,.33f,.25f}:GameLabColor{.10f,.15f,.16f};
            AddGameRect(rects,canvas.Rect(x*16,y*16,15,15),color);
        }
        for(const auto& tower:game.Towers())
        {
            const auto p=tower.Position;
            AddGameRect(rects,canvas.Rect(p.X*16+2,p.Y*16+2,12,12),
                        tower.Level==2?GameLabColor{.28f,.8f,1}:GameLabColor{.85f,.73f,.3f});
            AddGameRect(rects,canvas.Rect(p.X*16+6,p.Y*16+1,4,8),{.9f,.93f,.95f});
        }
        for(const auto& enemy:game.Enemies())
        {
            const auto p=game.Path()[enemy.PathIndex];
            AddGameRect(rects,canvas.Rect(p.X*16+3,p.Y*16+3,10,10),{.9f,.21f,.28f});
            AddGameRect(rects,canvas.Rect(p.X*16+2,p.Y*16+1,std::min(12,int(enemy.Health)*2),2),{1,.8f,.4f});
        }
        const int x=cursor.X*16,y=cursor.Y*16;
        AddGameRect(rects,canvas.Rect(x,y,16,1),{1,1,1});
        AddGameRect(rects,canvas.Rect(x,y+15,16,1),{1,1,1});
        AddGameRect(rects,canvas.Rect(x,y,1,16),{1,1,1});
        AddGameRect(rects,canvas.Rect(x+15,y,1,16),{1,1,1});
        const auto status=game.Won()?std::string("ALL WAVES DEFEATED"):
            game.Lost()?std::string("BASE LOST - R RESTART"):
            "GOLD "+std::to_string(game.Gold())+" HP "+std::to_string(game.Lives())+
            " WAVE "+std::to_string(game.Wave())+"/"+std::to_string(game.WaveCount());
        GameLabText(rects,canvas,3,boardHeight+2,columns-6,status,{1,1,1});
        GameLabText(rects,canvas,3,boardHeight+13,columns-6,"B BUILD U UPGRADE SPACE WAVE",{.7f,.86f,1});
        return rects;
    }

}
