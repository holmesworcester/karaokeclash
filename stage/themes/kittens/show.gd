extends RefCounted
## What every kitten does, and when. Positions are in screen heights, with y down; the floor is FLOOR and the
## screen is `wide` across. Nothing here draws, so the whole story can be run headless.

const FLOOR := 0.965
const GRAVITY := 2.6
const HOP := 1.0                  ## Faster than any jump on a meow.
const EACH := 18                 ## Kittens per meowing mic.
enum { SIT, TAICHI, CIRCLE, FLY, TUMBLE }

class Kitten:
	var team: int                ## 1, 2 or 3: the mic it belongs to.
	var n: int                   ## Its number in the team.
	var home: Vector2
	var p: Vector2
	var v := Vector2.ZERO
	var size: float
	var angle := 0.0
	var spin := 0.0
	var squash := 0.0            ## Positive is flat and wide, negative is long.
	var face := 1.0
	var mode := 0
	var pose := "sit"
	var mouth := 0.0             ## Seconds left of an open mouth.
	var born := -1.0             ## When it dropped in; below zero it has not come yet.
	var rest := 0.0

var cats: Array[Kitten] = []
var wide := 1.7778
var rng := RandomNumberGenerator.new()
var clock := 0.0
var launches := 0

func _init(width := 1.7778) -> void:
	wide = width
	rng.seed = 828
	# Three rows, back to front, so that everybody is seen.
	for n in EACH * 3:
		var c := Kitten.new()
		c.team = 1 + n % 3
		c.n = n / 3
		var row: int = c.n % 3
		var place := (c.n / 3 * 3 + c.team - 1 + row * .37) / float(EACH)
		c.home = Vector2(wide * (.035 + .93 * fposmod(place, 1.0)), FLOOR - (2 - row) * .115)
		c.size = [.19, .235, .29][row] * rng.randf_range(.92, 1.08)
		c.p = c.home
		c.face = 1.0 if c.home.x < wide / 2 else -1.0
		cats.append(c)
	# The first one stands alone in the middle, large, for the first meow.
	var hero := cats[0]
	hero.home = Vector2(wide / 2, FLOOR)
	hero.size = .44
	hero.p = hero.home
	cats.sort_custom(func(a, b): return a.home.y < b.home.y)

## A mic said "meow". `room` is the time to its next one, in seconds, and `count` how many it has said.
func meow(team: int, room: float, count: int) -> void:
	var mine := cats.filter(func(c): return c.team == team)
	mine.sort_custom(func(a, b): return a.n < b.n)
	# A few more arrive with every meow until the floor is full.
	var want := mini(EACH, 1 if count == 1 else 1 + (count - 1) * 2)
	for k in mine.size():
		var c: Kitten = mine[k]
		if k >= want:
			continue
		if c.born < 0:
			c.born = clock
			if count > 1:
				c.p = Vector2(c.home.x, -.15 - .05 * (k % 4))
				c.mode = FLY
				c.v = Vector2(0, .5)
				c.spin = rng.randf_range(-3, 3)
			continue
		if c.mode == SIT:
			# Higher the more time there is to come down again.
			var air := clampf(room * .82, .14, .62)
			c.v = Vector2(0, -GRAVITY * air / 2)
			c.squash = -.28
			c.mode = FLY
			c.spin = 0
		elif c.mode == TAICHI or c.mode == CIRCLE:
			c.squash = -.22
		c.mouth = minf(.3, room * .7)

## Every kitten jumps as hard as a kitten can: out through the top or a side, and in from the other.
func launch() -> void:
	launches += 1
	for c in cats:
		if c.born < 0:
			c.born = clock
		c.mode = FLY
		var high := rng.randf() < .5
		if high:
			c.v = Vector2(rng.randf_range(-.18, .18), -rng.randf_range(2.35, 2.95))
		else:
			c.v = Vector2(rng.randf_range(.65, 1.5) * (1 if rng.randf() < .5 else -1), -rng.randf_range(1.7, 2.5))
		c.spin = rng.randf_range(2.5, 9) * signf(c.v.x + .001)
		c.face = signf(c.v.x + .001)
		c.squash = -.4

## A bark from `from`: the kittens near it bolt away, further and faster the louder it is (0..1).
func scatter(from: Vector2, loud: float) -> void:
	var reach := wide * loud * loud
	for c in cats:
		if c.born < 0 or absf(c.p.x - from.x) > reach:
			continue
		var away := signf(c.p.x - from.x)
		if away == 0:
			away = 1.0
		c.mode = FLY
		c.v = Vector2(away * rng.randf_range(.6, 1.7) * loud, -rng.randf_range(.7, 1.6) * loud - .2)
		c.spin = away * rng.randf_range(1, 5) * loud
		c.face = away
		c.squash = -.3 * loud
		c.mouth = .3

## `scene` is what the story asks for now: SIT, TAICHI or CIRCLE. Kittens in the air finish their flight first.
func tick(dt: float, scene: int, bar: float, charge: float) -> void:
	clock += dt
	var steps := maxi(1, ceili(dt * 90))
	for s in steps:
		_step(dt / steps, scene, bar, charge)

