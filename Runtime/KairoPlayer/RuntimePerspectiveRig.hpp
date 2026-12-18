#pragma once
#include "CraftMouseLook.hpp"
#include <array>
#include <cmath>

namespace kairo::player::detail
{
    // yaw=0 faces world -Z; positive yaw turns right. Pitch is bounded
    // away from the poles to keep an orthogonal horizontal movement basis.
    class RuntimePerspectiveRig
    {
        double m_Yaw=0,m_Pitch=0;
        CraftMouseLook m_Mouse;
    public:
        void Orient(double x,double y,double z)
        {
            const double horizontal=std::hypot(x,z);
            if(!std::isfinite(horizontal)||!std::isfinite(y)||std::hypot(horizontal,y)<1e-8)
                throw std::invalid_argument("Invalid perspective camera direction.");
            m_Yaw=std::atan2(x,-z);
            m_Pitch=std::clamp(std::atan2(y,horizontal),-1.45,1.45);
            m_Mouse.Reset();
        }
        void Update(bool active,double x,double y,double turn,double tilt,double dt)
        {
            const auto mouse=m_Mouse.Observe(active,x,y);
            if(active)ApplyCraftLook(m_Yaw,m_Pitch,mouse,turn,tilt,dt);
        }
        [[nodiscard]] std::array<float,3> Forward() const
        {
            const auto cp=std::cos(m_Pitch);
            return {float(std::sin(m_Yaw)*cp),float(std::sin(m_Pitch)),float(-std::cos(m_Yaw)*cp)};
        }
        // Return an action-map vector in world X / negative-Z convention.
        // Pitch never changes walking speed or creates vertical locomotion.
        [[nodiscard]] std::array<float,2> Move(float strafe,float forward) const
        {
            const auto c=float(std::cos(m_Yaw)),s=float(std::sin(m_Yaw));
            return {strafe*c+forward*s,forward*c-strafe*s};
        }
    };
}
