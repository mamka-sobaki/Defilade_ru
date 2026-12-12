extends Node
## Defilade_ru Autoload:
## 1. Если DEFILADE_RU_MODE=dump - выгружает текстовые/скриптовые ресурсы игры для обновления каталога строк и завершает работу.
## 2. Иначе читает config.cfg, монтирует локальный оверлей-патч для саморисуемого HUD/субтитров, подключает кириллический шрифт и единый Translation.
## 3. Удерживает локаль ru и безопасно снимает Translation при выходе из игры, чтобы избежать вылета.

const _TRANSLATOR_SCRIPT := preload("translator.gd")
const _PATCHER_SCRIPT := preload("patcher.gd")
const _FONT_SCRIPT := preload("font_patch.gd")
const _CREDIT_SCRIPT := preload("credit.gd")

var _base_dir: String = ""
var _lang: String = "ru"
var _log_missing: bool = false
var _translator: Translation = null
var _miss_timer: float = 0.0
var _released: bool = false
var _frames := 0
var _calls_seen := 0
var _resolve_seen := 0
var _max_calls := 0
var _max_resolve := 0
var _slow_frames := 0


func _resolve_base_dir() -> String:
	var sp: String = get_script().resource_path
	if sp != "":
		return sp.get_base_dir()
	return OS.get_executable_path().get_base_dir().path_join("defilade_ru")


func _load_config() -> void:
	var cfg := ConfigFile.new()
	var cfg_path := _base_dir.path_join("config.cfg")
	var raw_lang := "ru"
	if cfg.load(cfg_path) == OK:
		raw_lang = String(cfg.get_value("defilade_ru", "lang", "ru")).strip_edges()
		_log_missing = bool(cfg.get_value("defilade_ru", "log_missing", false))

	var env_lang := OS.get_environment("DEFILADE_RU_LANG").strip_edges()
	if env_lang != "":
		raw_lang = env_lang

	_lang = _normalize_lang(raw_lang)


static func _normalize_lang(raw: String) -> String:
	var lower := raw.to_lower().replace("-", "_")
	if lower == "en" or lower == "off" or lower == "disabled":
		return "en"
	return "ru"


func _init() -> void:
	_base_dir = _resolve_base_dir()
	if OS.get_environment("DEFILADE_RU_MODE") == "dump":
		_run_dump()
		return
	_load_config()
	if _lang == "en":
		return
	var msg_path := _base_dir.path_join("messages_%s.json" % _lang)
	_PATCHER_SCRIPT.ensure_and_mount(_lang, msg_path)


func _ready() -> void:
	if OS.get_environment("DEFILADE_RU_MODE") == "dump":
		get_tree().quit()
		return
	if _lang == "en":
		set_process(false)
		return

	_FONT_SCRIPT.apply(_base_dir)
	RenderingServer.frame_pre_draw.connect(_FONT_SCRIPT.sync_fonts)
	var ver_path := _base_dir.path_join("VERSION")
	var ver := FileAccess.get_file_as_string(ver_path).strip_edges() if FileAccess.file_exists(ver_path) else ""
	get_tree().node_added.connect(_CREDIT_SCRIPT.watch.bind(ver))

	var tr: Translation = _TRANSLATOR_SCRIPT.new()
	tr.locale = _lang
	tr.log_missing = _log_missing
	var msg_path := _base_dir.path_join("messages_%s.json" % _lang)
	var pat_path := _base_dir.path_join("patterns_%s.json" % _lang)
	if tr.load_bundle(msg_path, pat_path):
		_translator = tr
		TranslationServer.add_translation(_translator)
		TranslationServer.set_locale(_lang)
		get_tree().root.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_ALWAYS
	set_process(_log_missing)


func _process(delta: float) -> void:
	if not _log_missing or _translator == null:
		return
	var c: int = _translator.get("calls")
	var r: int = _translator.get("resolve_usec")
	_frames += 1
	_max_calls = maxi(_max_calls, c - _calls_seen)
	_max_resolve = maxi(_max_resolve, r - _resolve_seen)
	if r - _resolve_seen > 500:
		_slow_frames += 1
	_calls_seen = c
	_resolve_seen = r
	_miss_timer += delta
	if _miss_timer >= 15.0:
		_miss_timer = 0.0
		_flush_dev()


