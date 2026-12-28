extends RefCounted
## Everything that people write on the page, from posts.json. A comment that starts with ">" answers the one above it,
## ">>" answers that one, and so on. A post without comments of its own gets the general ones.

var posts := []      ## Each {title, chains}. A chain is one comment and all that follows from it, as [how deep, text].
var general := []
var answers := {}    ## What the singing brings on: hit, long, rest and handoff.
var told := {}       ## Which of those comes next.
var names := []
var singers := []

func _init() -> void:
	var file = JSON.parse_string(FileAccess.get_file_as_string("res://themes/showpost/posts.json"))
	if not file is Dictionary:
		push_error("posts.json can't be read, so the page stays empty")
		file = {}
	for it in file.get("posts", []):
		posts.append({title = str(it.get("title", "")), chains = _chains(it.get("comments", []))})
	general = _chains(file.get("general", []))
	for kind in file.get("answers", {}):
		answers[kind] = _chains(file.answers[kind])
	names = file.get("names", ["somebody"])
	singers = file.get("singers", ["singer"])

static func _chains(lines: Array) -> Array:
	var chains := []
	for line: String in lines:
		var text := line.lstrip("> ")
		var deep := line.left(line.length() - text.length()).count(">")
		if deep == 0 or not chains:
			chains.append([])
		chains[-1].append([deep, text])
	return chains

## The chains that a window goes through: those of its post, then the general ones. `turn` keeps two windows apart.
func thread(post: int, turn: int) -> Array:
	var all: Array = posts[post].chains.duplicate() if post < posts.size() else []
	for n in general.size():
		all.append(general[(n + turn * 4) % general.size()])
	return all
