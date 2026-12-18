extends SceneTree
## Headless fixed-step gate scenario. Commands are indexed by simulation tick.

const Recorder = preload("res://recorder.gd")
const STEP_HZ = 10
const COMMANDS = [1, 2, 3, 4]

func _initialize() -> void:
	var args = OS.get_cmdline_user_args()
	if args.size() != 2 or args[1] not in ["baseline", "changed"]:
		printerr("Usage: -- <output-path> <baseline|changed>")
		quit(2)
		return
	var recorder = Recorder.new()
	var err = recorder.begin(args[0], "gate", STEP_HZ)
	if err != OK:
		printerr("Cannot open trace: ", error_string(err))
		quit(1)
		return

	var enemy_hp: int = 3 if args[1] == "baseline" else 5
	var lives: int = 3
	var kills: int = 0
	var shots: int = 0
	var won: bool = false
	var lost: bool = false
	# Tick zero captures the initial state. Subsequent ticks advance the game.
	for tick in range(8):
		if tick > 0 and not won and not lost:
			if tick in COMMANDS:
				shots += 1
				enemy_hp = maxi(0, enemy_hp - 1)
				if enemy_hp == 0:
					kills += 1
					won = true
			# The enemy attacks at tick 4 if still alive.
			if tick == 4 and not won:
				lives -= 3
				lost = lives <= 0
		# Omit initial enemy HP from the observable contract deliberately.
		err = recorder.record({"lives": lives, "kills": kills, "shots": shots, "won": won, "lost": lost})
		if err != OK:
			recorder.close()
			printerr("Cannot record state: ", error_string(err))
			quit(1)
			return
		if won or lost:
			break
	recorder.close()
	quit()
