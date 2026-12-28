extends Object
## What a singer can be doing, for the line that says so: while it lasts, and once it is over.

const WAYS := [
	["Warbling", "Warbled"], ["Serenading", "Serenaded"], ["Caroling", "Caroled"], ["Do-re-mi-ing", "Do-re-mi'd"], ["Chirping", "Chirped"], ["Showboating", "Showboated"],
	["Tra-la-la-ing", "Tra-la-la'd"], ["Melismating", "Melismated"], ["Razzmatazzing", "Razzmatazzed"], ["Bel-cantoing", "Bel-cantoed"],
	["Belting", "Belted"], ["Hollering", "Hollered"], ["Raising the roof", "Raised the roof"], ["Bellowing", "Bellowed"], ["Wailing", "Wailed"], ["Waking the neighbors", "Woke the neighbors"],
	["Crooning", "Crooned"], ["Humming", "Hummed"], ["Cooing", "Cooed"], ["Purring", "Purred"], ["Lullabying", "Lullabied"],
	["Whinnying", "Whinnied"], ["Yodeling", "Yodeled"], ["Trilling", "Trilled"], ["Soaring", "Soared"],
	["Rumbling", "Rumbled"], ["Growling", "Growled"], ["Booming", "Boomed"], ["Finding the basement", "Found the basement"],
	["Harmonizing", "Harmonized"], ["Lilting", "Lilted"], ["Nightingaling", "Nightingaled"], ["Vibratoing", "Vibratoed"],
	["Takin' 'em to church", "Took 'em to church"], ["Showing how it's done", "Showed how it's done"], ["Shredding the mic", "Shredded the mic"], ["Gleaming the cube", "Gleamed the cube"],
	["Transcending", "Transcended"], ["Beatifying", "Beatified"], ["Resonating", "Resonated"],
	["Taking it to the bridge", "Took it to the bridge"], ["Landing the mothership", "Landed the mothership"], ["Refusing to fake the funk", "Refused to fake the funk"],
	["Bringing the stank", "Brought the stank"], ["Moving the furniture", "Moved the furniture"], ["Blessing the mic", "Blessed the mic"], ["Astral projecting", "Astral projected"],
	["Going full Swayze", "Went full Swayze"], ["Upping cowbell", "Upped cowbell"], ["Immanentizing the eschaton", "Immanentized the eschaton"],
]
const SOON := ["Inhaling", "Clearing throat", "Tapping foot", "Wetting whistle", "Cracking knuckles", "Untangling cable"]
const TIPS := ["Hold the mic, not your breath", "Point at someone on the high note", "Close your eyes, it adds an octave", "The bridge comes back. Be ready",
	"Nobody knows the second verse", "Lean into the key change"]
const TRY := ["one more time, but louder", "the same song, as a ballad", "give the chorus to the room", "find my key", "sing it like nobody is typing"]

const APART := 10   ## At least this many other words come between a word and its return.
static var _round := []
static var _next := 0

## The next words, for all four mics from the same shuffled round: no two show the same, and all have their turn before a new round.
static func deal() -> Array:
	if _next == _round.size():
		var late := _round.slice(-APART)
		var first := WAYS.filter(func(it): return it not in late)
		first.shuffle()
		var rest := first.slice(APART) + late
		rest.shuffle()
		_round = first.slice(0, APART) + rest
		_next = 0
	_next += 1
	return _round[_next - 1]
