extends MultiMeshInstance2D
## Some of one jointed figure. Its loops are baked as bone moves that the shader reads, so a whole litter costs one draw.

const Needle := preload("res://themes/moonwar/needle.gd")
const FRAMES := 24

var kind: Dictionary

## All figures of the file: a net, its loops and where its picture is.
static func read(path: String) -> Dictionary:
	var kinds: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
	for name_ in kinds:
		var it: Dictionary = kinds[name_]
		var points := PackedVector2Array()
		var uvs := PackedVector2Array()
		var hold := PackedColorArray()
		for k in range(0, it.points.size(), 7):
			points.append(Vector2(it.points[k], it.points[k + 1]))
			uvs.append(Vector2(it.points[k + 2], it.points[k + 3]))
			hold.append(Color(it.points[k + 4] / 255, it.points[k + 5] / 255, it.points[k + 6]))
		var parts := []
		parts.resize(Mesh.ARRAY_MAX)
		parts[Mesh.ARRAY_VERTEX] = points
		parts[Mesh.ARRAY_TEX_UV] = uvs
		parts[Mesh.ARRAY_COLOR] = hold
		parts[Mesh.ARRAY_INDEX] = PackedInt32Array(it.tris)
		it.mesh = ArrayMesh.new()
		it.mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
		var numbers := PackedFloat32Array(it.moves)
		var table := Image.create_from_data(FRAMES, int(it.bones) * it.clips.size(), false, Image.FORMAT_RGBAF, numbers.to_byte_array())
		it.table = ImageTexture.create_from_image(table)
		it.moves = numbers
	return kinds

func _init(kind_: Dictionary, picture: Texture2D, count: int) -> void:
	kind = kind_
	texture = picture
	material = Needle.look(Needle.FIGURE)
	material.set_shader_parameter("moves", kind.table)
	material.set_shader_parameter("bones", int(kind.bones))
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_2D
	multimesh.use_custom_data = true
	multimesh.mesh = kind.mesh
	multimesh.instance_count = count

func loop(name_: String) -> int:
	return kind.clips.find(name_)

## Stands one of them somewhere: `mix_` of the way from the first loop to the second. `big` is for one point of its scan, and less than 0 turns it round.
func pose(k: int, foot: Vector2, at_: Vector2, big: float, one: int, two: int, phase: Vector2, mix_: float, mist := 0.0) -> void:
	multimesh.set_instance_transform_2d(k, Transform2D(Vector2(-big, 0), Vector2(0, absf(big)), at_ - Vector2(-foot.x * big, foot.y * absf(big))))
	multimesh.set_instance_custom_data(k, Color(fposmod(phase.x, 1), fposmod(phase.y, 1), one * 16 + two + mist, mix_))

## Where a point of the scan is in a loop, still in points of the scan.
func spot(clip: int, bone: String, phase: float, point: Vector2) -> Vector2:
	var at_: int = (clip * int(kind.bones) + kind.names.find(bone)) * FRAMES + int(fposmod(phase, 1) * FRAMES)
	var m: PackedFloat32Array = kind.moves.slice(at_ * 4, at_ * 4 + 4)
	return Vector2(m[0] * point.x - m[1] * point.y + m[2], m[1] * point.x + m[0] * point.y + m[3])
