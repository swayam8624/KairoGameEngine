#include "RuntimePerspectiveRig.hpp"
#include "RuntimeOrbitRig.hpp"
#include "RuntimeProjectileFlight.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace kairo::player::detail;
void require(bool value,const char* text){if(!value)throw std::runtime_error(text);}
bool near(double a,double b){return std::abs(a-b)<1e-5;}
int main()
{
    try
    {
        RuntimePerspectiveRig rig;
        rig.Orient(0,0,-1);
        auto forward=rig.Forward();
        require(near(forward[0],0)&&near(forward[1],0)&&near(forward[2],-1),"Default view is not -Z");
        rig.Orient(1,0,0);
        auto move=rig.Move(0,1);
        require(near(move[0],1)&&near(move[1],0),"Forward motion does not follow view yaw");
        move=rig.Move(1,0);
        require(near(move[0],0)&&near(move[1],-1),"Right strafe not orthogonal to view");
        rig.Orient(1,1,0);
        forward=rig.Forward();
        require(near(std::hypot(forward[0],forward[1],forward[2]),1)&&forward[1]>0,"Aim is not a unit vector");
        move=rig.Move(0,1);
        require(near(move[0],1)&&near(move[1],0),"Pitch changed planar movement");
        rig.Orient(0,0,-1);
        rig.Update(true,100,100,0,0,0);
        require(near(rig.Forward()[0],0),"First cursor sample moved camera");
        rig.Update(true,200,80,0,0,.01);
        require(rig.Forward()[0]>0&&rig.Forward()[1]>0,"Mouse look directions incorrect");
        auto prior=rig.Forward();
        rig.Update(false,10000,10000,1,1,1);
        rig.Update(true,10000,10000,0,0,0);
        require(rig.Forward()==prior,"Focus regain introduced camera jump");
        for(int i=0;i<100;++i)rig.Update(true,10000,10000,0,1,.1);
        forward=rig.Forward();
        require(forward[1]<1&&std::hypot(forward[0],forward[2])>.1,"Pitch pole not clamped");
        // Existing projectile kernel must retain the vertical component of aim.
        RuntimeProjectileFlight flights;
        require(flights.Launch({0,1,0},{0,1,-1},8,10),"Projectile launch failed");
        flights.Step(.1,[](auto,auto,double){return std::optional<std::uint32_t>{};},[](auto){});
        require(flights.Size()==1&&flights.Flights()[0].Position[1]>1&&flights.Flights()[0].Position[2]<0,
                "View-directed projectile lost vertical travel");
        require(near(OrbitClearance(4,{}),4),"Unobstructed orbit distance changed");
        require(near(OrbitClearance(4,2.f),1.85),"Camera crossed obstruction padding");
        require(OrbitClearance(4,.03f)<.03f,"Near obstacle forced camera through wall");
        bool rejected=false;
        try{(void)OrbitClearance(4,5.f);}catch(const std::invalid_argument&){rejected=true;}
        require(rejected,"Out-of-range collision accepted");
        RuntimeCharacterFacing facing;
        facing.Observe(1,0);
        require(near(facing.Direction()[0],1)&&near(facing.Direction()[1],0),"Facing did not follow movement");
        const auto rotation=facing.RotationY();
        require(near(-2*rotation[0]*rotation[1],1),"Visible rotation did not face +X");
        facing.Observe(0,0);
        require(near(facing.Direction()[0],1),"Idle lost previous facing");
        facing.Observe(0,1);
        require(near(facing.Direction()[1],1),"Reverse facing incorrect");
        std::cout<<"Third-person orbit clearance and character-facing tests passed\n";
        std::cout<<"First-person perspective and 3D projectile tests passed\n";
    }
    catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