func _step(dt: float, scene: int, bar: float, charge: float) -> void:
	for c in cats:
		if c.born < 0:
			continue
		c.mouth = maxf(0, c.mouth - dt)
		c.squash = move_toward(c.squash * exp(-dt * 7), 0, dt * .3)
		match c.mode:
			FLY, TUMBLE:
				_fly(c, dt)
			_:
				if scene == CIRCLE:
					_circle(c, dt, bar, charge)
				elif scene == TAICHI:
					_taichi(c, dt, bar)
				else:
					_sit(c, dt, bar)
				c.mode = scene
	_bump()

func _fly(c: Kitten, dt: float) -> void:
	c.v.y += GRAVITY * dt
	c.p += c.v * dt
	c.angle += c.spin * dt
	var half := c.size / 2
	# The screen has no edges: out on one side, in on the other.
	c.p.x = fposmod(c.p.x + half, wide + c.size) - half
	if c.p.y < -c.size * .2 and c.v.y < -.35:
		c.p.y += 1.0 + c.size * 1.2
	if c.p.y >= c.home.y and c.v.y > 0:
		c.p.y = c.home.y
		if c.v.y > .75:
			# Too fast to land on its feet: it bounces and rolls.
			c.mode = TUMBLE
			c.squash = minf(.45, c.v.y * .2)
			c.v = Vector2(c.v.x * .66 + rng.randf_range(-.2, .2), -c.v.y * .34)
			c.spin = c.v.x * 11 + rng.randf_range(-2, 2)
		else:
			c.mode = SIT
			c.squash = .24
			c.v = Vector2.ZERO
			c.spin = 0
			c.rest = .25 if absf(c.angle) > .5 else 0.0

func _upright(c: Kitten, dt: float, to := 0.0) -> void:
	c.angle = lerp_angle(c.angle, to, 1 - exp(-dt * 12))

func _sit(c: Kitten, dt: float, bar: float) -> void:
	c.rest = maxf(0, c.rest - dt)
	c.p = c.p.lerp(c.home, 1 - exp(-dt * 3.5))
	_upright(c, dt, .045 * sin(bar * TAU * 2 + c.n))

func _taichi(c: Kitten, dt: float, bar: float) -> void:
	# Ranks, all together: one slow form every half bar.
	var row := c.n % 3
	var spot := Vector2(wide * (.06 + .88 * ((c.n / 3 * 3 + c.team - 1) / float(EACH - 1))) + (row - 1) * .02, c.home.y)
	var sway := sin(bar * TAU)
	c.p = c.p.lerp(spot + Vector2(sway * .035, -absf(cos(bar * TAU)) * .018), 1 - exp(-dt * 6))
	c.face = 1.0 if fposmod(bar, 1.0) < .5 else -1.0
	_upright(c, dt, sway * .2)
	c.squash = lerpf(c.squash, .1 * sin(bar * TAU * 2), 1 - exp(-dt * 8))

func _circle(c: Kitten, dt: float, bar: float, charge: float) -> void:
	var ring := c.n % 3
	var turn := 1.0 if ring != 1 else -1.0
	# The phase follows the bar and speeds up with the charge.
	var a := TAU * ((c.n / 3 * 3 + c.team - 1) / float(EACH) + turn * (bar * .5 + charge * charge * 2.2))
	var radius := Vector2(wide * (.17 + .115 * ring), .08 + .075 * ring)
	var spot := Vector2(wide / 2 + cos(a) * radius.x, FLOOR - .22 + sin(a) * radius.y)
	var was := c.p
	c.p = c.p.lerp(spot, 1 - exp(-dt * 9))
	c.p.y -= absf(sin(a * 9)) * .006 * (1 + charge * 3)
	if absf(c.p.x - was.x) > .0002:
		c.face = signf(c.p.x - was.x)
	_upright(c, dt, c.face * .25 * charge)

## Kittens in the air knock each other about.
func _bump() -> void:
	# Only a hard flight does it: the little hop of a meow disturbs nobody.
	var loose := cats.filter(func(c): return c.born >= 0 and (c.mode == FLY or c.mode == TUMBLE) and c.v.length() > HOP)
	for i in loose.size():
		var a: Kitten = loose[i]
		for b in cats:
			if b == a or b.born < 0:
				continue
			var off: Vector2 = a.p - b.p
			var reach: float = (a.size + b.size) * .27
			if off.length_squared() >= reach * reach or off.length_squared() < .000001:
				continue
			var way := off.normalized()
			var closing: float = (b.v - a.v).dot(way)
			if closing <= .25:
				continue
			a.v += way * closing * .75
			a.spin += way.x * closing * 4
			if b.mode == SIT and closing > .6:
				b.mode = TUMBLE
				b.v = Vector2(-way.x * closing * .6, -closing * .45)
				b.spin = -way.x * 8
			elif b.mode != SIT:
				b.v -= way * closing * .75
				b.spin -= way.x * closing * 4
