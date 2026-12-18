// TEACHING MAP: Player is the composition root, not a monolithic engine.
// Parse CLI and validate portable RuntimeProject before native device creation;
// then construct physics, audio, input, gameplay/logic and RendererRuntime
// adapters from the same authoritative EngineCore scene.
//
// Frame order: poll OS/window input, capture named actions, advance bounded
// fixed physics substeps (controller/logic hooks), deliver contact events,
// update gameplay/animation/audio, extract RenderScene, submit camera and
// draw the native frame. RuntimePhysicsBridge maps authored Entity to BodyID;
// RealtimeSceneBridge maps AssetID to transient renderer handles.
//
// --validate-only skips native window creation. --smoke requests a bounded
// capture and tests nonuniform pixels, not complete graphics correctness or
// mathematical certification of physics.

#include "RuntimeFrameClock.hpp"
#include "RuntimePerspectiveRig.hpp"
#include "RuntimeOrbitRig.hpp"
#include "RuntimePlatformerProject.hpp"
#include "World2DCampaignProject.hpp"
#include "RuntimeCollectibleRun.hpp"
#include "RuntimeProximityTriggers.hpp"
#include "RuntimeGameplayEvents.hpp"
#include "RuntimeProgressCheckpoint.hpp"
#include "CraftSaveFile.hpp"
#include <algorithm>
#include <vector>
#include "RuntimeNativeAudioOutput.hpp"
#include <memory>
#include <exception>
#include <thread>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <optional>
#include <string>
#include <stdexcept>
#include <string_view>

import Kairo.Assets.AssetID;
import Kairo.EngineCore.InputMap;
import Kairo.EngineCore.Input;
import Kairo.EngineCore.Entity;
import Kairo.Foundation.Math;
import Kairo.Foundation.PhysicsEngine;
import Kairo.Player.RuntimeProject;
import Kairo.Player.RuntimeRenderBridge;
import Kairo.Player.RuntimeAudioBridge;
import Kairo.Player.RuntimeSceneAudioBridge;
import Kairo.Player.RuntimePhysicsBridge;
import Kairo.Player.RuntimeDoorBridge;
import Kairo.Player.RuntimeHealthBridge;
import Kairo.Player.RuntimeCombatBridge;
import Kairo.Player.RuntimeCombatPresentationBridge;
import Kairo.Player.RuntimeParticles3DBridge;
import Kairo.Player.RuntimeEnemyBridge;
import Kairo.Player.RuntimeCharacterMotorBridge;
import Kairo.Player.RuntimePlayerControllerBridge;
import Kairo.Player.RuntimeInputBridge;
import Kairo.Player.RuntimeLogicBridge;
import Kairo.Player.RuntimeNativeGameplayBridge;
import Kairo.Player.RuntimeProductionSystemsBridge;
import Kairo.Player.RuntimeShippingBridge;
import Kairo.Player.RuntimeMenuHost;
import Kairo.Player.RuntimePackaging;
import Kairo.Renderer;
#include "OverlayBackend.hpp"

namespace kairo::player::detail
{
    int RunPlatformerProject(RuntimePlatformer game,const std::string& title,
        kairo::renderer::GraphicsBackend backend,bool smoke);
}

namespace kairo::player::world2d
{
    void ValidateWorldLogic(const CampaignProject& campaign,const kairo::player::RuntimeProject& project);
    void ValidateWorldAudio(const CampaignProject& campaign,const std::filesystem::path& root);
    int Run(CampaignProject campaign,const kairo::player::RuntimeProject& project,
        kairo::renderer::GraphicsBackend backend,bool smoke,bool rectangles,bool logicTrace);
}

namespace
{
    struct Arguments final
    {
        std::filesystem::path Project;
        bool ValidateOnly = false;
        bool SmokeTest = false;
        bool AimSmoke = false;
        bool OrbitSmoke = false;
        bool World2DRectangles = false;
        bool World2DLogicTrace = false;
        bool ReplacePackage = false;
        std::optional<std::string> PackageProfile;
        std::optional<std::filesystem::path> ProgressFile;
        std::optional<kairo::assets::AssetID> LogicTraceSession;
        std::optional<kairo::renderer::GraphicsBackend> BackendOverride;
    };

// Calls the same fixed time step on controllers, logic and native gameplay hooks; timing must
// agree with the physics bridge.
    class RuntimeFixedStepFanout final : public kairo::player::RuntimeFixedStepListener
    {
    public:
        RuntimeFixedStepFanout(kairo::player::RuntimePlayerControllerBridge& playerController,
            kairo::player::RuntimeLogicBridge& logic,
            kairo::player::RuntimeNativeGameplayBridge& native, kairo::player::RuntimeDoorBridge& doors,
            kairo::player::RuntimeHealthBridge& health, kairo::player::RuntimeCombatBridge& combat,
            kairo::player::RuntimeEnemyBridge& enemies)
            : m_PlayerController(playerController), m_Logic(logic), m_Native(native), m_Doors(doors), m_Health(health), m_Combat(combat), m_Enemies(enemies) {}

        void BeforePhysicsStep(float fixedDeltaSeconds) override
        {
            m_Doors.BeforePhysicsStep(fixedDeltaSeconds);
            m_PlayerController.BeforePhysicsStep(fixedDeltaSeconds);
            if(m_Health.AfterCharacterStep(m_Enemies.Step(fixedDeltaSeconds))){m_PlayerController.ClearInput();m_Combat.ClearInput();m_Combat.CancelFlights();}
            m_Combat.Step(fixedDeltaSeconds);
            m_Logic.BeforePhysicsStep(fixedDeltaSeconds);
            m_Native.BeforePhysicsStep(fixedDeltaSeconds);
        }

    private:
        kairo::player::RuntimePlayerControllerBridge& m_PlayerController;
        kairo::player::RuntimeLogicBridge& m_Logic;
        kairo::player::RuntimeNativeGameplayBridge& m_Native;
        kairo::player::RuntimeDoorBridge& m_Doors;
        kairo::player::RuntimeHealthBridge& m_Health;
        kairo::player::RuntimeCombatBridge& m_Combat;
        kairo::player::RuntimeEnemyBridge& m_Enemies;
    };

