# Kairo Studio — release candidate guide

This is a developer-host desktop candidate, not a signed consumer installer. It contains the project Hub, native Editor and Player, project authoring tools, and 24 ordinary editable project starters, five strategy/story/defense starters, Checkpoint Sprint racing, two survival worlds and one local co-op game (33 in total), plus authenticated private LAN mode. The qualified build artifacts are attached to GitHub Actions runs; do not mix files from different commits or platforms.

## Obtain and verify the candidate

Use the KairoStudio-linux, KairoStudio-macos or KairoStudio-windows-msvc artifact from a successful native qualification run. The downloaded folder must contain KairoStudio.zip, receipt.json, native-imports.json and candidate-verification.json. Keep the files together. From the corresponding trusted source checkout, with Python 3.11 or later:

```sh
python scripts/verify_studio_candidate.py PATH_TO_ARTIFACT --target macos-arm64 --commit EXACT_COMMIT_SHA
```

Use linux-x86_64 or windows-x86_64 instead of macos-arm64 on those hosts. Obtain the exact tested commit from the workflow run, not a mutable branch name. The verifier checks recorded qualification, hashes and every indexed archive file; it cannot establish authenticity without a trusted source for the receipt.

## Launch Studio

Extract KairoStudio.zip into a new directory. Install a matching Python and Tk pair plus native graphics/runtime prerequisites. On Apple Silicon, a Homebrew Python 3.13 and python-tk@3.13 pair is supported by the CI setup; use KAIRO_PYTHON to specify its full interpreter path. The local GLFW and Vulkan loader are still required. Linux builds are qualified against their recorded distribution and libraries, not all Linux releases. Windows builds require compatible native libraries, system runtimes and GPU drivers.

Run launch-studio.sh on Linux/macOS or launch-studio.cmd on Windows. Keep projects outside the installed Studio. Choose a starter in New project, name it and choose a directory, then open the Editor. Use Project tools in the Hub for validation, native smoke, play, gameplay/menu editing and release packaging.

## Create and distribute a game privately

Start with Signal Vault for a complete editable 2D campaign or one of the simpler starters. Use the native project tools to validate after edits. Package Release from the Workbench. Confirm replacement only when rebuilding an existing recognized package, and export each ZIP to a new path. Previous ZIPs and private checkpoint files are preserved.

On Windows and Apple Silicon macOS, use Game installer in the Hub. Select a trusted release ZIP, a new game directory, and an explicit local runtime source (flat directory, supported vcpkg root, or Homebrew prefix on macOS). Inspect runtime reports the candidate library names, architecture and observed hashes. Compare them with independently trusted hashes before entering the pins. Choose an unused external JSON launch-ticket path. Install does not automatically run the game. Use Check, Validate, Smoke or Play explicitly. Retain the original archive and trusted ticket outside the installed game. Static Check does not establish driver support or publisher identity.

Linux uses the normal exported game archive and native runtime prerequisites; the private Windows/macOS installer is not a Linux installer. Do not register the hosted Windows software Vulkan ICD on a user machine. That helper is CI-only.

## Release gate

The exact cumulative revision must pass the native Windows, Apple Silicon and Linux build/creator gates and artifact verification, with no outstanding relevant failure. Hosted software Vulkan rendering is not physical GPU qualification. These artifacts are unsigned, not notarized, and do not establish complete dependency closure, clean physical-host compatibility or third-party binary redistribution rights. Keep those distinctions in release notes. Do not publish the candidate as a generally supported consumer release until the appropriate additional requirements are satisfied.

For engineering evidence and known failures see [STUDIO_FINAL_QUALIFICATION.md](STUDIO_FINAL_QUALIFICATION.md).


## Survival worlds

Choose **Specialized games → Survival worlds** in the Hub. Surface Survival and Cave Survival use the
native streamed voxel hosts, not the general scene editor. Choose a name and an
unsigned 64-bit generation seed (surface weather is optional), and create a
fresh directory. The Workbench initializes a native save and immediately reads it
back. Select Play / Resume to change the world in-game; F5 checkpoints, and
normal exit saves dirty state. The world manifest and World.ksave belong together.
A saved seed cannot be silently replaced by a different manifest seed.

Validate reads the existing save without starting a renderer or mutating the
world. Regression smoke uses the fixed native seed 42 without opening the user
save, and checks real rendering and native gameplay transactions. It does not
certify all possible procedural seeds or provide standalone game export.
Only one cooperating Workbench operation may use a world at once. If a crash
leaves .survival-active or World.ksave.write-lock behind, confirm all native
hosts and workbenches for the project are closed before manually investigating
the reservation; never remove a lock belonging to an active writer. Save
replacement follows the existing local-filesystem atomic rename policy, not
guaranteed crash durability or non-cooperating writer exclusion.


