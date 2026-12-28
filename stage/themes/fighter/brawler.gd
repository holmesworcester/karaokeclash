extends Node3D
## A boxer with a microphone for a head, and the bag that takes the song's punches.
## The gloves and shoes float, so a pose is only a handful of points.

const Toon := preload("res://core/toon.gd")

var color: Color
var side := 1.0            ## 1 faces right.
var body: Node3D
var head: Node3D
var gloves: Array[Node3D] = []
var shoes: Array[Node3D] = []
var bag: Node3D
var bag_look: ShaderMaterial
var band: Array[Node3D] = []
var swing := 0.0
var speed := 0.0
var twist := 0.0
var moves: Array[Dictionary] = []
var turn := 0              ## Which hand is next.
var flash := 0.0

func _init(tint: Color, facing: float) -> void:
	color = tint
	side = facing
	var skin := Toon.paint(Color(0.16, 0.15, 0.2))
	var metal := Toon.paint(Color(0.78, 0.8, 0.86), 0.045, 0.9)
	var suit := Toon.paint(color.lerp(Color.WHITE, 0.08))
	var white := Toon.paint(Color(0.97, 0.95, 0.9))
	body = Node3D.new()
	add_child(body)
	Toon.solid(body, Toon.can(0.34, 0.24, 0.62), Vector3(0, 0.95, 0), white)
	Toon.solid(body, Toon.can(0.262, 0.262, 0.12), Vector3(0, 0.68, 0), skin)
	Toon.solid(body, Toon.can(0.27, 0.3, 0.24), Vector3(0, 0.52, 0), suit)
	Toon.solid(body, Toon.can(0.13, 0.16, 0.2), Vector3(0, 1.3, 0), skin)
	head = Node3D.new()
	head.position = Vector3(0, 1.68, 0)
	body.add_child(head)
	Toon.solid(head, Toon.ball(0.36), Vector3.ZERO, metal, Vector3(1, 1.06, 1))
	for k in 3:  # The grille.
		var hoop := Toon.solid(head, Toon.donut(0.335, 0.375), Vector3.ZERO, skin)
		hoop.rotation = Vector3(PI / 2, k * PI / 3, 0)
	Toon.solid(head, Toon.can(0.375, 0.375, 0.13), Vector3(0, 0.02, 0), suit)
	Toon.solid(head, Toon.can(0.3, 0.2, 0.2), Vector3(0, -0.34, 0), skin)
	for k in 2:
		var eye := Toon.solid(head, Toon.ball(0.075), Vector3((0.13 + 0.17 * k) * side, 0.03, 0.34 - 0.09 * k), white, Vector3(0.9, 1.5, 0.5))
		eye.rotation.y = 0.5 * side
		var tail := Toon.solid(head, Toon.pill(0.045, 0.5), Vector3.ZERO, suit)
		band.append(tail)
	for k in 2:
		var glove := Node3D.new()
		add_child(glove)
		Toon.solid(glove, Toon.ball(0.25), Vector3.ZERO, suit, Vector3(1.12, 1, 1))
		Toon.solid(glove, Toon.ball(0.1), Vector3(0.02 * side, 0.2, 0.12), suit, Vector3(1.5, 1, 1))
		Toon.solid(glove, Toon.can(0.17, 0.19, 0.14), Vector3(-0.25 * side, 0, 0), white).rotation.z = PI / 2
		gloves.append(glove)
		var shoe := Node3D.new()
		add_child(shoe)
		Toon.solid(shoe, Toon.pill(0.13, 0.44), Vector3(0.07 * side, 0.11, 0), suit).rotation.z = PI / 2
		Toon.solid(shoe, Toon.can(0.11, 0.12, 0.2), Vector3(-0.05 * side, 0.27, 0), white)
		shoes.append(shoe)
	bag = Node3D.new()
	bag.position = Vector3(1.75 * side, 3.1, 0)
	add_child(bag)
	bag_look = Toon.paint(Color(0.20, 0.20, 0.27))
	Toon.solid(bag, Toon.pill(0.4, 1.65), Vector3(0, -1.75, 0), bag_look)
	for y in [-1.25, -2.2]:
		Toon.solid(bag, Toon.can(0.415, 0.415, 0.1), Vector3(0, y, 0), white)
	for k in 6:
		Toon.solid(bag, Toon.donut(0.035, 0.075), Vector3(0, -0.88 + k * 0.17, 0), metal).rotation = Vector3(PI / 2, k * PI / 2, 0)

## Where a punch lands, in this figure's own space.
func spot() -> Vector3:
	return bag.position + Vector3(-0.3 * side, -1.7, 0.3)

