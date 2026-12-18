#pragma once
#include <algorithm>
#include <array>
#include <cstdlib>
#include <stdexcept>
#include <string>
#include <vector>

namespace kairo::player::detail
{
    struct DefenseCell
    {
        int X=0,Y=0;
        friend bool operator==(const DefenseCell&,const DefenseCell&)=default;
    };
    struct DefenseWave { unsigned Count=0,Health=0,Interval=0; };
    struct DefenseTower { DefenseCell Position; unsigned Level=1; };
    struct DefenseEnemy { std::size_t PathIndex=0; unsigned Health=0; };

    // Simulation owns the entire deterministic wave economy. Rendering and
    // input are clients: neither may change health, rewards or objectives.
    class RuntimeTowerDefense
    {
    public:
        RuntimeTowerDefense(std::vector<std::string> rows,unsigned gold,unsigned lives,
                            std::vector<DefenseWave> waves)
            : m_Rows(std::move(rows)),m_Waves(std::move(waves)),m_Gold(gold),m_Lives(lives)
        {
            if(m_Rows.size()<4||m_Rows.size()>16||m_Rows.front().size()<4||
               m_Rows.front().size()>20||gold>200||lives<1||lives>20||
               m_Waves.empty()||m_Waves.size()>16)
                throw std::invalid_argument("Defense dimensions or budgets invalid.");
            unsigned startCount=0,endCount=0,roadCount=0,pads=0;
            DefenseCell start{},end{};
            for(int y=0;y<Height();++y)
            {
                if(static_cast<int>(m_Rows[y].size())!=Width())
                    throw std::invalid_argument("Defense map must be rectangular.");
                for(int x=0;x<Width();++x)
                {
                    const char c=m_Rows[y][x];
                    if(c=='S'){start={x,y};++startCount;}
                    else if(c=='E'){end={x,y};++endCount;}
                    else if(c=='P')++pads;
                    else if(c!='#'&&c!='.'&&c!='=')
                        throw std::invalid_argument("Unknown defense tile.");
                    if(IsRoad({x,y}))++roadCount;
                }
            }
            if(startCount!=1||endCount!=1||!pads||roadCount<3)
                throw std::invalid_argument("Defense requires one start, one exit and build pads.");
            // Author a single contiguous lane, reject forks, disconnected
            // road fragments and loops rather than picking a hidden route.
            constexpr std::array<DefenseCell,4> offsets{{{1,0},{-1,0},{0,1},{0,-1}}};
            DefenseCell at=start,previous{-1,-1};
            m_Path.push_back(start);
            while(at!=end)
            {
                std::vector<DefenseCell> next;
                for(auto offset:offsets)
                {
                    DefenseCell candidate{at.X+offset.X,at.Y+offset.Y};
                    if(candidate!=previous&&IsRoad(candidate))next.push_back(candidate);
                }
                if(next.size()!=1||m_Path.size()>=roadCount||
                   std::find(m_Path.begin(),m_Path.end(),next.front())!=m_Path.end())
                    throw std::invalid_argument("Defense road branches or loops.");
                previous=at;at=next.front();m_Path.push_back(at);
            }
            if(m_Path.size()!=roadCount)
                throw std::invalid_argument("Defense road contains disconnected tiles.");
            for(const auto& wave:m_Waves)
                if(!wave.Count||wave.Count>60||!wave.Health||wave.Health>20||
                   !wave.Interval||wave.Interval>20)
                    throw std::invalid_argument("Defense wave outside limits.");
        }
        [[nodiscard]] int Width() const{return static_cast<int>(m_Rows.front().size());}
        [[nodiscard]] int Height() const{return static_cast<int>(m_Rows.size());}
        [[nodiscard]] const auto& Rows() const{return m_Rows;}
        [[nodiscard]] const auto& Path() const{return m_Path;}
        [[nodiscard]] const auto& Towers() const{return m_Towers;}
        [[nodiscard]] const auto& Enemies() const{return m_Enemies;}
        [[nodiscard]] unsigned Gold() const{return m_Gold;}
        [[nodiscard]] unsigned Lives() const{return m_Lives;}
        [[nodiscard]] unsigned Wave() const{return m_Wave;}
        [[nodiscard]] unsigned WaveCount() const{return static_cast<unsigned>(m_Waves.size());}
        [[nodiscard]] unsigned Spawned() const{return m_Spawned;}
        [[nodiscard]] unsigned Defeated() const{return m_Defeated;}
        [[nodiscard]] bool Active() const{return m_Active;}
        [[nodiscard]] bool Lost() const{return m_Lives==0;}
        [[nodiscard]] bool Won() const{return !Lost()&&!m_Active&&m_Wave==WaveCount();}
        [[nodiscard]] bool Build(DefenseCell cell)
        {
            if(Lost()||Won()||!Inside(cell)||m_Rows[cell.Y][cell.X]!='P'||m_Gold<4||
               FindTower(cell)!=m_Towers.end())return false;
            m_Towers.push_back({cell,1});m_Gold-=4;return true;
        }
        [[nodiscard]] bool Upgrade(DefenseCell cell)
        {
            if(Lost()||Won()||m_Gold<5)return false;
            auto tower=FindTower(cell);
            if(tower==m_Towers.end()||tower->Level>=2)return false;
            ++tower->Level;m_Gold-=5;return true;
        }
        [[nodiscard]] bool StartWave()
        {
            if(Lost()||m_Active||m_Wave==WaveCount())return false;
            m_Active=true;m_Spawned=0;m_SpawnDelay=0;++m_Wave;return true;
        }
        void Tick()
        {
            if(!m_Active||Lost())return;
            const auto& wave=m_Waves[m_Wave-1];
            if(m_Spawned<wave.Count)
            {
                if(m_SpawnDelay==0)
                {
                    m_Enemies.push_back({0,wave.Health});++m_Spawned;
                    m_SpawnDelay=wave.Interval-1;
                }
                else --m_SpawnDelay;
            }
            // Each tower shoots once per simulation tick at the closest enemy
            // to the exit, with stable insertion order breaking equal progress.
            for(const auto& tower:m_Towers)
            {
                auto target=m_Enemies.end();
                for(auto it=m_Enemies.begin();it!=m_Enemies.end();++it)
                {
                    const auto pos=m_Path[it->PathIndex];
                    const int distance=std::abs(pos.X-tower.Position.X)+std::abs(pos.Y-tower.Position.Y);
                    if(it->Health&&distance<=2&&
                       (target==m_Enemies.end()||it->PathIndex>target->PathIndex))target=it;
                }
                if(target!=m_Enemies.end())target->Health-=std::min(target->Health,tower.Level);
            }
            std::erase_if(m_Enemies,[this](const DefenseEnemy& enemy)
            {
                if(enemy.Health)return false;
                m_Gold+=2;++m_Defeated;return true;
            });
            // The path index changes only after attacks. Reaching the exit
            // costs one life and removes that enemy exactly once.
            for(auto& enemy:m_Enemies)++enemy.PathIndex;
            std::erase_if(m_Enemies,[this](const DefenseEnemy& enemy)
            {
                if(enemy.PathIndex<m_Path.size()-1)return false;
                if(m_Lives)--m_Lives;
                return true;
            });
            if(Lost()||(m_Spawned==wave.Count&&m_Enemies.empty()))m_Active=false;
        }
    private:
        [[nodiscard]] bool Inside(DefenseCell p) const{return p.X>=0&&p.Y>=0&&p.X<Width()&&p.Y<Height();}
        [[nodiscard]] bool IsRoad(DefenseCell p) const
        {
            if(!Inside(p))return false;
            const char c=m_Rows[p.Y][p.X];return c=='S'||c=='E'||c=='=';
        }
        std::vector<DefenseTower>::iterator FindTower(DefenseCell cell)
        {
            return std::find_if(m_Towers.begin(),m_Towers.end(),[cell](const auto& t){return t.Position==cell;});
        }
        std::vector<std::string> m_Rows;
        std::vector<DefenseWave> m_Waves;
        std::vector<DefenseCell> m_Path;
        std::vector<DefenseTower> m_Towers;
        std::vector<DefenseEnemy> m_Enemies;
        unsigned m_Gold=0,m_Lives=0,m_Wave=0,m_Spawned=0,m_SpawnDelay=0,m_Defeated=0;
        bool m_Active=false;
    };
}
