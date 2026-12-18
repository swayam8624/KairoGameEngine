extends RefCounted
## Use a fresh path in a studio-controlled directory. Never accept paths from players.
var _file: FileAccess
var _tick: int = 0
var _schema: Dictionary = {}
var _name = RegEx.create_from_string("^[A-Za-z_][A-Za-z0-9_.-]{0,63}\\z")

func begin(path: String, scenario: String, step_hz: int) -> Error:
	if _file != null or step_hz <= 0 or step_hz > 1000000 or _name.search(scenario) == null:
		return ERR_INVALID_PARAMETER
	if FileAccess.file_exists(path):
		return ERR_ALREADY_EXISTS
	_file = FileAccess.open(path, FileAccess.WRITE)
	if _file == null:
		return FileAccess.get_open_error()
	_tick = 0
	_schema.clear()
	if not _file.store_line(JSON.stringify({"format": "kairo.trace.v1", "scenario": scenario, "step_hz": step_hz})):
		close()
		return ERR_FILE_CANT_WRITE
	return OK

func record(state: Dictionary) -> Error:
	# Use runtime checks so release builds reject unsupported values too.
	if _file == null or state.is_empty() or state.size() > 256 or _tick >= 1000000:
		return ERR_INVALID_PARAMETER
	var schema = {}
	for key in state:
		if typeof(key) != TYPE_STRING or _name.search(key) == null:
			return ERR_INVALID_PARAMETER
		if typeof(state[key]) not in [TYPE_INT, TYPE_BOOL]:
			return ERR_INVALID_PARAMETER
		schema[key] = typeof(state[key])
	if _tick and _schema != schema:
		return ERR_INVALID_PARAMETER
	var row = JSON.stringify({"tick": _tick, "state": state})
	if _file.get_position() + row.length() + 1 > 67108864:
		return ERR_OUT_OF_MEMORY
	if not _file.store_line(row):
		return ERR_FILE_CANT_WRITE
	_schema = schema
	_tick += 1
	return OK

func close() -> void:
	if _file != null:
		_file.close()
		_file = null
