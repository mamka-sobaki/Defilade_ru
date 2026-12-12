extends Translation
## Единый объект Translation для Defilade_ru:
## точный поиск -> регулярные шаблоны -> разбиение по строкам/предложениям -> кэш -> лог пропусков.
## Регистрируется один экземпляр, чтобы гарантировать порядок проверки в Godot 4 TranslationDomain.

const MAX_CACHE := 8192
const MAX_MISSES := 4096

var exact_default: Dictionary = {}       # msgid -> msgstr (ui)
var exact_ctx: Dictionary = {}           # "ctx\u0004msgid" -> msgstr (script и пофайловые scripts/<file>.gdc)
var patterns: Array = []                 # [{regex, replace, prefix, contains}]
var log_missing: bool = false
var calls := 0
var resolve_usec := 0

var _pat_by_key: Dictionary = {}
var _pat_rest: Array = []
var _cache: Dictionary = {}
var _cache_size := 0
var _misses: Dictionary = {}
var _skip_rx: RegEx = null
var _cyr_rx: RegEx = null
var _word_rx: RegEx = null
var _seg_rx: RegEx = null


func _init() -> void:
	_skip_rx = RegEx.new()
	_skip_rx.compile("^([0-9\\s.,:/%+-]+|v[0-9]+\\.[0-9]+.*|.*\\bFPS\\b.*)$")
	_cyr_rx = RegEx.new()
	_cyr_rx.compile("[\\x{0400}-\\x{04ff}]")
	_word_rx = RegEx.new()
	_word_rx.compile("[A-Za-z][A-Za-z']*")
	_seg_rx = RegEx.new()
	_seg_rx.compile("[.!?;:][ \\t\\n\\r\\f\\v]+")


func load_bundle(messages_path: String, patterns_path: String) -> bool:
	exact_default.clear()
	exact_ctx.clear()
	patterns.clear()
	_pat_by_key.clear()
	_pat_rest.clear()
	_cache.clear()
	_cache_size = 0
	_misses.clear()

	if not FileAccess.file_exists(messages_path):
		push_warning("[Defilade_ru] Файл перевода не найден: " + messages_path)
		return false
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(messages_path))
	if not (parsed is Dictionary):
		push_warning("[Defilade_ru] Ошибка формата файла перевода: " + messages_path)
		return false

	var ui_dict: Variant = parsed.get("ui", {})
	if ui_dict is Dictionary:
		for k in ui_dict:
			var v: String = String(ui_dict[k])
			if v == "":
				continue
			var ks := String(k)
			if ks.contains("\u0004"):
				exact_ctx[ks] = v
			else:
				exact_default[ks] = v

	if FileAccess.file_exists(patterns_path):
		var p_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(patterns_path))
		if p_parsed is Array:
			for item in p_parsed:
				if not (item is Dictionary):
					continue
				var rx_src := String(item.get("regex", ""))
				var repl := String(item.get("replace", ""))
				if rx_src == "" or repl == "":
					continue
				var rx := RegEx.new()
				if rx.compile(rx_src) != OK:
					push_warning("[Defilade_ru] Пропущен некорректный шаблон: " + rx_src)
					continue
				var pat := {
					"regex": rx,
					"replace": repl,
					"prefix": String(item.get("prefix", "")),
					"contains": String(item.get("contains", "")),
				}
				var idx := patterns.size()
				patterns.append(pat)
				var key := String(item.get("key", ""))
				if key == "":
					_pat_rest.append(idx)
				else:
					if not _pat_by_key.has(key):
						_pat_by_key[key] = []
					_pat_by_key[key].append(idx)
	return true


func _get_message(src_message: StringName, context: StringName) -> StringName:
	calls += 1
	var sub: Variant = _cache.get(context)
	if sub != null:
		var hit: Variant = sub.get(src_message)
		if hit != null:
			return hit
	var t0 := Time.get_ticks_usec()
	var res := _resolve(String(src_message), String(context))
	resolve_usec += Time.get_ticks_usec() - t0
	if sub == null or _cache_size >= MAX_CACHE:
		if _cache_size >= MAX_CACHE:
			_cache.clear()
			_cache_size = 0
		sub = {}
		_cache[context] = sub
	sub[src_message] = res
	_cache_size += 1
	return res


func _get_plural_message(
	src_message: StringName,
	src_plural_message: StringName,
	n: int,
	context: StringName
) -> StringName:
	var hit := _get_message(src_message if n == 1 else src_plural_message, context)
	if hit != &"":
		return hit
	return _get_message(src_message, context)


func _resolve(src: String, ctx: String) -> StringName:
	if src == "":
		return &""
	var out := _translate_text(src, ctx, 0)
	if out == "" and log_missing:
		_record_miss(src, ctx)
	return StringName(out)


