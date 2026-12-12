extends RefCounted
## Подключает кириллический шрифт Noto Sans (или fonts/custom.ttf) как резервный (fallback)
## для Inter.woff2, ThemeDB.fallback_font, MenuStyle._fonts и OSD FPV-дрона.
## Если встроенный Inter в игре уже содержит кириллицу - используется Inter,
## а если Inter обрезан только до латиницы - Noto Sans подхватывает кириллицу с той же жирностью и высотой строки.

const _INTER := "res://Assets/UI/fonts/Inter.woff2"
static var _keep: Array[Font] = []

const _MENU_STYLE := "res://scripts/ui/menu_style.gd"
# OpenType тег оси 'wght' в виде int (строковый ключ Godot 4 не применяет).
const _WGHT := 2003265652
static var _noto: FontFile = null
static var _menu_style: Script = null
static var _by_weight := {}
static var _seen := -1

const _FPV := "res://scripts/weapons/fpv_pilot.gd"
static var _fpv: Script = null


static func apply(base_dir: String) -> void:
	var custom_path := base_dir.path_join("fonts/custom.ttf")
	var font_path := custom_path if FileAccess.file_exists(custom_path) else base_dir.path_join("fonts/NotoSans[wght].ttf")
	if not FileAccess.file_exists(font_path):
		push_warning("[Defilade_ru] Шрифт не найден, используется системный fallback: " + font_path)
		return

	var data := FileAccess.get_file_as_bytes(font_path)
	if data.is_empty():
		push_warning("[Defilade_ru] Не удалось прочитать шрифт: " + font_path)
		return

	var ff := FontFile.new()
	ff.data = _match_line_height(data)
	_noto = ff
	if ResourceLoader.exists(_MENU_STYLE):
		_menu_style = load(_MENU_STYLE)
	if ResourceLoader.exists(_FPV):
		_fpv = load(_FPV)

	# Подключаем fallback прямо к Inter.woff2 на случай, если в нем нет кириллических глифов.
	var inter_res: Resource = load(_INTER) if ResourceLoader.exists(_INTER) else null
	if inter_res is FontFile:
		var inter_font: FontFile = inter_res
		var next_fb: Array[Font] = [_font_for_weight(450)]
		for existing in inter_font.fallbacks:
			if existing != null and existing != next_fb[0]:
				next_fb.append(existing)
		inter_font.fallbacks = next_fb
		_keep = [inter_font]

	var fallback_font := ThemeDB.fallback_font
	if fallback_font is FontFile:
		var fb_file: FontFile = fallback_font
		var fb_list: Array[Font] = [_font_for_weight(fb_file.font_weight)]
		for existing in fb_file.fallbacks:
			if existing != null and existing != fb_list[0]:
				fb_list.append(existing)
		fb_file.fallbacks = fb_list


static func sync_fonts() -> void:
	if _noto == null:
		return
	if _fpv != null:
		var pilot: Variant = _fpv.get("current")
		if is_instance_valid(pilot):
			var osd: Variant = (pilot as Object).get("_font")
			if osd is FontVariation and (osd as FontVariation).fallbacks.is_empty():
				var sys: Font = (osd as FontVariation).base_font
				var fb: FontVariation = _font_for_weight((sys as SystemFont).font_weight if sys is SystemFont else 400).duplicate()
				fb.spacing_glyph = (osd as FontVariation).spacing_glyph
				(osd as FontVariation).fallbacks = [fb]
	if _menu_style == null:
		return
	var fonts: Variant = _menu_style.get("_fonts")
	if not (fonts is Dictionary) or (fonts as Dictionary).size() == _seen:
		return
	_seen = (fonts as Dictionary).size()
	for v in (fonts as Dictionary).values():
		if v is FontVariation and (v as FontVariation).fallbacks.is_empty():
			var w := int((v as FontVariation).variation_opentype.get(_WGHT, 400))
			(v as FontVariation).fallbacks = [_font_for_weight(w)]


static func _font_for_weight(latin_weight: int) -> FontVariation:
	var w := clampi(latin_weight, 300, 800)
	if not _by_weight.has(w):
		var v := FontVariation.new()
		v.base_font = _noto
		v.variation_opentype = { _WGHT: w }
		_by_weight[w] = v
	return _by_weight[w]


## Подгоняет вертикальные метрики (hhea) под Inter.woff2, чтобы строки меню и кнопок не разъезжались по высоте.
static func _match_line_height(data: PackedByteArray) -> PackedByteArray:
	var inter: Resource = load(_INTER) if ResourceLoader.exists(_INTER) else null
	var magic := _u16(data, 0) << 16 | _u16(data, 2)
	if not (inter is Font) or not (magic == 0x00010000 or magic == 0x4F54544F):
		return data
	var hhea := -1
	var upm := 0
	for i in _u16(data, 4):
		var rec := 12 + 16 * i
		if rec + 16 > data.size():
			return data
		var tag := data.slice(rec, rec + 4).get_string_from_ascii()
		var off := _u16(data, rec + 8) << 16 | _u16(data, rec + 10)
		if tag == "hhea":
			hhea = off
		elif tag == "head" and off + 20 <= data.size():
			upm = _u16(data, off + 18)
	if hhea < 0 or hhea + 8 > data.size() or upm == 0:
		return data
	var asc := roundi((inter as Font).get_ascent(1000) * upm / 1000.0)
	var desc := -roundi((inter as Font).get_descent(1000) * upm / 1000.0)
	data[hhea + 4] = (asc >> 8) & 0xFF
	data[hhea + 5] = asc & 0xFF
	data[hhea + 6] = (desc >> 8) & 0xFF
	data[hhea + 7] = desc & 0xFF
	return data


static func _u16(d: PackedByteArray, at: int) -> int:
	return d[at] << 8 | d[at + 1] if at + 2 <= d.size() else 0
