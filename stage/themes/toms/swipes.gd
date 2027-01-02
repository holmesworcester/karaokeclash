extends RefCounted
## When a mic swipes: on the beat for as long as it sings, and on every "no".

const LEAST := .95     ## Seconds that a swipe on the beat needs to itself.
const NEAR := .45      ## A "no" this close to a beat takes that beat's swipe.
const TIGHT := .22     ## Faster than this nobody can swipe.

static var _no := RegEx.create_from_string("^(no+|nope|nah)$")

static func is_no(text: String) -> bool:
	return _no.search(text.to_lower().strip_edges().trim_prefix("(").rstrip(".,!?;:)\"'-…")) != null

## Beats from one swipe to the next: 1, 2, 4 or 8, as fast as the song lets it be.
static func stride(tempo: float) -> int:
	for beats in [1, 2, 4]:
		if beats / 4.0 / tempo >= LEAST:
			return beats
	return 8

## All swipes of a page: {at, no}, in bars and in order.
static func of(lines: Array, tempo: float) -> Array[Dictionary]:
	var said: Array[float] = []
	for line in lines:
		for w in line.words:
			if is_no(w.text) and (said.is_empty() or w.from - said[-1] >= TIGHT * tempo):
				said.append(w.from)
	var result: Array[Dictionary] = []
	for at in said:
		result.append({at = at, no = true})
	var step := stride(tempo) / 4.0
	var last := -INF
	for line in lines:
		var at := ceilf((line.from - .02) / step) * step
		while at < line.to:
			if at > last + step / 2 and not said.any(func(no): return absf(no - at) < NEAR * tempo):
				result.append({at = at, no = false})
				last = at
			at += step
	result.sort_custom(func(a, b): return a.at < b.at)
	return result
