extends RefCounted
## Everything the site has to say. All of it was written for this theme, and nobody in it exists but
## POSTERS, who posted the stories of the real site around 2000. They are names in bylines and no more.
## [links], {quotes} and *bold*.

const MOTTO := "News for throats. Stuff that carries."
## For each window its own, so that no two have the same at once. The first is CmdrTaco's.
const POSTERS := [["CmdrTaco", "CowboyNeal", "CmdrTaco", "pudge"], ["Hemos", "Cliff", "Hemos", "jamie"], ["timothy", "Roblimo"], ["michael", "chrisd"]]
const MENU := [["Login", ["Why Sing?", "Why Not?"]], ["Sections", ["*Main*", "Ballads", "Duets", "Disco", "Shower", "4 more"]], ["Help", ["FAQ", "Lyrics", "Water"]],
	["Stories", ["Old Songs", "Old Keys", "Topics", "Encores"]], ["About", ["Volume", "Neighbors", "Awards"]]]
const STORIES := [
	{title = "Karaoke Bar Migrates to Open Mic", dept = "license-was-always-free", art = 0,
		body = "[half_a_verse] writes {\"After eleven years on a proprietary microphone, our local bar is [moving to an open one]. Uptime is excellent. Quality control is left to the community.\"} The old one is available for parts.", more = 214, of = 380},
	{title = "Ask Slashdot: Too Late to Learn the Second Verse?", dept = "mumble-with-confidence", art = 7,
		body = "[An anonymous baritone] asks: {\"I have shipped the first verse for twenty years and hum the rest. Is there a [migration path], or should I declare it a chorus?\"} We have all been there. Nobody came back.", more = 512, of = 777},
	{title = "Nine of Ten Tambourines Found Off by One", dept = "fencepost", art = 3,
		body = "[clap_trap] points to a [study] in which ten volunteers were told to hit it {\"on the two and the four.\"} One did. The others are now a jazz trio, three times.", more = 96, of = 128},
	{title = "Cat Covers Ears, Cites Prior Art", dept = "everyone-is-a-critic", art = 2,
		body = "[litterbox_hero] writes {\"Our cat has [filed an objection] to the high note at the end. She claims to have published it at 4AM in March, from the hallway.\"} Details are thin. The note is not.", more = 401, of = 512},
	{title = "Key Change Merged Without Review", dept = "up-a-half-step-and-pray", art = 4,
		body = "[sudo_soprano] writes {\"Somebody pushed a [key change] straight into the last chorus. It passed on the first singer and broke everyone downstream.\"} A rollback is not planned.", more = 233, of = 256},
	{title = "Microphone Handed to Dave Despite Known Issues", dept = "who-gave-dave-the-mic", art = 1,
		body = "The [advisory] is four years old, but [table_nine] reports that he got it again. {\"He holds it like an ice cream.\"} The suggested workaround is another round.", more = 640, of = 911},
	{title = "Cluster of 40 Backing Singers Reaches Harmony", dept = "imagine-one-of-these", art = 5,
		body = "[ooh_and_aah] writes {\"We [networked] forty of them in a stairwell. Latency is awful, but the doo-wop scales linearly.\"} The neighbors have asked for the source.", more = 187, of = 300},
	{title = "Reverb Considered Harmful (ful) (ful)", dept = "goto-chorus", art = 6,
		body = "[dry_signal] argues that [reverb] only hides the bugs. In other news, the shower remains the most widely deployed platform, and nobody has filed a report against it.", more = 144, of = 145},
]
const POLL := ["My Microphone Technique", ["Too close", "Too far away", "Upside down", "What microphone?", "The cat sings for me"]]
const ASK := ["Best Distro for Duets?", "Does Honey Scale?", "Recovering a Lost Voice?", "Is Vibrato a Bug?", "Who Owns the Encore?", "How Do You Exit a Bridge?", "Backing Up Vocals?", "Beer as a Service?", "Why Is It in E Flat?", "Can Falsetto Be Undone?", "Portable Tambourines?"]
const REPLIES := [["Re:Is this thing on?", "Funny"], ["Re:In my key this works", "Informative"], ["First chorus!", "Funny"], ["Re:You must be new here, take the harmony", "Insightful"],
	["In the shower, song sings you", "Funny"], ["1. Sing  2. ???  3. Encore", "Funny"], ["Re:Works on my microphone", "Interesting"], ["Re:Nothing for you to hear here", "Funny"], ["RTFL (Read The Fine Lyrics)", "Informative"], ["Re:Sources say it goes higher", "Interesting"]]
const PEOPLE := ["table_nine (4096)", "sudo_soprano (1337)", "clap_trap (80211)", "An Anonymous Baritone", "litterbox_hero (404)", "ooh_and_aah (65535)", "dry_signal (127)"]

## Who posts in a window, in such an order that story `first` is by the first of them. Story n is by
## the one at n % size.
static func posters(window: int, first: int) -> Array:
	var team: Array = POSTERS[window % POSTERS.size()]
	return range(team.size()).map(func(k): return team[posmod(k - first, team.size())])

static func date(n: int) -> String:
	return "%s December %d, @%02d:%02d%s" % [["Sunday", "Saturday", "Friday"][n % 3], 28 - n % 3, 9 - n % 9, (21 + n * 17) % 60, "PM" if n % 2 == 0 else "AM"]