## Local multiplayer

Open **Specialized games → Local multiplayer** in the Hub and choose Play local match.
The Workbench starts one native authoritative TCP server and two native
graphical clients on this computer. The clients have independent windows.
Use arrow keys to submit one cardinal move per player per turn, or Space to
wait; switch between the P1 and P2 windows. Both players must reach their
goal cells. The server accepts a turn only after both legal inputs arrive.
Each turn has a 30-second input deadline; a disconnected player aborts the
match. Cancel match closes the supervisor's native child processes.

The workbench creates a private temporary local SQLite session directory
and assigns independent one-use seat tickets. Credentials are not passed
on the command line or displayed. Native regression checks all six
authoritative snapshots on both clients and requires changed native captures
on each. Headless regression separately checks the exact same TCP session
without claiming a renderer test.

This is a fixed playable local co-op starter, not a general multiplayer
scene-authoring format. It uses loopback TCP only. This mode has no LAN or public
Internet hosting, remote matchmaking, encryption, replication of arbitrary
3D scenes, or standalone multiplayer export. The local bearer credentials
are admission controls, not a substitute for those capabilities.


## Trusted private LAN co-op (experimental)

Open **Specialized games → Trusted LAN** in the Hub. The host enters the IPv4 address actually
assigned to their private network interface and chooses a port. Prepare and
privately share the one-use invitation with the other player, who pastes it
into their own Workbench. Start host, then have the second player select Join
within the 25-second admission window. The local player and remote player
use the same authoritative turn-based Co-op Relay game. Cancellation closes
the Workbench's own native child processes. The host may need to allow this
application through the operating system firewall on a trusted private network.

Native co-op sockets listen only on loopback. The private listener binds to the
specified RFC1918 address and requires TLS 1.3. Hosting requires the OpenSSL
command-line tool to generate a fresh, short-lived certificate. The invitation
contains the public certificate and a one-use seat ticket. Share it through a
trusted private channel so the joining player can authenticate the host. The
client validates and pins the certificate before sending any gameplay or ticket
bytes. The hosted test covers both authorized seats and rejects plaintext and
incorrect certificates. Physical two-device testing requires a second trusted
device. Keep this listener off public networks.


## Local desktop acceptance and Codex handoff

Use the exact verified archive for the intended OS and architecture. Never use a
Windows package on macOS, mix revision contents, or treat a queued build as a
qualified release. For a PR artifact, compare the tested source tree with the
merged tree; if it differs, rebuild and requalify. Preserve existing local edits
and user projects. Prefer authenticated GitHub CLI artifact download over
rebuilding; if a matching artifact is unavailable, build using the checkout's
native workflow and presets. Install missing native dependencies using the
repository workflow rather than guessing library versions.

From the matching source checkout, with the same Tk-enabled Python as the Hub:

```sh
python scripts/qualify_full_catalog.py --studio /path/to/extracted/Studio \\
  --output /path/to/new/acceptance-directory --renderer metal --export
```

Choose vulkan on Linux or Windows. The runner uses installed tools and scripts,
creates fresh copies of all 33 starters, runs real native smoke gates, and
optionally packages, verifies, relocates and tests all 33 starters.
It also runs the real Tk layout suite and same-host private IPv4 regression.
The report includes failures rather than counting absent markers as passes.
Save the results.json, per-case logs and release archives. No existing save or
release is replaced. Run only against a trusted, verified candidate.

Interactive acceptance is a separate requirement. Start the Hub from its
launcher, create/open projects, exercise template filtering, compact-window
scrolling, keyboard navigation, settings, recents and each specialist workbench.
In the native editor test scene selection, camera navigation, transforms, asset
import, script/logic editing, save/reopen, undo/redo where implemented, Play and
Stop. Actually play each starter; verify controls, camera, collision, combat,
objectives, pause/restart, sound and save/resume as applicable. Play Signal Vault
through all three levels, drive Checkpoint Sprint, finish each lab scenario,
modify and resume both survival worlds, and finish a real two-client co-op
match. Capture screenshots and note usability defects, not merely launch success.
Test physical LAN with two trusted devices if available; record it as untested
otherwise. Fix defects and rerun the impacted gates. Keep LAN matches on trusted
private networks.

The Linux, macOS and Windows specialized ZIPs contain the native lab, racing,
survival or local co-op host and any project data. Use Python 3.11 or later to
run `python3 -B run.py` after extraction on a matching host. Native graphics
libraries and drivers remain host prerequisites. Survival creates a separate
writable save and keeps the original checkpoint intact. Internet hosting
requires a separate deployment and trust model. A native automated
smoke pass does not certify interactive quality or release signing.
