#pragma once
#include "RuntimePerspectiveRig.hpp"
#include <optional>
#include <algorithm>
#include <cmath>

namespace kairo::player::detail
{
    // Camera obstruction is resolved along the pivot-to-camera segment.
    // The physics adapter supplies the nearest non-trigger, non-self hit.
    // Do not force a minimum zoom that puts the lens beyond an occluder.
    inline float OrbitClearance(float distance,std::optional<float> hit)
    {
        if(!std::isfinite(distance)||distance<.25f||distance>20.f)
            throw std::invalid_argument("Invalid orbit distance.");
        if(!hit)return distance;
        if(!std::isfinite(*hit)||*hit<0||*hit>distance)
            throw std::invalid_argument("Invalid orbit obstruction distance.");
        return std::max(.001f,*hit-.15f);
    }
    // Preserve facing at rest independently of camera orbit. The visible
    // character and melee aim consume this exact world-space direction.
    class RuntimeCharacterFacing
    {
        std::array<float,2> m_Direction{0,-1};
    public:
        void Observe(float x,float z)
        {
            const float length=std::hypot(x,z);
            if(!std::isfinite(length))throw std::invalid_argument("Invalid facing velocity.");
            if(length>1e-4f)m_Direction={x/length,z/length};
        }
        [[nodiscard]] const auto& Direction() const noexcept{return m_Direction;}
        [[nodiscard]] std::array<float,2> RotationY() const noexcept
        {
            const float half=std::atan2(-m_Direction[0],-m_Direction[1])*.5f;
            return {std::sin(half),std::cos(half)};
        }
    };
}
