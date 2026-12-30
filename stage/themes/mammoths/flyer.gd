extends RefCounted
## A mammoth on its way home: under its parachute it comes down from the top of the screen, behind the hills, folds
## nothing, and walks.

const Pieces := preload("res://themes/mammoths/pieces.gd")
const Mammoth := preload("res://themes/mammoths/mammoth.gd")
const SMALL := 0.17
const CANOPY := 0.42
const DROOP := 3.0             ## Until the canopy lies still.
const AFTER := 13.0            ## How long we see it on the ground.
const HAZE := 0.30

var fall: float                ## Seconds in the air, and
var life: float                ## seconds in sight.
var beast := Mammoth.new(randf() * 9)
var side := 1.0 if randf() < 0.5 else -1.0

## `far` is how much of the screen it comes down.
func _init(far: float) -> void:
	fall = 7 + 9 * far
	life = fall + AFTER
	beast.size = SMALL
	beast.dressed = ["pack"]
	beast.wears = ["aviator"]
	beast.goggles = 1.0

func step(age: float, delta: float, clock: float) -> void:
	var down := smoothstep(fall - 0.4, fall, age)
	if age < fall + 4:
		for k in 4:
			beast.feet[k] = Mammoth.STAND[k] + Vector2(6 * sin(clock * 1.3 + k * 1.7), 7) * (1 - down)
	else:
		beast.walk((age - fall) * 0.8, 30, 1, func(_x): return 0.0)
	beast.trunk = Mammoth.mixed(Mammoth.TUCK, Mammoth.HANG, down)
	beast.lid = 0.5
	beast.step(delta, clock)

## From the height `top` to the farthest hill, whose height at `x` is `ridge`.
func draw_far(pen: Pieces, x: float, top: float, ridge: float, age: float) -> void:
	var swing := 0.13 * sin(age * 1.5) * smoothstep(fall, fall - 2, age)
	var spot := Vector2(x + 9 * sin(age * 0.75 + 1), lerpf(top, ridge + 2, minf(1, age / fall)))
	var there := smoothstep(life, life - 3, age)
	var tint := Color(0, 0, HAZE, there)
	var body := spot + Vector2(side * 4.5 * maxf(0, age - fall - 4), 0)
	if age < fall:                              # The canopy is what swings least.
		var cords := spot + Vector2(0, -21).rotated(swing)
		pen.put("canopy", Pieces.place(cords, swing * 0.6, Vector2.ONE * CANOPY), tint)
	else:                                        # It sinks beside its mammoth and stays there.
		var sunk := smoothstep(0, DROOP, age - fall)
		var cords := spot + Vector2(-side * 16 * sunk, -21 + 21 * sunk)
		if sunk < 0.75:
			pen.put("canopy", Pieces.place(cords, -side * 1.1 * sunk, Vector2(1, 1 - 0.75 * sunk) * CANOPY), Color(tint, there * smoothstep(0.75, 0.45, sunk)))
		pen.put("draped", Pieces.place(spot + Vector2(-side * 16, 1), 0, Vector2(CANOPY, CANOPY * smoothstep(0.35, 0.9, sunk))), tint)
	for k in 3:                                 # Printed bills come down with it, and take their time.
		var t := (age - 0.8 - 1.1 * k) / (fall + 1.5)
		if t > 0 and t < 1:
			var bill := Vector2(x + side * (10 + 9 * k) + 7 * sin(age * 1.9 + k * 2.0), lerpf(top, ridge, t))
			pen.put("leaflet", Pieces.place(bill, 0.7 * cos(age * 1.9 + k * 2.0), Vector2(0.34, 0.34 * (0.55 + 0.45 * absf(sin(age * 1.3 + k))))), tint)
	beast.at = body
	beast.flip = side
	beast.roll = swing
	beast.draw(pen, tint)
