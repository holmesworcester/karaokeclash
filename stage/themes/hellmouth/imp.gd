extends RefCounted
## A paper devil with joints. Say where his hips, hands and feet are, and his elbows and knees find their own places.

const Paint := preload("res://themes/hellmouth/paint.gd")
const EYES := {tusk = [27, -90, 12], boar = [26, -84, 11], toad = [51, -104, 15], puff = [26, -86, 11.5]}
const SKIN := Color(0.46, 0.46, 0.46)

var canvas: CanvasItem
var home: Transform2D
var head := "tusk"
var body := "lean"
var hip := Vector2(0, -190)
var lean := 0.0
var nod := 0.0
var feet := [Vector2(-52, 0), Vector2(46, 0)]
var hands := [Vector2(-90, -170), Vector2(90, -170)]
var grip := ["open", "open"]
var elbows := [-1.0, 1.0]  ## Which way each one bends: 1 is to the right of an arm that hangs down.
var knees := [-1.0, 1.0]
var open := false
var doze := 0.0
var wag := 0.0             ## Drives the tail.

func _init(canvas_: CanvasItem, home_: Transform2D) -> void:
	canvas = canvas_
	home = home_

## From the neck, where his chest hangs.
func chest() -> Transform2D:
	return Transform2D(lean, hip) * Transform2D(0, Vector2(0, -150))

func put(name: String, at: Transform2D, tint := Color.WHITE) -> void:
	Paint.put(canvas, name, home * at, tint)

## The place of an elbow or a knee between two ends.
static func joint(a: Vector2, b: Vector2, upper: float, lower: float, way: float) -> Vector2:
	var far := clampf(a.distance_to(b), absf(upper - lower) + 1, upper + lower)
	var along := (far * far + upper * upper - lower * lower) / (2 * far)
	return a + (b - a).normalized() * along + (b - a).normalized().orthogonal() * way * sqrt(maxf(0, upper * upper - along * along))

func bone(name: String, a: Vector2, b: Vector2, long: float) -> void:
	put(name, Transform2D((b - a).angle() - PI / 2, Vector2(1, a.distance_to(b) / long), 0, a))

func tail() -> void:
	var root := chest() * Vector2(-24, 150)
	var line := PackedVector2Array()
	for k in 13:
		var u := k / 12.0
		line.append(root + Vector2(-20 - 105 * u, 34 * sin(PI * u) - 120 * u * u) + Vector2(16, 22).rotated(wag + u * 3) * u)
	canvas.draw_set_transform_matrix(home)
	canvas.draw_polyline(line, Paint.INK, 13)
	canvas.draw_polyline(line, SKIN, 8)
	put("dart", Transform2D((line[11] - line[12]).angle(), line[12]))

func leg(n: int) -> void:
	var side := 2 * n - 1
	var from := chest() * Vector2(side * 21, 146)
	var to: Vector2 = feet[n] + Vector2(0, -36)
	var knee := joint(from, to, 108, 104, knees[n])
	put("foot", Transform2D(0, Vector2(side if head == "gigas" else 1, 1), 0, to))
	bone("shin", knee, to, 104)
	bone("thigh", from, knee, 108)

func arm(n: int) -> void:
	var side := 2 * n - 1
	var from := chest() * Vector2(side * 45, 14)
	var elbow := joint(from, hands[n], 100, 94, elbows[n])
	bone("forearm", elbow, hands[n], 94)
	bone("uparm", from, elbow, 100)
	put(grip[n], Transform2D((hands[n] - elbow).angle() - PI / 2, Vector2(side, 1), 0, hands[n]))

func skull() -> void:
	var at := chest() * Transform2D(nod, Vector2(0, -6))
	put(head + ("2" if open and head != "gigas" else ""), at)
	if doze > 0.5 and EYES.has(head):
		var eye: Array = EYES[head]
		canvas.draw_set_transform_matrix(home * at)
		for side in [-1, 1]:
			var spot := Vector2(side * eye[0], eye[1])
			canvas.draw_circle(spot, eye[2] + 1.5, SKIN)
			canvas.draw_arc(spot, eye[2], 0.3, PI - 0.3, 9, Paint.INK, 3)

func trunk() -> void:
	put(body, chest())

func whole() -> void:
	tail()
	leg(0)
	leg(1)
	trunk()
	skull()
	arm(0)
	arm(1)