func _flush_dev() -> void:
	_translator.call("flush_misses", "user://defilade_ru/misses_%s.tsv" % _lang)
	var f := FileAccess.open("user://defilade_ru/stats_%s.json" % _lang, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify({
			"frames": _frames,
			"calls": _calls_seen,
			"resolve_usec": _resolve_seen,
			"max_calls_per_frame": _max_calls,
			"max_resolve_usec_per_frame": _max_resolve,
			"frames_over_500us": _slow_frames,
		}))
		f.close()


func _notification(what: int) -> void:
	if what == NOTIFICATION_TRANSLATION_CHANGED and _translator != null and _lang != "en":
		if TranslationServer.get_locale() != _lang:
			TranslationServer.set_locale.call_deferred(_lang)
	elif what == NOTIFICATION_WM_CLOSE_REQUEST:
		if _log_missing and _translator != null:
			_flush_dev()
	elif what == NOTIFICATION_PREDELETE:
		_release()


func _exit_tree() -> void:
	_release()


func _release() -> void:
	if _released:
		return
	_released = true
	if _translator != null:
		if _log_missing:
			_flush_dev()
		TranslationServer.remove_translation(_translator)
		_translator = null


## Режим дампа: выгружает скрипты и текстовые ресурсы в DEFILADE_RU_DUMP_DIR для обновления .pot после патчей игры.
func _run_dump() -> void:
	var out_dir := OS.get_environment("DEFILADE_RU_DUMP_DIR")
	if out_dir == "":
		return
	DirAccess.make_dir_recursive_absolute(out_dir)

	var wanted_ext := {
		"gdc": true,
		"gd": true,
		"scn": true,
		"tscn": true,
		"res": true,
		"tres": true,
		"json": true,
		"gdextension": true,
		"import": true,
		"cfg": true,
	}
	var dumped := 0
	var stack: Array[String] = ["res://"]
	while not stack.is_empty():
		var cur: String = stack.pop_back()
		var d := DirAccess.open(cur)
		if d == null:
			continue
		d.list_dir_begin()
		var name := d.get_next()
		while name != "":
			if not name.begins_with(".") or name == ".godot":
				var full := cur.path_join(name) if cur != "res://" else ("res://" + name)
				if d.current_is_dir():
					if name != "imported" and name != "shader_cache":
						stack.append(full)
				else:
					var ext := name.get_extension().to_lower()
					if wanted_ext.has(ext):
						var rel := full.trim_prefix("res://")
						var dst := out_dir.path_join(rel)
						DirAccess.make_dir_recursive_absolute(dst.get_base_dir())
						var raw := FileAccess.get_file_as_bytes(full)
						var wf := FileAccess.open(dst, FileAccess.WRITE)
						if wf != null:
							wf.store_buffer(raw)
							wf.close()
							dumped += 1
			name = d.get_next()
		d.list_dir_end()

	var ts := TextServerManager.get_primary_interface()
	var diag := {
		"dumped_files": dumped,
		"os_name": OS.get_name(),
		"os_locale": OS.get_locale(),
		"ts_locale": TranslationServer.get_locale(),
		"text_server": ts.get_name() if ts != null else "null",
		"has_break_iterators": ts.has_feature(TextServer.FEATURE_BREAK_ITERATORS) if ts != null else false,
		"sentry_dsn": str(ProjectSettings.get_setting("sentry/options/dsn", "<unset>")),
		"sentry_sample_rate": str(ProjectSettings.get_setting("sentry/options/sample_rate", "<unset>")),
	}
	var df := FileAccess.open(out_dir.path_join("_meta.json"), FileAccess.WRITE)
	if df != null:
		df.store_string(JSON.stringify(diag, "  "))
		df.close()
