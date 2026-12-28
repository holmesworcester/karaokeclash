extends RefCounted
## What the advertisements say. Adequon is not a company. It would like to be.

const HEADS := {
	deck = ["It records.\nIt also plays.", "The door opens slowly.\nOn purpose.", "Two needles.\nBoth move."],
	tape = ["Ninety minutes.\nGive or take.", "Side B.\nIncluded.", "Rewinds\nlike new."],
	turntable = ["33⅓.\nExactly.", "Round.\nAnd proud of it.", "It goes around.\nThat is all."],
	boombox = ["Portable,\nif you are strong.", "Ten batteries.\nNo regrets.", "The future\nhas a handle."],
	receiver = ["Now with\na bigger knob.", "Twelve sliders.\nOne feeling.", "Loud\nis a setting."],
}
const SPECS := {
	deck = "WOW 0.04%   FLUTTER LESS",
	tape = "TYPE II BIAS   TYPE I MANNERS",
	turntable = "DIRECT DRIVE   INDIRECT PRAISE",
	boombox = "4 BANDS   2 SPEAKERS   1 HANDLE",
	receiver = "120 WATTS   PER PERSON",
}
const PRAISE := {
	1: ["HI-FI!", "NEW!", "LOUD!"],
	2: ["SUPER\nHI-FI!", "HIGH\nGRADE!", "EXTRA\nBASS!"],
	3: ["ULTRA\nHI-FI!", "PURE\nMETAL!", "FULL\nPOWER!", "STUDIO\nGRADE!"],
}
const GRADES := ["", " S", " SX", " SX-D", " SX-D PRO", " SX-D PRO II"]

static func pick(list: Array, seed_: int) -> String:
	return list[posmod(seed_, list.size())]
