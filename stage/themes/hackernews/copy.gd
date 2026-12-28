extends Object
## Everything that is written on the page. All of it was made up for this theme.

const SITE := "Heckler News"
const NAV := ["new", "encores", "quibbles", "duets", "submit"]
const GRAYS := ["dddddd", "cecece", "bebebe", "aeaeae", "9c9c9c", "888888", "828282", "737373", "5a5a5a", "000000"]   ## How the page fades a comment, from the faintest.
const PEOPLE := ["reverb_pending", "mic2_is_dead", "throwaway_alto", "bridgeskipper", "latency_lad", "wetsignal", "onemoresong", "halfstepup", "falsetto_ops", "tambourine_as_a_service"]

## Titles that somebody has read already, and where they are from.
const POSTS := [
	["Show HN: A tambourine with no dependencies", " (example.com)"],
	["The unreasonable effectiveness of la la la", " (example.org)"],
	["Ask HN: Who is holding my drink? (December)", ""],
	["Falsetto considered helpful", " (example.net)"],
	["You might not need a bridge", " (example.com)"],
	["A visual guide to the space between two claps", " (example.org)"],
	["Postmortem: the high note of 1 a.m.", " (example.com)"],
	["Reverb is all you need [pdf]", " (example.net)"],
	["Show HN: I rewrote my shower in a warmer key", " (example.com)"],
	["Why we moved our chorus back to a single server", " (example.org)"],
	["Microphones are hard", " (example.com)"],
	["I just want to sing one song (2009)", " (example.net)"],
]

## [How deep it is nested, what it says]. An answer follows what it answers.
const COMMENTS := [
	[0, "I've been running this chorus in production for eleven years. It scales."],
	[1, "Same here. We only restart it for the bridge."],
	[0, "Can someone explain the second verse to a baritone?"],
	[1, "It is the first verse, but you know the words now."],
	[2, "This should be the top comment."],
	[0, "Please add the year to the title."],
	[0, "I built a clone of this song in a weekend. It has fewer notes."],
	[1, "Nice! Does it work offline?"],
	[2, "It only works offline."],
	[0, "Is there a version that runs without a drummer?"],
	[0, "Happy to answer questions. I'm the tambourine."],
	[1, "What is your stack?"],
	[2, "Jingles."],
	[0, "The chorus is O(n) and nobody here has seen n."],
	[0, "Works in my shower."],
	[1, "Your shower has excellent hardware."],
	[0, "We tried clapping on 2 and 4 at my last company. Life changing."],
	[0, "Slightly off topic, but how long did the logo take?"],
	[0, "Rewrote it in a minor key. 40% sadder, same memory."],
	[1, "Benchmarks?"],
	[2, "My aunt cried in under 200 ms."],
	[0, "Meta: this is why I still come here."],
]
