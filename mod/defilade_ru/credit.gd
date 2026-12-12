extends HBoxContainer
## Аккуратная строка версии русификатора в нижней части главного меню (под версией игры).

const _LINE := 22.0

var _mark: Label
var _page: Control


static func watch(n: Node, ver: String) -> void:
	if n is CanvasLayer and n.get_script() != null and (n.get_script() as Script).get_global_name() == &"TesterMenu":
		n.ready.connect(_attach.bind(n, ver), CONNECT_ONE_SHOT)


static func _attach(menu: Node, ver: String) -> void:
	var mark := menu.get("_mark") as Label
	var page := menu.get("_main_page") as Control
	if mark != null and page != null:
		mark.add_child(new(mark, page, ver))


func _init(mark: Label, page: Control, ver: String) -> void:
	_mark = mark
	_page = page
	name = "DefiladeRuCredit"
	auto_translate_mode = AUTO_TRANSLATE_MODE_DISABLED
	mouse_filter = MOUSE_FILTER_IGNORE
	position.y = _LINE
	var by := Label.new()
	by.auto_translate_mode = AUTO_TRANSLATE_MODE_DISABLED
	by.text = "Русификатор Defilade_ru %s" % ver if ver != "" else "Русификатор Defilade_ru"
	by.add_theme_color_override(&"font_color", mark.get_theme_color(&"font_color"))
	by.add_theme_font_override(&"font", mark.get_theme_font(&"font"))
	by.add_theme_font_size_override(&"font_size", mark.get_theme_font_size(&"font_size"))
	add_child(by)


func _ready() -> void:
	_page.visibility_changed.connect(_sync)
	_mark.item_rect_changed.connect(_sync)
	_sync()


func _sync() -> void:
	visible = _page.visible and _mark.global_position.y + _LINE + _mark.size.y + 8.0 <= get_viewport_rect().size.y
