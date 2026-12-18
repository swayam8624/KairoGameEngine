# Third Person Action

An editable third-person combat starter with a native character motor, enemy pursuit, melee attacks, health, respawn and solid-world collision. WASD moves relative to the orbit camera; mouse or arrows orbit; Space jumps; F attacks in the last movement-facing direction. Gamepad movement and orbit are available. Escape closes the Player.

The visible character carries a facing indicator and turns independently of the capsule collider. The camera uses a ray from its pivot to the requested lens location and retracts before a solid obstruction, excluding the controlled body and triggers. It is a center-ray solution, not a full camera-volume sweep. The training target and patrolling enemy are editable; the standard project workflow validates, edits and packages the scene. The `--orbit-smoke` gate requires the native obstruction query, target defeat and actual rendered capture.