    [[nodiscard]] Arguments ParseArguments(int count, char** values)
    {
        if (count < 2)
            throw std::invalid_argument(
                "Usage: KairoPlayer <Project.kproject> [--renderer auto|vulkan|metal|d3d12|opengl] "
                "[--validate|--smoke|--aim-smoke|--orbit-smoke|--package <profile> [--replace]] [--progress-file <path.kprogress>] [--logic-trace <session-uuid>]");
        Arguments result;
        result.Project = values[1];
        for (int index = 2; index < count; ++index)
        {
            const std::string_view option = values[index];
            if (option == "--validate") result.ValidateOnly = true;
            else if (option == "--smoke") result.SmokeTest = true;
            else if (option == "--aim-smoke") {result.SmokeTest = true;result.AimSmoke = true;}
            else if (option == "--orbit-smoke") {result.SmokeTest = true;result.OrbitSmoke = true;}
            else if (option == "--world2d-logic-trace") result.World2DLogicTrace = true;
            else if (option == "--world2d-rectangles") result.World2DRectangles = true;
            else if (option == "--package")
            {
                if (result.PackageProfile.has_value())
                    throw std::invalid_argument("--package may be specified only once.");
                if (++index >= count) throw std::invalid_argument("--package requires an exact build-profile name.");
                result.PackageProfile = values[index];
            }
            else if (option == "--logic-trace")
            {
                if(result.LogicTraceSession||++index>=count)
                    throw std::invalid_argument("--logic-trace requires one session UUID.");
                result.LogicTraceSession=kairo::assets::AssetID::Parse(values[index]);
            }
            else if (option == "--progress-file")
            {
                if(result.ProgressFile||++index>=count)
                    throw std::invalid_argument("--progress-file requires one explicit path.");
                result.ProgressFile=values[index];
            }
            else if (option == "--replace") result.ReplacePackage = true;
            else if (option == "--renderer")
            {
                if (++index >= count)
                    throw std::invalid_argument(
                        "--renderer requires auto, vulkan, metal, d3d12, or opengl.");
                result.BackendOverride =
                    kairo::renderer::ParseGraphicsBackend(values[index]);
            }
            else throw std::invalid_argument("Unknown KairoPlayer option: " + std::string(option));
        }
        const unsigned operationCount = static_cast<unsigned>(result.ValidateOnly) +
            static_cast<unsigned>(result.SmokeTest) + static_cast<unsigned>(result.PackageProfile.has_value());
        if(result.AimSmoke&&result.OrbitSmoke)throw std::invalid_argument("Choose one perspective smoke.");
        if (operationCount > 1u)
            throw std::invalid_argument("--validate, --smoke, and --package are mutually exclusive operations.");
        if (result.ReplacePackage && !result.PackageProfile.has_value())
            throw std::invalid_argument("--replace is valid only with --package.");
        if(result.ProgressFile&&(result.ValidateOnly||result.PackageProfile))
            throw std::invalid_argument("--progress-file is for play or explicit smoke only.");
        if(result.LogicTraceSession&&(result.ValidateOnly||result.PackageProfile))
            throw std::invalid_argument("--logic-trace is for play or smoke only.");
        return result;
    }
}

