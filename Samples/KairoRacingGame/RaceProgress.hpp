#pragma once
#include <cstdint>

namespace kairo::racing
{
    enum class Gate { Start, Checkpoint, Finish };
    // A finish counts only after visiting start and checkpoint in order.
    // Duplicate collision events cannot count another lap.
    class RaceProgress
    {
    public:
        void ResetAttempt() noexcept { m_Phase=Phase::Idle; }
        [[nodiscard]] bool Enter(Gate gate) noexcept
        {
            if(gate==Gate::Start) { m_Phase=Phase::Started; return false; }
            if(gate==Gate::Checkpoint && m_Phase==Phase::Started)
                m_Phase=Phase::Checkpoint;
            if(gate==Gate::Finish && m_Phase==Phase::Checkpoint)
            {
                ++m_Laps;
                m_Phase=Phase::Idle;
                return true;
            }
            return false;
        }
        [[nodiscard]] bool CheckpointPassed() const noexcept { return m_Phase==Phase::Checkpoint; }
        [[nodiscard]] std::uint32_t Laps() const noexcept { return m_Laps; }
    private:
        enum class Phase { Idle, Started, Checkpoint };
        Phase m_Phase=Phase::Idle;
        std::uint32_t m_Laps=0;
    };
}
