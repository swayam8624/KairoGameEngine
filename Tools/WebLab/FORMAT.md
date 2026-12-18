# kairo-lab 1

A `.klab` file contains one deterministic project and a winning replay. Save as plain ASCII, at most 16,384 bytes. Separate tokens with whitespace. Records are shown on separate lines for readability. There are no comments or trailing records. Identifiers use 1–32 ASCII letters, digits, underscores or hyphens. A lone `-` means absent where permitted. Quoted text uses double quotes and backslash escaping for quotes and backslashes. Numbers are unsigned decimal.

## Defense

```text
kairo-lab 1
kind defense
size 4 4
gold 4
lives 3
map
.P..
S==E
....
....
waves 1
wave 1 1 1
replay 3
build 1 0
start
tick 3
```

Size is width 4–20 and height 4–16. Gold is 0–200 and lives 1–20. Each map row has exactly the specified width. Tiles are `S` entrance, `E` exit, `=` road, `P` build pad, `.` empty and `#` blocked. Place exactly one entrance and exit, at least one road tile and at least one pad. The road must form one connected, orthogonally adjacent, unbranched path from entrance to exit, with no loops or disconnected road tiles.

Declare 1–16 waves. Each `wave count health interval` uses 1–60 enemies, 1–20 health and 1–20 ticks between spawns. Orders are `build x y`, `upgrade x y`, `start` and `tick n`. A build costs 4 gold and requires an empty pad. An upgrade costs 5 and raises a level-one tower to level two. Towers attack within Manhattan distance 2, dealing their level in damage each tick. Kills award 2 gold. Start launches the next wave when no wave is active. Qualification requires every wave defeated with no lives lost.

## Strategy

```text
kairo-lab 1
kind strategy
size 4 4
goal 1
map
BU.R
.U..
....
....
replay 2
gather 0 3 0
tick 20
```

Size is width 4–20 and height 4–16. Goal is 1–120 deposited ore. Tiles are `.` walkable, `#` blocked, `B` base, `R` resource and `U` worker. Place one base, exactly two workers and enough deposits for the goal. Each deposit holds six ore. Workers are numbered 0 and 1 in row-major map order.

Orders are `move unit x y`, `gather unit x y` and `tick n`. Move targets walkable cells. Gather targets a nonempty deposit. Workers approach an orthogonal neighbor of the deposit, collect one ore per tick up to three, and return to a neighbor of the base to deposit. They continue until depletion or a replacement order. Workers cannot overlap or walk through the base, deposits or obstacles. Routing uses shortest paths with stable neighbor and worker ordering. Blocked workers retry on later ticks. The replay must deposit at least the goal.

## Story

```text
kairo-lab 1
kind story
objectives 1
objective key -
entry start
nodes 1
node start "Find the key." 1
choice "Take key" - - key
replay 1
0
```

Declare 1–32 objectives, each as `objective id prerequisite`. A prerequisite is `-` or an earlier objective ID. IDs must be unique. Set `entry` to a node ID and declare 1–32 nodes. Each `node id "text" count` has 1–2 following choices. Node text is 1–54 printable ASCII characters. Each `choice "label" next need give` has a 1–24 character label. `next` is a node ID or `-` to end. `need` and `give` are objective IDs or `-` for no requirement or award. A choice requires its prerequisite and the awarded objective's prerequisite to be satisfied. Awards are recorded once. A winning ending requires all objectives.

The replay lists 1–128 zero-based choice indices, one per record. Each choice applies to the current node. An unavailable choice or an incomplete ending fails qualification.

## Replay and compatibility

Coordinates are zero-based `x y` from the top-left. `replay N` declares exactly N following records. Defense permits 1–128 records and 8,000 total ticks. Strategy permits 1–64 records and 4,000 total ticks. Each `tick n` advances 1–1,000 simulation ticks. Orders act immediately in file order. Ticks advance simulation explicitly. A valid file must replay to a win.

The native C++ loader validates and replays files on load. Web Lab's `runtime.js` mirrors the version-one contract. Use plain ASCII and whitespace-separated tokens for portability. The native loader uses C++ stream tokenization and quoted-string parsing, while Web Lab applies additional lexical checks. Native acceptance alone does not guarantee Web Lab acceptance. Map and replay limits here apply to the file format even where native simulation classes support larger maps. Run Web Lab qualification and native validation after editing a project.
