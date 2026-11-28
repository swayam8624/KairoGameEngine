// Exercise the exact C++23 World2D gameplay core on every new authored layout.
// A successful replay means the game can actually reach its objective, not
// merely that the Python authoring document is structurally valid.
#include "RuntimeWorld2D.hpp"
#include <array>
#include <iostream>
#include <queue>
#include <stdexcept>
#include <vector>
using namespace kairo::player::world2d;

using Cell = std::pair<int,int>;
static void check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}
static Cell cell(Box box) { return {box.X / Tile, box.Y / Tile}; }

static void topdown(const World& world, Game& game) {
    const int width = world.Width, height = world.Height;
    // Conservative avoidance: block all cells covered by a hazard or the
    // entire horizontal patrol band, so the replay is independent of timing.
    std::vector<bool> blocked(width * height);
    auto index = [width](Cell p) { return p.second * width + p.first; };
    for (int y=0; y<height; ++y) for (int x=0; x<width; ++x)
        blocked[index({x,y})] = world.Tiles.at(world.Map[y][x]).Solid;
    std::vector<Cell> goals;
    for (const auto& actor : world.Actors) {
        if (actor.Type == Kind::Collect) goals.push_back(cell(actor.Bounds));
        if (actor.Type == Kind::Hazard || actor.Type == Kind::Patrol) {
            auto b = actor.Bounds;
            for (int x=(b.X-actor.Range)/Tile; x<=(b.X+b.W-1+actor.Range)/Tile; ++x)
                for (int y=b.Y/Tile; y<=(b.Y+b.H-1)/Tile; ++y)
                    blocked[index({x,y})]=true;
        }
    }
    for (const auto& actor : world.Actors)
        if (actor.Type == Kind::Goal) goals.push_back(cell(actor.Bounds));
    constexpr std::array<Cell,4> directions{{{1,0},{-1,0},{0,1},{0,-1}}};
    for (Cell target : goals) {
        Cell start=cell(game.Player());
        std::vector<int> previous(width*height,-1);
        std::queue<Cell> queue;
        queue.push(start);previous[index(start)]=index(start);
        while (!queue.empty() && previous[index(target)]<0) {
            const auto here=queue.front();queue.pop();
            for (auto [dx,dy]:directions) {
                Cell next{here.first+dx,here.second+dy};
                if (next.first<0||next.first>=width||next.second<0||next.second>=height) continue;
                const int n=index(next);
                if (blocked[n]||previous[n]>=0) continue;
                previous[n]=index(here);queue.push(next);
            }
        }
        check(previous[index(target)]>=0,"No safe route to objective");
        std::vector<Cell> route;
        for (int at=index(target);at!=index(start);at=previous[at])
            route.push_back({at%width,at/width});
        for (auto next=route.rbegin();next!=route.rend();++next) {
            const auto here=cell(game.Player());
            for (int tick=0; tick<Tile/world.Speed && !game.Won(); ++tick)
                game.Step({next->first-here.first,next->second-here.second,false});
            check(game.Deaths()==0,"Safe replay encountered a hazard");
            if (!game.Won()) check(cell(game.Player())==*next,"Replay collided with an unexpected wall");
        }
    }
}

static void platform(Game& game) {
    // Move along the floor and perform a discrete jump over each hazard,
    // then wait for landing before walking to the next takeoff point.
    auto walk=[&](int x) {
        for(int ticks=0;game.Player().X!=x && ticks<400 && !game.Won();++ticks)
            game.Step({game.Player().X<x?1:-1,0,false});
        check(game.Won()||game.Player().X==x,"Platform walk did not reach waypoint");
    };
    for (int hazard : {9,17,25}) {
        walk((hazard-1)*Tile+2);
        game.Step({1,0,true});
        for(int i=1;i<16;++i) game.Step({1,0,false});
        for(int i=0;i<30;++i) game.Step({0,0,false});
        check(game.Deaths()==0,"Platform hazard replay failed");
    }
    walk(27*Tile+2);
    walk(29*Tile+2);
}
int main(int argc,char** argv) {
    try {
        check(argc==5,"Expected four generated world files");
        for(int i=1;i<argc;++i) {
            auto world=Load(argv[i]);
            Game game(world);
            if(world.Movement==Mode::TopDown) topdown(world,game);
            else platform(game);
            check(game.Won()&&game.Collected()==game.Total()&&game.Deaths()==0,
                  "Template replay failed to finish all objectives");
            std::cout<<argv[i]<<": completed "<<game.Collected()<<" objectives\n";
        }
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