// Build runtime services from one validated project. The exception
// boundary reports errors; each owner remains responsible for RAII cleanup.
int main(int argc, char** argv)
{
    try
    {
        const Arguments arguments = ParseArguments(argc, argv);
        kairo::player::RuntimeProject project(arguments.Project);
        std::cout << "Loaded " << project.Descriptor().Name << "\n"
                  << "  assets: " << project.Assets().Size() << "\n"
                  << "  entities: " << project.Scene().Size() << "\n"
                  << "  startup scene: " << project.Descriptor().StartupScene.generic_string() << '\n';
        // A canonical opt-in file selects the bounded 2D runtime. The regular
        // project descriptor, containment rules and package pipeline remain shared.
        const auto worldFile=project.Root()/"Config/World.k2d";
        const bool worldProject=project.Descriptor().StartupScene.generic_string()=="Scenes/World2D.kscene";
        if(!worldProject&&(std::filesystem::exists(worldFile)||std::filesystem::is_symlink(worldFile)))
            throw std::invalid_argument("World2D file requires the reserved 2D startup scene.");
        if(arguments.World2DLogicTrace&&(!worldProject||arguments.ValidateOnly||arguments.PackageProfile))
            throw std::invalid_argument("--world2d-logic-trace is only for World2D play or smoke.");
        if(arguments.World2DRectangles&&(!worldProject||arguments.ValidateOnly||arguments.PackageProfile))
            throw std::invalid_argument("--world2d-rectangles is only for World2D play or smoke.");
        if(worldProject)
        {
            if(arguments.AimSmoke||arguments.OrbitSmoke)throw std::invalid_argument("Perspective smoke requires a 3D combat project.");
            if(project.Scene().Size()!=0||project.Assets().Size()!=0||arguments.ProgressFile||arguments.LogicTraceSession)
                throw std::invalid_argument("World2D uses its own inline asset scene; 3D progress and logic tracing are unavailable.");
            auto campaign=kairo::player::world2d::LoadCampaignProject(project.Root());
            const auto* move=project.InputMap().FindAction("Move");
            if(!move||move->Type!=kairo::engine::InputActionValueType::Axis2D)
                throw std::invalid_argument("World2D requires a Move axis2d action.");
            for(const auto* name:{"Jump","Quit","Pause","Restart","NewGame"})
                if(const auto* action=project.InputMap().FindAction(name);
                    action&&action->Type!=kairo::engine::InputActionValueType::Button)
                    throw std::invalid_argument(std::string("World2D requires a button action: ")+name);
            kairo::player::world2d::ValidateWorldLogic(campaign,project);
            if(arguments.ValidateOnly||arguments.PackageProfile)kairo::player::world2d::ValidateWorldAudio(campaign,project.Root());
            if(arguments.ValidateOnly){std::cout<<"Validated native World2D project\n";return 0;}
            if(arguments.PackageProfile)
            {
                const auto package=kairo::player::PackageRuntimeProject(project,
                    {*arguments.PackageProfile,argv[0],arguments.ReplacePackage});
                std::cout<<"Packaged "<<package.ProjectFileCount<<" project files to "<<package.OutputDirectory<<'\n';
                return 0;
            }
            const auto backend=kairo::player::detail::SelectOverlayBackend(
                arguments.BackendOverride.value_or(
                    kairo::renderer::ParseGraphicsBackend(project.Descriptor().GraphicsBackend)),
                kairo::renderer::CompiledGraphicsBackends(), kairo::renderer::CurrentHostPlatform());
            return kairo::player::world2d::Run(std::move(campaign),project,backend,arguments.SmokeTest,arguments.World2DRectangles,arguments.World2DLogicTrace);
        }
        const auto tileFile=project.Root()/"Config/Platformer.k2d";
        const bool platformerProject=project.Descriptor().StartupScene.generic_string()=="Scenes/Platformer.kscene";
        if(!platformerProject&&(std::filesystem::exists(tileFile)||std::filesystem::is_symlink(tileFile)))
            throw std::invalid_argument("Platformer tile file requires the reserved 2D startup scene.");
        if(platformerProject)
        {
            if(project.Scene().Size()!=0||project.Assets().Size()!=0||arguments.ProgressFile||arguments.LogicTraceSession)
                throw std::invalid_argument("2D platformer projects require an empty 3D scene/asset registry and no 3D progress file.");
            if(arguments.AimSmoke||arguments.OrbitSmoke)throw std::invalid_argument("Perspective smoke requires a 3D combat project.");
            auto rows=kairo::player::detail::LoadPlatformerProject(
                project.RequireProjectFile("Config/Platformer.k2d","platformer document"));
            if(arguments.ValidateOnly){std::cout<<"Validated native 2D platformer project\n";return 0;}
            if(arguments.PackageProfile)
            {
                const auto package=kairo::player::PackageRuntimeProject(project,
                    {*arguments.PackageProfile,argv[0],arguments.ReplacePackage});
                std::cout<<"Packaged "<<package.ProjectFileCount<<" project files to "<<package.OutputDirectory<<'\n';
                return 0;
            }
            const auto backend=kairo::player::detail::SelectOverlayBackend(
                arguments.BackendOverride.value_or(
                    kairo::renderer::ParseGraphicsBackend(project.Descriptor().GraphicsBackend)),
                kairo::renderer::CompiledGraphicsBackends(), kairo::renderer::CurrentHostPlatform());
            return kairo::player::detail::RunPlatformerProject(
                kairo::player::detail::RuntimePlatformer(std::move(rows)),project.Descriptor().Name,backend,arguments.SmokeTest);
        }
        kairo::player::RuntimePhysicsBridge physics(project.Scene());
        kairo::player::RuntimeAudioBridge audio(project);
        std::unique_ptr<kairo::player::detail::RuntimeNativeAudioOutput> audioOutput;
        if(!arguments.SmokeTest&&audio.LoadedClipCount()!=0)
        {
            try
            {
                audioOutput=std::make_unique<kairo::player::detail::RuntimeNativeAudioOutput>(audio.OutputSampleRate());
                if(!audioOutput->Enabled())
                {
                    std::cerr<<"Native audio output unavailable on this host; using headless mixer.\n";
                    audioOutput.reset();
                }
            }
            catch(const std::exception& error)
            {
                std::cerr<<"Native audio output unavailable: "<<error.what()<<"; using headless mixer.\n";
            }
        }
        kairo::player::RuntimeSceneAudioBridge sceneAudio(project.Scene(), audio);
        kairo::player::RuntimeInputBridge input(project.InputMap());
        kairo::player::RuntimeCharacterMotorBridge characterMotor(project.Scene(), physics);
        kairo::player::RuntimePlayerControllerBridge playerController(
            project.Scene(), characterMotor);
        if (playerController.ControllerCount() != 0u && !input.HasAction("Move"))
            throw std::invalid_argument(
                "A kairo.player-controller entity requires a project input action named 'Move'.");
        kairo::player::RuntimeCombatBridge combat(project,physics,playerController.PrimaryController());
        if(combat.Enabled())std::cout<<"  combat: enabled\n";
        kairo::player::RuntimeCombatPresentationBridge combatPresentation(project,combat,playerController.PrimaryController());
        if(combatPresentation.MarkerCount())std::cout<<"  projectile markers: "<<combatPresentation.MarkerCount()<<'\n';
        kairo::player::RuntimeParticles3DBridge particles(project);
        if(particles.Capacity())std::cout<<"  3D mesh particle slots: "<<particles.Capacity()<<'\n';
        kairo::player::RuntimeHealthBridge health(project,physics,characterMotor,playerController.PrimaryController());
        if(health.Enabled())std::cout<<"  health: "<<health.Health()<<'/'<<health.Maximum()<<'\n';
        kairo::player::RuntimeEnemyBridge enemies(project,physics,characterMotor,playerController.PrimaryController(),health.Enabled());
        if(enemies.Size())std::cout<<"  enemies: "<<enemies.Size()<<'\n';
        kairo::player::RuntimeDoorBridge doors(project,physics,playerController.PrimaryController());
        if(doors.Size())std::cout<<"  sliding doors: "<<doors.Size()<<'\n';
        kairo::player::RuntimeLogicBridge logic(project, physics,arguments.LogicTraceSession);
        kairo::player::RuntimeNativeGameplayBridge nativeGameplay(
            project, kairo::player::PlayerNativeGameplayRegistry());
        kairo::player::RuntimeProductionSystemsBridge production(project);
        kairo::player::RuntimeShippingBridge shipping(project);
        std::cout << "  audio clips: " << audio.LoadedClipCount() << '\n'
                  << "  player controllers: " << playerController.ControllerCount() << '\n'
                  << "  native behaviours: " << nativeGameplay.InstanceCount() << '\n'
                  << "  production systems: " << (production.Enabled() ? "enabled" : "disabled") << '\n';
        // Opt-in objectives use ordinary authored visual leaf entities. The
        // narrow contract does not disable live physics or logic objects.
        kairo::player::detail::RuntimeCollectibleRun collectibleRun;
        for(const auto entity:project.Scene().Entities())
            if(project.Scene().IsActiveInHierarchy(entity)&&project.Scene().HasTag(entity,"kairo.collectible"))
            {
                if(project.Scene().HasRigidBody(entity)||project.Scene().HasCollider(entity)||
                    project.Scene().HasLogic(entity)||!project.Scene().Children(entity).empty()||
                    (!project.Scene().HasMeshRenderer(entity)&&!project.Scene().HasSceneInstance(entity)))
                    throw std::invalid_argument("Collectibles must be leaf visual-only entities.");
                const auto p=project.Scene().WorldTransform(entity).Translation;
                collectibleRun.Add(entity.Value,{p.x,p.y,p.z});
            }
        if(collectibleRun.Total()&&!playerController.PrimaryController())
            throw std::invalid_argument("Collectible objective requires a player controller.");
        if(collectibleRun.Total())
            std::cout<<"  collectible goals: "<<collectibleRun.Total()<<'\n';
        // An optional data-only trigger document binds to explicitly opted-in
        // static visual root leaves. No physics bodies or gameplay owners are
        // silently enabled/disabled by the visual trigger adapter.
        std::optional<kairo::player::detail::RuntimeProximityTriggers> triggers;
        kairo::player::detail::TriggerVisuals triggerVisuals;
        std::vector<std::filesystem::path> progressSources;
        std::vector<std::uint32_t> triggerRuleIDs;
        if(std::filesystem::exists(project.Root()/"Config/Triggers.ktrigger"))
        {
            const auto path=project.RequireProjectFile("Config/Triggers.ktrigger","trigger document");
            progressSources.push_back(path);
            const auto bytes=kairo::player::detail::ReadCraftSaveFile(path,kairo::player::detail::MaximumTriggerBytes);
            const std::string document(bytes.begin(),bytes.end());
            const auto rules=kairo::player::detail::ParseTriggerRules(document);
            for(const auto& rule:rules)
            {
                triggerRuleIDs.push_back(rule.ID);
                const kairo::engine::Entity entity{rule.Target};
                const auto& scene=project.Scene();
                if(!scene.Contains(entity)||!scene.HasTag(entity,"kairo.trigger-visual")||
                    scene.HasTag(entity,"kairo.collectible")||scene.HasTag(entity,"kairo.player-controller")||
                    scene.Parent(entity)||!scene.Children(entity).empty()||
                    scene.HasRigidBody(entity)||scene.HasCollider(entity)||scene.HasLogic(entity)||
                    scene.HasCamera(entity)||scene.HasLight(entity)||scene.HasEnvironment(entity)||
                    scene.HasAudioEmitter(entity)||scene.HasAudioListener(entity)||
                    (!scene.HasMeshRenderer(entity)&&!scene.HasSceneInstance(entity)))
                    throw std::invalid_argument("Trigger target must be an opted-in visual-only root leaf.");
                triggerVisuals.emplace(rule.Target,scene.IsActiveInHierarchy(entity));
            }
            triggers.emplace(document);
            if(triggers->Size()&&!playerController.PrimaryController())
                throw std::invalid_argument("Proximity triggers require a player controller.");
            std::cout<<"  proximity triggers: "<<triggers->Size()<<'\n';
        }
        // Progress is explicitly opt-in and stored outside the authored
        // project tree, so personal state cannot enter a release payload.
        std::optional<std::filesystem::path> progressPath;
        std::uint64_t progressIdentity=0;
        if(arguments.ProgressFile)
        {
            if(!collectibleRun.Total()&&(!triggers||!triggers->Size()))
                throw std::invalid_argument("Project has no persistent objective or trigger state.");
            const auto requested=std::filesystem::absolute(*arguments.ProgressFile);
            if(requested.extension()!=".kprogress"||std::filesystem::is_symlink(requested))
                throw std::invalid_argument("Progress requires a regular .kprogress path.");
            progressPath=std::filesystem::canonical(requested.parent_path())/requested.filename();
            const auto relative=progressPath->lexically_relative(project.Root());
            if(!relative.empty()&&*relative.begin()!="..")
                throw std::invalid_argument("Progress file must be outside the authored project.");
            progressSources.push_back(std::filesystem::canonical(arguments.Project));
            progressSources.push_back(project.RequireProjectFile(project.Descriptor().StartupScene,"progress scene"));
            progressIdentity=kairo::player::detail::ProgressIdentity(progressSources);
            if(std::filesystem::exists(*progressPath))
            {
                kairo::player::detail::LoadProgress(*progressPath,progressIdentity,collectibleRun,triggers,triggerVisuals);
                for(const auto& goal:collectibleRun.Goals())
                    if(goal.Collected)project.Scene().SetEnabled(kairo::engine::Entity{goal.ID},false);
                for(const auto& [id,enabled]:triggerVisuals)
                    project.Scene().SetEnabled(kairo::engine::Entity{id},enabled);
                std::cout<<"Restored objective progress: "<<collectibleRun.Score()<<"/"<<collectibleRun.Total()<<'\n';
            }
        }
        const auto saveProgress=[&]{
            if(progressPath)
            {
                kairo::player::detail::SaveProgress(*progressPath,progressIdentity,collectibleRun,triggers,triggerVisuals);
                std::cout<<"Saved objective progress.\n";
            }
        };
        // Visibility actions own a distinct visual-only tag; door actions
        // delegate to the existing door owner. Reject overlapping
        // owners at load, and require every source to be authored and known.
        using GameplayEvent=kairo::player::detail::GameplayEvent;
        using GameplayActionKind=kairo::player::detail::GameplayActionKind;
        std::optional<kairo::player::detail::RuntimeGameplayEvents> gameplayEvents;
        if(std::filesystem::exists(project.Root()/"Config/Events.kevent"))
        {
            if(arguments.ProgressFile)
                throw std::invalid_argument("Gameplay event rules are session-local; progress restore is unsupported.");
            const auto path=project.RequireProjectFile("Config/Events.kevent","gameplay event document");
            const auto bytes=kairo::player::detail::ReadCraftSaveFile(path,65536);
            const std::string document(bytes.begin(),bytes.end());
            const auto rules=kairo::player::detail::ParseGameplayEvents(document);
            const auto& scene=project.Scene();
            for(const auto& rule:rules)
            {
                const auto source=rule.Source;
                const bool known=rule.Event==GameplayEvent::Begin||
                    (rule.Event==GameplayEvent::Complete&&collectibleRun.Total())||
                    (rule.Event==GameplayEvent::Collected&&std::any_of(collectibleRun.Goals().begin(),collectibleRun.Goals().end(),
                        [&](const auto& goal){return goal.ID==source;}))||
                    (rule.Event==GameplayEvent::Trigger&&std::find(triggerRuleIDs.begin(),triggerRuleIDs.end(),source)!=triggerRuleIDs.end())||
                    (rule.Event==GameplayEvent::Defeated&&combat.HasTarget(source));
                if(!known)throw std::invalid_argument("Unknown gameplay event source.");
                const kairo::engine::Entity target{rule.Target};
                if(rule.Kind!=GameplayActionKind::Visibility)
                {
                    if(!doors.HasDoor(target))throw std::invalid_argument("Gameplay event door target must be a registered door.");
                    continue;
                }
                if(!scene.Contains(target)||!scene.HasTag(target,"kairo.event-visual")||
                    scene.HasTag(target,"kairo.collectible")||scene.HasTag(target,"kairo.trigger-visual")||
                    scene.HasTag(target,"kairo.player-controller")||scene.HasTag(target,"kairo.damageable")||
                    scene.HasTag(target,"kairo.enemy")||scene.HasTag(target,"kairo.sliding-door")||
                    scene.Parent(target)||!scene.Children(target).empty()||scene.HasRigidBody(target)||
                    scene.HasCollider(target)||scene.HasLogic(target)||scene.HasCamera(target)||scene.HasLight(target)||
                    scene.HasEnvironment(target)||scene.HasAudioEmitter(target)||scene.HasAudioListener(target)||
                    (!scene.HasMeshRenderer(target)&&!scene.HasSceneInstance(target)))
                    throw std::invalid_argument("Gameplay event target must be an opted-in visual-only root.");
            }
            gameplayEvents.emplace(document);
            std::cout<<"  gameplay event rules: "<<rules.size()<<'\n';
        }
        const auto dispatchEvent=[&](GameplayEvent event,std::uint32_t source){
            if(!gameplayEvents)return;
            for(const auto& action:gameplayEvents->Dispatch(event,source))
            {
                const kairo::engine::Entity target{action.Target};
                if(action.Kind!=GameplayActionKind::Visibility)
                {
                    using Command=kairo::player::RuntimeDoorCommand;
                    const auto command=action.Kind==GameplayActionKind::DoorOpen?Command::Open:
                        action.Kind==GameplayActionKind::DoorLock?Command::Lock:Command::Automatic;
                    doors.Command(target,command);
                    const auto label=command==Command::Open?"door-open ":command==Command::Lock?"door-lock ":"door-auto ";
                    std::cout<<"Gameplay event "<<action.Rule<<": "<<label<<action.Target<<'\n';
                    continue;
                }
                if(!project.Scene().Contains(target))continue;
                project.Scene().SetEnabled(target,action.Enable);
                std::cout<<"Gameplay event "<<action.Rule<<": "<<(action.Enable?"show ":"hide ")<<action.Target<<'\n';
            }
        };
        // First-person is an authored opt-in. The camera must sit on the
        // controller's vertical axis, so visual and physical shot origins agree.
        const auto controlledEntity=playerController.PrimaryController();
        const auto primaryCamera=project.Scene().PrimaryCamera();
        const bool firstPerson=primaryCamera&&project.Scene().HasTag(*primaryCamera,"kairo.first-person-camera");
        const bool orbit=primaryCamera&&project.Scene().HasTag(*primaryCamera,"kairo.orbit-camera");
        if(firstPerson&&orbit)throw std::invalid_argument("Camera perspective tags are mutually exclusive.");
        float eyeHeight=0,orbitDistance=0;
        constexpr float orbitPivotHeight=.45f;
        std::optional<kairo::engine::Entity> facingVisual;
        if(orbit)
        {
            if(!controlledEntity||playerController.ControllerCount()!=1||!combat.Enabled()||
               project.Scene().HasTag(*primaryCamera,"kairo.player-follow-camera"))
                throw std::invalid_argument("Orbit camera requires one combat controller and no legacy follow tag.");
            const auto offset=project.Scene().WorldTransform(*primaryCamera).Translation-
                project.Scene().WorldTransform(*controlledEntity).Translation;
            orbitDistance=std::hypot(offset.x,offset.y-orbitPivotHeight,offset.z);
            (void)kairo::player::detail::OrbitClearance(orbitDistance,{});
            for(const auto entity:project.Scene().Entities())
            {
                if(!project.Scene().HasTag(entity,"kairo.facing-visual"))continue;
                if(facingVisual||project.Scene().Parent(entity)!=controlledEntity||
                   !project.Scene().HasMeshRenderer(entity)||project.Scene().HasCollider(entity)||
                   project.Scene().HasRigidBody(entity))
                    throw std::invalid_argument("Facing visual must be one nonphysical mesh child of the controller.");
                facingVisual=entity;
            }
            if(!facingVisual)throw std::invalid_argument("Orbit project requires an authored facing visual.");
        }
        if(firstPerson)
        {
            if(!controlledEntity||playerController.ControllerCount()!=1||
               !combat.Enabled()||project.Scene().HasTag(*primaryCamera,"kairo.player-follow-camera"))
                throw std::invalid_argument("First-person camera requires exactly one controller, combat and no legacy follow tag.");
            const auto offset=project.Scene().WorldTransform(*primaryCamera).Translation-
                project.Scene().WorldTransform(*controlledEntity).Translation;
            if(!std::isfinite(offset.x)||!std::isfinite(offset.y)||!std::isfinite(offset.z)||
               std::abs(offset.x)>.001f||std::abs(offset.z)>.001f||offset.y<0.f||offset.y>1.5f)
                throw std::invalid_argument("First-person camera must have a bounded vertical eye offset.");
            eyeHeight=offset.y;
        }
        if((firstPerson||orbit)&&input.HasAction("Look")&&project.InputMap().FindAction("Look")->Type!=kairo::engine::InputActionValueType::Axis2D)
            throw std::invalid_argument("First-person Look must be axis2d.");
        if(arguments.AimSmoke&&!firstPerson)
            throw std::invalid_argument("--aim-smoke requires a first-person camera.");
        if(arguments.OrbitSmoke&&!orbit)
            throw std::invalid_argument("--orbit-smoke requires an orbit camera.");
        // Headless validation stops before graphics initialization.
        if (arguments.ValidateOnly) return 0;
        if (arguments.PackageProfile.has_value())
        {
            const auto package = kairo::player::PackageRuntimeProject(project,
                { *arguments.PackageProfile, argv[0], arguments.ReplacePackage });
            std::cout << "Packaged " << package.ProjectFileCount << " project files ("
                      << package.ProjectByteCount << " bytes) to "
                      << package.OutputDirectory << '\n';
            return 0;
        }

        const kairo::renderer::GraphicsBackend backend =
            arguments.BackendOverride.value_or(
                kairo::renderer::ParseGraphicsBackend(
                    project.Descriptor().GraphicsBackend));
        kairo::renderer::RendererRuntime renderer({
            project.Descriptor().Name + " - KairoPlayer", 1280u, 720u, true,
            backend });
        kairo::player::RuntimeRenderBridge bridge(renderer, project);
        combatPresentation.BindAnimation(bridge);
        // An authored menu is optional. The same shipping scene is used by
        // the native host for layout, labels and command activation.
        std::unique_ptr<kairo::player::RuntimeMenuHost> menu;
        if(auto* ui=shipping.UI())
            menu=std::make_unique<kairo::player::RuntimeMenuHost>(*ui,renderer,project.Descriptor().Name+" - KairoPlayer");

        // Camera follow is an authored opt-in, not a hidden global behaviour.
        // An ordinary imported or hand-authored camera remains completely
        // under the game's control unless tagged "kairo.player-follow-camera".
        kairo::player::detail::RuntimePerspectiveRig rig;
        if(firstPerson)
        {
            const auto authored=bridge.CameraPose();
            const auto direction=authored.Target-authored.Position;
            rig.Orient(direction.x,direction.y,direction.z);
        }
        if(orbit)
        {
            const auto position=project.Scene().WorldTransform(*primaryCamera).Translation;
            const auto center=project.Scene().WorldTransform(*controlledEntity).Translation;
            rig.Orient(center.x-position.x,center.y+orbitPivotHeight-position.y,center.z-position.z);
        }
        kairo::player::detail::RuntimeCharacterFacing facing;
        float orbitResolved=orbitDistance;
        const bool followPlayer = controlledEntity.has_value() &&
            primaryCamera.has_value() &&
            project.Scene().HasTag(*primaryCamera, "kairo.player-follow-camera");
        const auto followAnchor = controlledEntity.has_value()
            ? project.Scene().WorldTransform(*controlledEntity).Translation
            : kairo::foundation::math::Vec3f{};
        const auto activeCameraPose = [&]()
        {
            auto pose = bridge.CameraPose();
            if(firstPerson)
            {
                const auto origin=project.Scene().WorldTransform(*controlledEntity).Translation;
                pose.Position={origin.x,origin.y+eyeHeight,origin.z};
                const auto aim=rig.Forward();
                pose.Target={pose.Position.x+aim[0],pose.Position.y+aim[1],pose.Position.z+aim[2]};
            }
            else if(orbit)
            {
                const auto center=project.Scene().WorldTransform(*controlledEntity).Translation;
                const kairo::foundation::math::Vec3f pivot{center.x,center.y+orbitPivotHeight,center.z};
                const auto aim=rig.Forward();
                const kairo::foundation::math::Vec3f backwards{-aim[0],-aim[1],-aim[2]};
                const auto own=physics.BodyFor(*controlledEntity);
                std::optional<float> obstruction;
                for(const auto& hit:physics.World().RaycastAll(pivot,backwards,orbitDistance))
                {
                    if(hit.IsTrigger||(own&&hit.Body==*own))continue;
                    obstruction=hit.Distance;break;
                }
                orbitResolved=kairo::player::detail::OrbitClearance(orbitDistance,obstruction);
                pose.Position={pivot.x+backwards.x*orbitResolved,pivot.y+backwards.y*orbitResolved,
                               pivot.z+backwards.z*orbitResolved};
                pose.Target=pivot;
            }
            else if (followPlayer)
            {
                const auto displacement = playerController.CameraFollowDelta(followAnchor);
                pose.Position += displacement;
                pose.Target += displacement;
            }
            return pose;
        };

        RuntimeFixedStepFanout fixedSteps(playerController, logic, nativeGameplay, doors, health, combat, enemies);
        logic.BeginPlay();
        nativeGameplay.BeginPlay();
        sceneAudio.BeginPlay();
        dispatchEvent(GameplayEvent::Begin,0);
        std::size_t publishedDefeats=0;
        std::size_t publishedCombat=static_cast<std::size_t>(-1);
        if(arguments.AimSmoke)
        {
            // Exercise real view-direction firing through the fixed-step
            // combat bridge; no direct damage, target removal or teleport.
            const auto aim=rig.Forward();
            for(unsigned step=0;step<180&&combat.DefeatedTargets().empty();++step)
            {
                combat.CaptureAim(step%30==0,{aim[0],aim[1],aim[2]},eyeHeight);
                (void)physics.Advance(1.f/60.f,&fixedSteps);
            }
            if(combat.DefeatedTargets().empty())
                throw std::runtime_error("First-person view-directed attack did not defeat an authored target.");
            combat.ClearInput();combat.CancelFlights();
            combatPresentation.Step(1.f/60.f,&bridge);
            std::cout<<"Native first-person aim and target defeat passed.\n";
        }
        if(arguments.OrbitSmoke)
        {
            (void)activeCameraPose();
            if(orbitResolved>=orbitDistance-.2f)
                throw std::runtime_error("Orbit smoke fixture did not obstruct the authored camera.");
            std::cout<<"Native orbit camera obstruction passed.\n";
            const auto direction=facing.Direction();
            for(unsigned step=0;step<120&&combat.DefeatedTargets().empty();++step)
            {
                combat.CaptureAim(step%30==0,{direction[0],0,direction[1]},0);
                (void)physics.Advance(1.f/60.f,&fixedSteps);
            }
            if(combat.DefeatedTargets().empty())
                throw std::runtime_error("Orbit character-facing attack did not defeat a target.");
            combat.ClearInput();combat.CancelFlights();
            combatPresentation.Step(1.f/60.f,&bridge);
            std::cout<<"Native third-person facing and target defeat passed.\n";
        }
        renderer.SubmitRenderScene(bridge.BuildScene());
        renderer.SetCameraPose(activeCameraPose());
        bool captureRequested=false;
        std::uint32_t viewportWidth=0,viewportHeight=0;
        unsigned smokeFrames = 0u;
        std::size_t publishedScore=static_cast<std::size_t>(-1);
        unsigned overlayWidth=0,overlayHeight=0;
        unsigned publishedHealth=static_cast<unsigned>(-1);
        const auto clockOrigin=std::chrono::steady_clock::now();
        kairo::player::detail::RuntimeFrameClock frameClock;
        while (!renderer.NativeWindow().ShouldClose())
        {
            renderer.NativeWindow().PollEvents();
            if(renderer.NativeWindow().ShouldClose())break;
            const auto [frameWidth,frameHeight]=renderer.NativeWindow().FramebufferExtent();
            const bool drawable=frameWidth!=0&&frameHeight!=0;
            const auto elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-clockOrigin).count();
            // The offscreen target must match physical framebuffer pixels,
            // including Retina scale and resize, before menu hit/draw layout.
            if(drawable&&(frameWidth!=viewportWidth||frameHeight!=viewportHeight))
            {
                renderer.ResizeViewport(frameWidth,frameHeight);
                viewportWidth=frameWidth;viewportHeight=frameHeight;
            }
            const bool menuFrame=menu&&menu->Poll(frameWidth,frameHeight);
            // The modal menu exclusively owns the overlay until it closes.
            // Invalidate the HUD cache so the next gameplay frame restores it.
            if(menuFrame){publishedScore=static_cast<std::size_t>(-1);publishedHealth=static_cast<unsigned>(-1);publishedCombat=static_cast<std::size_t>(-1);}
            // Menu owns this frame, including its closing action. Neutralize
            // held controls and queued jump so the next game frame cannot
            // replay menu input or a pre-menu pending physics event.
            input.Poll(renderer.NativeWindow(),!menuFrame);
            if(menuFrame){playerController.ClearInput();combat.ClearInput();}
            const float elapsedSeconds=static_cast<float>(frameClock.Sample(elapsed,drawable&&!menuFrame));
            if(firstPerson||orbit)
            {
                const auto sample=input.LookCursor(renderer.NativeWindow(),!menuFrame&&!arguments.SmokeTest);
                const auto look=input.HasAction("Look")?input.Action("Look").Value:kairo::engine::InputVector2{};
                rig.Update(sample.Active,sample.X,sample.Y,look.X,look.Y,elapsedSeconds);
            }
            if(!drawable)
            {
                if(arguments.SmokeTest)throw std::runtime_error("Native smoke window has no drawable framebuffer.");
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
                continue;
            }
            // Menu frames pause simulation, and activation cannot leak into
            // the gameplay frame. Both branches use the common draw/capture.
            if(!menuFrame)
            {
            if (input.HasAction("Quit") && input.Action("Quit").Pressed)
                renderer.NativeWindow().RequestClose();

            if (playerController.ControllerCount() != 0u)
            {
                const auto jump = input.HasAction("Jump")
                    ? input.Action("Jump") : kairo::engine::InputActionState{};
                auto move=input.Action("Move");
                if(firstPerson||orbit)
                {
                    const auto planar=rig.Move(move.Value.X,move.Value.Y);
                    move.Value={planar[0],planar[1]};
                    if(firstPerson)
                    {
                        const auto aim=rig.Forward();
                        combat.CaptureAim(input.Action("Attack").Pressed,{aim[0],aim[1],aim[2]},eyeHeight);
                    }
                }
                playerController.CaptureInput(move,jump);
                if(orbit)
                {
                    const auto velocity=playerController.DesiredPlanarVelocity();
                    facing.Observe(velocity.x,velocity.z);
                    const auto q=facing.RotationY();
                    project.Scene().Transform(*facingVisual).Local.Rotation={0,q[0],0,q[1]};
                    const auto direction=facing.Direction();
                    combat.CaptureAim(input.Action("Attack").Pressed,{direction[0],0,direction[1]},0);
                }
                else if(combat.Enabled()&&!firstPerson)combat.Capture(input.Action("Attack").Pressed,playerController.DesiredPlanarVelocity());
            }
            for (const auto& action : project.InputMap().Actions())
                logic.DispatchInput(action.Name, input.Action(action.Name));
            (void)physics.Advance(elapsedSeconds, &fixedSteps);
            const auto& defeats=combat.DefeatedTargets();
            while(publishedDefeats<defeats.size())dispatchEvent(GameplayEvent::Defeated,defeats[publishedDefeats++]);
            logic.DispatchContacts();
            nativeGameplay.Update(static_cast<double>(elapsedSeconds));
            production.Step(static_cast<double>(elapsedSeconds));
            (void)shipping.Step(static_cast<double>(elapsedSeconds));
            bridge.StepAnimations(elapsedSeconds);
            combatPresentation.Step(elapsedSeconds,&bridge);
            particles.Advance(elapsedSeconds);
            // Menu frames never advance proximity state. Apply explicit
            // show/hide events in ascending rule order before scene extraction.
            if(triggers&&controlledEntity&&project.Scene().Contains(*controlledEntity))
            {
                const auto p=project.Scene().WorldTransform(*controlledEntity).Translation;
                for(const auto& event:triggers->Step({p.x,p.y,p.z}))
                {
                    const kairo::engine::Entity target{event.Target};
                    if(!project.Scene().Contains(target))continue;
                    project.Scene().SetEnabled(target,event.Enable);
                    triggerVisuals.at(event.Target)=event.Enable;
                    dispatchEvent(GameplayEvent::Trigger,event.ID);
                    std::cout<<"Trigger "<<event.ID<<": "<<(event.Enable?"show ":"hide ")<<event.Target<<'\n';
                }
            }
            if(collectibleRun.Total()&&controlledEntity&&project.Scene().Contains(*controlledEntity))
            {
                const auto p=project.Scene().WorldTransform(*controlledEntity).Translation;
                const auto collected=collectibleRun.Step({p.x,p.y,p.z},elapsedSeconds);
                for(auto id:collected){project.Scene().SetEnabled(kairo::engine::Entity{id},false);dispatchEvent(GameplayEvent::Collected,id);}
                if(!collected.empty())
                {
                    std::cout<<"Beacons "<<collectibleRun.Score()<<"/"<<collectibleRun.Total()<<'\n';
                    if(collectibleRun.Won()){std::cout<<"All beacons collected in "<<collectibleRun.Elapsed()<<" seconds!\n";dispatchEvent(GameplayEvent::Complete,0);}
                }
            }
            // One shared gameplay overlay owns both bars. The modal menu
            // remains the only other publisher, and invalidates this cache.
            if((collectibleRun.Total()||health.Enabled()||firstPerson||orbit)&&renderer.SupportsViewportOverlay()&&
                (publishedScore!=collectibleRun.Score()||publishedHealth!=health.Health()||publishedCombat!=combat.DefeatedTargets().size()||
                 overlayWidth!=frameWidth||overlayHeight!=frameHeight))
            {
                const auto width=std::min(300u,frameWidth/2u);
                std::vector<kairo::renderer::ViewportOverlayRect> rects;
                const auto bar=[&](unsigned y,unsigned filled,bool isHealth){
                    if(frameWidth<24u||!width||frameHeight<y+16u)return;
                    // Coordinates are signed in the renderer API. y is a bounded HUD constant.
                    const auto top=static_cast<std::int32_t>(y);
                    rects.push_back({12,top,width,16u,{.08f,.12f,.18f}});
                    if(filled)
                    {
                        if(isHealth)rects.push_back({12,top,filled,16u,{.85f,.18f,.22f}});
                        else rects.push_back({12,top,filled,16u,{.18f,.85f,.45f}});
                    }
                };
                if(collectibleRun.Total())bar(12u,static_cast<unsigned>(width*collectibleRun.Score()/collectibleRun.Total()),false);
                if(health.Enabled())bar(collectibleRun.Total()?36u:12u,width*health.Health()/health.Maximum(),true);
                if(firstPerson)
                {
                    // Centered crosshair and target progress share the one
                    // gameplay overlay publisher; modal UI still owns its frame.
                    if(frameWidth>=32u&&frameHeight>=32u)
                    {
                        const auto cx=static_cast<std::int32_t>(frameWidth/2),cy=static_cast<std::int32_t>(frameHeight/2);
                        rects.push_back({cx-7,cy-1,15u,3u,{.85f,.96f,1.f}});
                        rects.push_back({cx-1,cy-7,3u,15u,{.85f,.96f,1.f}});
                    }
                }
                if((firstPerson||orbit)&&combat.TargetCount())bar(60u,static_cast<unsigned>(width*combat.DefeatedTargets().size()/combat.TargetCount()),false);
                renderer.SetViewportOverlay(rects);
                publishedCombat=combat.DefeatedTargets().size();
                publishedScore=collectibleRun.Score();publishedHealth=health.Health();
                overlayWidth=frameWidth;overlayHeight=frameHeight;
            }

            // The game thread owns mixing and scene state. The native callback
            // consumes only bounded stereo PCM; it never touches the scene.
            const auto pcm=sceneAudio.Advance(static_cast<double>(elapsedSeconds));
            if(audioOutput)
            {
                if(audioOutput->Failed())
                {
                    std::cerr<<"Native audio callback failed; continuing with headless mixer.\n";
                    audioOutput.reset();
                }
                else (void)audioOutput->Push(pcm);
            }

            }
            renderer.SubmitRenderScene(bridge.BuildScene());
            renderer.SetCameraPose(activeCameraPose());
            if(arguments.SmokeTest&&!captureRequested)
            {
                renderer.RequestViewportCapture();captureRequested=true;
            }
            renderer.DrawFrame();
            if (arguments.SmokeTest)
            {
                if (const auto capture = renderer.TakeViewportCapture(); capture.has_value())
                {
                    if (!capture->IsVisuallyNonUniform())
                        throw std::runtime_error("Native smoke capture is blank or visually uniform.");
                    std::cout << "Native viewport smoke passed at " << capture->Width
                              << 'x' << capture->Height << ".\n";
                    sceneAudio.EndPlay();
                    nativeGameplay.EndPlay();
                    saveProgress();
                    return 0;
                }
                if (++smokeFrames > 16u)
                    throw std::runtime_error("Native smoke capture did not complete within 16 frames.");
            }
        }
        sceneAudio.EndPlay();
        nativeGameplay.EndPlay();
        if(arguments.SmokeTest)throw std::runtime_error("Native smoke closed before capture.");
        saveProgress();
        return 0;
    }
    catch (const std::exception& error)
    {
        std::cerr << "KairoPlayer: " << error.what() << '\n';
        return 1;
    }
}
