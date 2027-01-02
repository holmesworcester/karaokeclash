extends RefCounted
## Which city the sideshow is in, and when it moves: a song that names its cities takes the pit on tour.
## Each city is cities/<slug>.json (the square and its landmarks) and <slug>.map.json (the streets).

const DIR := "res://themes/sideshow/cities"
const TOUR := 3      ## A song that names this many cities moves with them.

static func all() -> Dictionary:
	var found := {}
	for file in DirAccess.get_files_at(DIR):
		if file.ends_with(".json") and file.count(".") == 1:   # Not its maps.
			var spec = JSON.parse_string(FileAccess.get_file_as_string("%s/%s" % [DIR, file]))
			if spec is Dictionary and spec.has("name") and spec.has("landmarks"):
				found[file.get_basename()] = spec
	return found

## Lower case, and nothing but letters and single spaces, with a space at both ends.
static func plain(text: String) -> String:
	var out := " "
	# Dotted, it is the city; hyphens are only how a singer's sheet draws a word out.
	for c in text.to_lower().replace("l.a.", "los angeles ").replace("l.a", "los angeles").replace(".", "").replace("-", ""):
		var code: int = c.unicode_at(0)
		# Scripts without capitals are letters too, but for their punctuation.
		var letter: bool = c.to_upper() != c or c.to_lower() != c or (code > 0x36F and (code < 0x2000 or code > 0x2BFF) and not code in [0x60C, 0x61B, 0x61F, 0x3000, 0x3001, 0x3002])
		if letter:
			out += c
		elif c != "'" and c != "’" and not out.ends_with(" "):
			out += " "
	return out if out.ends_with(" ") else out + " "

static func names(cities: Dictionary) -> Array:
	var list := []
	for slug in cities:
		if cities[slug].has("spot_of"):      # Another place in a city that is listed already.
			continue
		for name_ in [cities[slug].name] + cities[slug].get("aliases", []):
			var it := plain(name_)
			if it.strip_edges():
				list.append([it, slug])
				if it.strip_edges().contains(" "):    # "San-Fran-cisco" arrives as one word.
					list.append([" %s " % it.replace(" ", ""), slug])
	return list

## The first city that `text` names, or "".
static func named(cities: Dictionary, text: String) -> String:
	var line := plain(text)
	var best := ""
	var first := 1 << 30
	for it in names(cities):
		var k := line.find(it[0])
		if k >= 0 and k < first:
			first = k
			best = it[1]
	return best

## Every time a city is sung: [bar, slug], in order. `sheets` are lists of lines, as a lane has them.
## A name may run over two lines, since a heard lyric sheet breaks them anywhere. A spec's "maybe" names,
## such as "la", count only right beside another city.
static func timeline(cities: Dictionary, sheets: Array) -> Array:
	var called := names(cities).map(func(it): return [it[0].strip_edges().split(" "), it[1]])
	var unsure := []
	for slug in cities:
		for name_ in cities[slug].get("maybe", []):
			unsure.append([plain(name_).strip_edges().split(" "), slug])
	var found := {}       # Bar, rounded -> [bar, slug]. Two mics on the same line count once.
	for lines in sheets:
		var words := []   # [plain word, from, to]
		for line in lines:
			for word in line.words:
				for bit in plain(word.text).split(" ", false):
					words.append([bit, word.from, word.to])
		var taken := {}   # Word -> true where a sure name stands.
		for list in [called, unsure]:
			for k in words.size():
				for it in list:
					var bits: PackedStringArray = it[0]
					if not _spells(words, k, bits):
						continue
					if list == unsure and not (taken.has(k - 1) or taken.has(k + bits.size())):
						continue
					if list == called:
						for n in bits.size():
							taken[k + n] = true
					found[roundi(words[k][1] * 16)] = [words[k][1], it[1]]
	var out := found.values()
	out.sort_custom(func(a, b): return a[0] < b[0])
	return out

static func _spells(words: Array, k: int, bits: PackedStringArray) -> bool:
	if k + bits.size() > words.size():
		return false
	for n in bits.size():
		# The words of one name are sung together.
		if words[k + n][0] != bits[n] or n > 0 and words[k + n][1] - words[k + n - 1][2] > 1.0:
			return false
	return true

static func is_tour(line: Array) -> bool:
	var seen := {}
	for it in line:
		seen[it[1]] = true
	return seen.size() >= TOUR

## A city may have more than one place to go (a spec with "spot_of"). The pit is in the city's own, unless the desk
## `asked` for the other by name.
static func spot(cities: Dictionary, slug: String, asked := "") -> String:
	return asked if cities.get(asked, {}).get("spot_of", "") == slug else slug

## Where the pit is at this bar: "" is the old crossing in Oakland. A tour starts where it will first go.
static func at(line: Array, bar: float, home: String) -> String:
	if not is_tour(line):
		return home
	var slug: String = line[0][1]
	for it in line:
		if it[0] > bar + 0.06:
			break
		slug = it[1]
	return slug