func _exact(src: String, ctx: String) -> String:
	if ctx == "":
		var v: Variant = exact_default.get(src)
		if v != null:
			return v
		return String(exact_ctx.get("script\u0004" + src, ""))
	var w: Variant = exact_ctx.get(ctx + "\u0004" + src)
	if w != null:
		return w
	if ctx.begins_with("scripts/"):
		w = exact_ctx.get("script\u0004" + src)
		if w != null:
			return w
	return String(exact_default.get(src, ""))


func _translate_text(src: String, ctx: String, depth: int) -> String:
	var hit := _exact(src, ctx)
	if hit != "" or depth > 2 or patterns.is_empty():
		return hit
	# Если строка уже на кириллице и не содержит латинских слов - не прогоняем через шаблоны повторно.
	if _cyr_rx.search(src) != null and _word_rx.search(src) == null:
		return hit
	var idx: Dictionary = {}
	for k in _pat_rest:
		idx[k] = true
	for wm in _word_rx.search_all(src):
		var cands: Variant = _pat_by_key.get(wm.get_string())
		if cands != null:
			for k in cands:
				idx[k] = true
	var order: Array = idx.keys()
	order.sort()
	for k in order:
		var out := _apply_pattern(patterns[k], src, ctx, depth)
		if out != "":
			return out
	if depth == 0 and src.contains("\n"):
		return _translate_lines(src, ctx)
	if depth <= 1:
		return _translate_sentences(src, ctx)
	return ""


func _translate_sentences(src: String, ctx: String) -> String:
	var cuts: Array[int] = [0]
	for m in _seg_rx.search_all(src):
		cuts.append(m.get_end())
	if cuts[-1] != src.length():
		cuts.append(src.length())
	if cuts.size() < 3:
		return ""
	var best: Dictionary = {0: ""}
	for j in range(1, cuts.size()):
		for i in j:
			if not best.has(i):
				continue
			var seg := src.substr(cuts[i], cuts[j] - cuts[i])
			var t := _translate_text(seg, ctx, 2)
			var core := seg.rstrip(" \t\n\r\f\v")
			if t == "" and core != seg:
				t = _translate_text(core, ctx, 2)
				if t != "":
					t += seg.substr(core.length())
			if t != "":
				best[j] = best[i] + t
				break
	return best.get(cuts.size() - 1, "")


func _translate_lines(src: String, ctx: String) -> String:
	var lines := src.split("\n")
	var missed: PackedStringArray = []
	for i in lines.size():
		var ln := lines[i]
		if ln == "":
			continue
		var t := _translate_text(ln + "\n", ctx, 1).trim_suffix("\n")
		if t == "":
			t = _translate_text(ln, ctx, 1)
		if t != "":
			lines[i] = t
		else:
			missed.append(ln)
	if missed.size() == lines.size() - lines.count(""):
		return ""
	if log_missing:
		for ln in missed:
			_record_miss(ln, ctx)
	return "\n".join(lines)


func _apply_pattern(pat: Dictionary, src: String, ctx: String, depth: int) -> String:
	var pref: String = pat["prefix"]
	if pref != "" and not src.begins_with(pref):
		return ""
	var cont: String = pat["contains"]
	if cont != "" and not src.contains(cont):
		return ""
	var m: RegExMatch = (pat["regex"] as RegEx).search(src)
	if m == null:
		return ""
	var out: String = pat["replace"]
	for i in range(m.get_group_count(), 0, -1):
		var grp := m.get_string(i)
		var tk := "$t%d" % i
		if out.contains(tk):
			var t := _translate_text(grp, ctx, depth + 1)
			if t == "" and log_missing:
				_record_miss(grp, ctx)
			out = out.replace(tk, t if t != "" else grp)
		var rk := "$T%d" % i
		if out.contains(rk):
			var r := _translate_text(grp, ctx, depth + 1)
			if r == "":
				return ""
			out = out.replace(rk, r)
		out = out.replace("$%d" % i, grp)
	return out


func _record_miss(src: String, ctx: String) -> void:
	if src.length() < 2 or _misses.size() >= MAX_MISSES:
		return
	if _skip_rx.search(src) != null or _cyr_rx.search(src) != null:
		return
	var k := ctx + "\t" + src
	_misses[k] = int(_misses.get(k, 0)) + 1


func flush_misses(out_path: String) -> void:
	if _misses.is_empty():
		return
	DirAccess.make_dir_recursive_absolute(out_path.get_base_dir())
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	if f == null:
		return
	f.store_line("count\tctx\ttext")
	for k in _misses:
		var clean := String(k).replace("\n", "\\n")
		f.store_line("%d\t%s" % [int(_misses[k]), clean])
	f.close()
