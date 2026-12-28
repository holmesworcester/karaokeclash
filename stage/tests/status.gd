extends SceneTree
## Four voices sing in the popups of the realtmux theme, and this writes their status lines, as text. Run with --headless --script.

const Ink := preload("res://themes/realtmux/ink.gd")
const Ways := preload("res://themes/realtmux/ways.gd")
const Lane := preload("res://core/lane.gd")
const VOICES := {
	loud = {voice = 0.95, pitch = 60.0, on_pitch = 0.2}, high = {voice = 0.5, pitch = 74.0, on_pitch = 0.95},
	low = {voice = 0.2, pitch = 45.0, on_pitch = 0.2}, silent = {voice = 0.0, pitch = -1.0, on_pitch = 0.0},
}
const LARGE := Rect2i(0, 0, 83, 19)   ## In a quarter of the screen, as theme.gd has them.
const SMALL := Rect2i(0, 0, 48, 11)

func _init() -> void:
	var stage := {rate = 1.0, tempo = 0.5}
	var sung := []
	for name_ in VOICES:
		var popup := Noon.new(Text.new(), sung.size(), Type.new())
		popup.settle(LARGE, SMALL, Vector2(11, 22))
		popup.spot = SMALL
		sung.append({voice = name_, shown = [], popup = popup, lane = {state = Lane.READY, line = {id = 1}, to_go = 1.5, count = 0, color = Color.RED, voice = {landed = 7}}})
	var step := func(part: String) -> void:
		for it in sung:
			it.popup._clock += 0.1
			it.popup._listen(it.lane, stage, 0.1)
			it.shown.append({part = part, line = it.lane.line.id if it.lane.line else -1, text = said(it.popup._says(it.lane, stage))})
	for k in 10:
		step.call("before")
	for k in 200:   # Twenty seconds, a new line every four and a note every second.
		for it in sung:
			it.lane.merge({state = Lane.SING, line = {id = 2 + k / 40}, voice = VOICES[it.voice].merged({clarity = 0.9, landed = 7 + k / 10})}, true)
		step.call("singing")
	for it in sung:
		it.lane.merge({state = Lane.REST, line = null}, true)
	step.call("after")
	for k in 3000:   # The next turn takes five minutes, with lines of three seconds.
		for it in sung:
			it.lane.merge({state = Lane.SING, line = {id = 100 + k / 30}}, true)
		step.call("again")
	print("STATUS ", JSON.stringify(sung.map(func(it): return {voice = it.voice, shown = it.shown})))
	# Every word at its longest: more than ten minutes, hundreds of notes, and an hour with two digits.
	var long := []
	var popup: Noon = sung[0].popup
	var lane: Dictionary = sung[0].lane
	for pair in Ways.WAYS:
		popup._pair = pair
		popup._sung = 754.0
		popup._held = 0.0
		lane.merge({state = Lane.SING, line = {id = popup._line}, voice = {voice = 0.5, landed = popup._notes + 888}}, true)
		var now := said(popup._says(lane, stage))
		lane.merge({state = Lane.REST, line = null}, true)
		popup._listen(lane, stage, 0.1)
		long.append({pair = pair, now = now, over = said(popup._says(lane, stage)), small = popup._idle(lane, stage)[4][0]})
	var titles := sung.map(func(it): return [LARGE, SMALL].map(func(size): return title(it.popup, size)))
	print("LONG ", JSON.stringify({titles = titles, room = (LARGE.size.x - 4) * 4 / popup._quarters(), small_room = SMALL.size.x - 2, words = long}))
	for it in sung:
		it.popup.free()
	quit()

func title(popup, size: Rect2i) -> String:
	popup.spot = size
	return popup._frame([])[0]

func said(runs: Array) -> String:
	return "".join(runs.map(func(run): return run[0]))

class Noon extends "res://themes/realtmux/modal.gd":
	func _time() -> String:
		return "12:59 PM"

## Stands in for the atlas: a row stays the text that it is.
class Text:
	const NAMES := Ink.NAMES
	func row(runs: Array, _cols: int, _ground := 0) -> String:
		var line := ""
		for k in range(0, runs.size(), 2):
			line += runs[k]
		return line
	func style(fg, bg = 0, bold := false) -> int:
		return Ink.style(fg, bg, bold)

## Stands in for the type.
class Type:
	const GRAY := Color.GRAY
