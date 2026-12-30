extends RefCounted
## The yellow stones: a fountain while the lead sings, and the cuts the big ones are drawn with.
## Distances and speeds use the screen height as one unit.

class Stone:
	var p: Vector2
	var v: Vector2
	var radius: float
	var spin: float
	var age := 0.0
	var flash := 0.0

const LIMIT := 240
const TURNS := 120
var cuts := {}
var stones: Array[Stone] = []
var hold := 0.0
var credit := 0.0
var share := 1.0          ## Of the full fountain.
var rng := RandomNumberGenerator.new()

func _init() -> void:
	rng.seed = 804

func tick(dt: float, width: float, lead: Dictionary) -> void:
	if lead.singing:
		if hold <= 0:
			credit += 26 * share
		hold = 0.85
		credit = minf(48, credit + dt * (72 + 74 * clampf(lead.voice, 0, 1)) * share)
		while credit >= 1:
			credit -= 1
			if stones.size() >= LIMIT:
				break
			var s := Stone.new()
			s.radius = rng.randf_range(.012, .031)
			s.p = Vector2(width * rng.randf_range(.035, .965), rng.randf_range(.78, .97))
			s.v = Vector2(rng.randf_range(-.85, .85), -rng.randf_range(1.88, 2.82))
			s.spin = rng.randf_range(-7, 7)
			stones.append(s)
	else:
		hold -= dt
	for j in range(stones.size()-1, -1, -1):
		if stones[j].age > 2.3:
			stones.remove_at(j)
	var steps := maxi(1, ceili(dt * 120))
	for step in steps:
		_step(dt / steps, width)

func _step(dt: float, width: float) -> void:
	# A cell spans the widest stone. Only its eight neighbours can touch it.
	var cells := {}
	for a in stones:
		a.age += dt
		a.flash = maxf(0, a.flash - dt * 6)
		a.v.y += 3.35 * dt
		a.p += a.v * dt
		if a.p.y > 1 - a.radius and a.v.y > 0:
			a.p.y = 1 - a.radius
			a.v.y *= -.88
		if (a.p.x < a.radius and a.v.x < 0) or (a.p.x > width-a.radius and a.v.x > 0):
			a.v.x *= -.9
		var cell := Vector2i((a.p / .065).floor())
		for y in range(cell.y-1, cell.y+2):
			for x in range(cell.x-1, cell.x+2):
				var nearby = cells.get(Vector2i(x,y))
				if nearby:
					for b in nearby:
						_collide(a,b)
		if not cells.has(cell):
			cells[cell] = []
		cells[cell].append(a)

func _collide(a: Stone, b: Stone) -> void:
	var offset := a.p - b.p
	var reach := a.radius + b.radius
	if offset.length_squared() >= reach * reach:
		return
	var normal := offset.normalized()
	var push := normal * (reach - offset.length()) * .5
	a.p += push
	b.p -= push
	var speed := (b.v - a.v).dot(normal)
	if speed > 0:
		a.v += normal * speed * .97
		b.v -= normal * speed * .97
		if speed > .6:
			a.flash = 1
			b.flash = 1

func draw(canvas: Control, size: Vector2, clock: float) -> void:
	for s in stones:
		var scale := minf(1, (2.3 - s.age) * 4)
		if s.radius * size.y * scale > 1.:
			var at := s.p * size.y
			var r := s.radius * size.y * scale
			# Cache projected cuts for the small stones. Their spin rates stay independent.
			var frame := posmod(roundi(clock * s.spin * TURNS / TAU), TURNS)
			if not cuts.has(frame):
				cuts[frame] = _cut(TAU * frame / TURNS, 6)
			canvas.draw_mesh(cuts[frame], null, Transform2D(0, Vector2.ONE*r, 0, at))
## Orthographic projection of a brilliant cut. The crown and pavilion have
## different slopes, so a turning stone catches the light one facet at a time.
## Each corner carries its facet's direction as a color, for the gem shader to bend light with.
func _cut(angle: float, count: int) -> ArrayMesh:
	var vertices := PackedVector2Array()
	var colors := PackedColorArray()
	var turn := Basis(Vector3.RIGHT, -.28 + .13*sin(angle)) * Basis(Vector3.UP, angle)
	var point := turn * Vector3(0, 1.03, 0)
	var top := PackedVector2Array()
	for i in count:
		var a := TAU * i / count
		var b := TAU * (i+1) / count
		var left := Vector3(cos(a), 0, sin(a))
		var right := Vector3(cos(b), 0, sin(b))
		var l := turn * (left + Vector3.DOWN*.24)
		var h := turn * (left*.59 + Vector3.DOWN*.65)
		top.append(Vector2(h.x,h.y))
		var other := turn * (right + Vector3.DOWN*.24)
		var cap := turn * (right*.59 + Vector3.DOWN*.65)
		for tri in [[point,l,other],[l,h,other],[h,cap,other]]:
			var normal: Vector3 = (tri[2]-tri[0]).cross(tri[1]-tri[0]).normalized()
			if normal.z <= 0:
				continue
			for v in tri:
				vertices.append(Vector2(v.x,v.y))
				colors.append(_as_color(normal))
	var table := _as_color(turn * Vector3.DOWN)
	for i in range(1, count-1):
		vertices.append_array(PackedVector2Array([top[0],top[i],top[i+1]]))
		for j in 3:
			colors.append(table)
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_TEX_UV] = vertices
	arrays[Mesh.ARRAY_COLOR] = colors
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh

static func _as_color(n: Vector3) -> Color:
	return Color(n.x * .5 + .5, n.y * .5 + .5, n.z * .5 + .5)

## One large stone, `radius` in points, turned to `angle`.
func big(canvas: Control, at: Vector2, radius: float, angle: float) -> void:
	var frame := posmod(roundi(angle * TURNS / TAU), TURNS)
	if not cuts.has(frame + TURNS):
		cuts[frame + TURNS] = _cut(TAU * frame / TURNS, 10)
	canvas.draw_mesh(cuts[frame + TURNS], null, Transform2D(0, Vector2.ONE*radius, 0, at))
