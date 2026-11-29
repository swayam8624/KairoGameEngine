#include "RaceProgress.hpp"
#include <cstdlib>
#include <iostream>
using kairo::racing::Gate;
using kairo::racing::RaceProgress;
int main()
{
    RaceProgress race;
    if(race.Enter(Gate::Finish)||race.Enter(Gate::Checkpoint)||race.Enter(Gate::Finish)||race.Laps()!=0)return 1;
    if(race.Enter(Gate::Start)||race.Enter(Gate::Finish)||race.Enter(Gate::Checkpoint)||!race.CheckpointPassed())return 2;
    if(!race.Enter(Gate::Finish)||race.Enter(Gate::Finish)||race.Laps()!=1)return 3;
    if(race.Enter(Gate::Start)||race.Enter(Gate::Checkpoint))return 4;
    race.ResetAttempt();
    if(race.Enter(Gate::Finish)||race.Laps()!=1||race.CheckpointPassed())return 5;
    if(race.Enter(Gate::Start)||race.Enter(Gate::Checkpoint)||!race.Enter(Gate::Finish)||race.Laps()!=2)return 6;
    std::cout<<"Ordered race progression and reset passed\n";
    return EXIT_SUCCESS;
}