func punch(kind: String, power: float) -> void:
	moves.append({kind = kind, age = 0.0, hand = turn % 2, power = power, landed = false})
	turn += 1
	if moves.size() > 3:
		moves.pop_front()

func pose(stage: Node, lane, delta: float) -> void:
	var beat: float = stage.beat
	var fight: float = lane.heat
	var hop := absf(sin(PI * beat)) if stage.rate > 0 else 0.3 + 0.1 * sin(stage.clock * 2)
	var lean := 0.0
	var rise := 0.0
	var spin := 0.0
	var fists: Array[Vector3] = [Vector3(0.5, 1.25 + 0.05 * hop, 0.3), Vector3(0.28, 1.12 + 0.07 * hop, 0.55)]
	# Hands down while another mic sings, up when the count begins.
	for k in 2:
		fists[k] = fists[k].lerp(Vector3(0.12 - 0.4 * k, 0.62 + 0.04 * hop, 0.42), 1.0 - fight)
	var kick := 0.0
	for move in moves:
		move.age += delta
		var t: float = move.age / 0.3
		var out := (1.0 - pow(1.0 - clampf(t / 0.25, 0, 1), 3)) * (1.0 - smoothstep(0.35, 1.0, t))
		var goal := Vector3(1.42, 1.4, 0.3)
		match move.kind:
			"hook": goal = Vector3(1.38, 1.5, 0.3 + 1.1 * sin(PI * clampf(t / 0.3, 0, 1)))
			"upper":
				goal = Vector3(1.25, 0.75 + 1.25 * clampf(t / 0.3, 0, 1), 0.35)
				rise += 0.35 * out
			"kick":
				goal = fists[move.hand]
				kick = maxf(kick, out)
				lean -= 0.35 * out
			"super":
				rise += 0.75 * sin(PI * clampf(t * 0.8, 0, 1))
				spin += TAU * smoothstep(0, 0.9, t)
				goal = Vector3(1.4, 1.9, 0.3)
		fists[move.hand] = fists[move.hand].lerp(goal, out)
		lean += 0.16 * out
		if not move.landed and t > 0.12:
			move.landed = true
			speed += (3.0 + 2.6 * move.power) * side
			twist += 2.5 * move.power * (1 if move.hand else -1)
			flash = 0.35
	moves = moves.filter(func(m): return m.age < 0.42)
	rise += 0.07 * hop * (0.4 + 0.6 * fight)
	body.position = Vector3(0.12 * lean * side, rise, 0)
	body.rotation = Vector3(0, spin * side + 0.5 * side, -lean * 0.8 * side)
	head.rotation = Vector3(0.12 * sin(PI * beat) * (1.0 if stage.rate > 0 else 0.0) + 0.25 * lane.voice.get("voice", 0.0), 0.3 * side * (1.0 - fight), 0)
	head.scale = Vector3.ONE * (1.0 + 0.14 * lane.voice.get("voice", 0.0))
	for k in 2:
		var p := fists[k]
		gloves[k].position = Vector3(p.x * side, p.y + rise, p.z)
		gloves[k].scale = Vector3.ONE * (1.0 + 0.3 * maxf(0, p.x - 0.8))
		var tail := band[k]
		var sway := sin(stage.clock * 7 + k * 1.3) * 0.18 - 0.5 * lean
		tail.position = Vector3(-0.5 * side, -0.02 - 0.13 * k + sway * 0.25, -0.1 + 0.1 * k)
		tail.rotation = Vector3(0, 0, (PI / 2 - (0.35 + 0.25 * k + sway) * side))
		var step := 0.05 * sin(PI * beat + PI * k) * fight if stage.rate > 0 else 0.0
		var foot := Vector3((-0.26 + 0.55 * k) + step, maxf(0, 0.06 * sin(PI * beat + PI * k)) * fight + rise * 0.8, 0.1 + 0.1 * k)
		if k == 1:
			foot = foot.lerp(Vector3(1.3, 1.45, 0.3), kick)
		shoes[k].position = Vector3(foot.x * side, foot.y, foot.z)
		shoes[k].rotation.z = 1.1 * kick * side if k == 1 else 0.0
	# A bag on a chain.
	speed += (-swing * 46.0 - speed * 2.6) * delta
	swing = clampf(swing + speed * delta * 0.55, -0.9, 0.9)
	twist *= exp(-delta * 3)
	flash *= exp(-delta * 14)
	bag.rotation = Vector3(0, twist, swing)
	bag_look.set_shader_parameter("flash", flash)
