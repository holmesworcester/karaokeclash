extends RefCounted
## The small print. All of it was written for this theme, and nobody in it exists. Who posted it stands
## in ../slashdot/posts.gd. [Links], {quotes} and *bold* words are marked.

## What the menu says, on which line, and how.
const MENU := [["Login", 14, "head"], ["Why Login?", 30, "link"], ["Why Subscribe?", 45, "link"], ["Sections", 60, "head"], ["Main", 78, "here"],
	["Apache", 94, "link"], ["Apple", 109, "link"], ["Askslashdot", 124, "link"], ["4 more", 141, "more"], ["Books", 156, "link"], ["BSD", 171, "link"], ["2 more", 188, "more"],
	["Developers", 203, "link"], ["Games", 218, "link"], ["10 more", 235, "more"], ["Interviews", 250, "link"], ["Science", 265, "link"], ["YRO", 280, "link"], ["Help", 295, "head"], ["FAQ", 311, "link"], ["Bugs", 326, "link"], ["Stories", 341, "head"], ["Old Stories", 357, "link"], ["Old Polls", 372, "link"], ["Topics", 387, "link"]]
const ARTIST := "This one is by *[%s]*."   ## Before the story under the name of the song.
const STORIES := [
	{on = "Sunday December 28, @09:21AM", dept = "read-the-fine-lyrics", seen = 49, all = 95,
		text = "[half_a_verse] writes {\"The words to this one are now [available in very large type]. I have sung it for twenty years and they are not what I thought.\"} An errata sheet is expected."},
	{on = "Sunday December 28, @08:47AM", dept = "works-in-the-shower", seen = 112, all = 214,
		text = "[sudo_soprano] writes {\"The high note [cannot be reproduced] outside the original environment.\"} The bathroom in question is running a tile floor and no patches."},
	{on = "Saturday December 27, @11:58PM", dept = "one-more-and-then-home", seen = 73, all = 180,
		text = "[table_nine] writes {\"Our venue has [announced last orders] for the fourth time tonight.\"} The release schedule has slipped before. Bring a coat."},
	{on = "Saturday December 27, @10:15PM", dept = "second-verse-same-as-the-first", seen = 36, all = 64,
		text = "[clap_trap] points out that [the chorus] has been reused without changes since the first release. The author calls it stable."},
]
const ASK := ["Portable Tambourines for Travel Use?", "Can I Hum This?", "What Applications Will Drive Echo Performance?", "Recommended Throat Lozenges?", "Has Anyone Used Harmony in an Enterprise?",
	"Weird Requests, Anyone?", "Proper Disposal Of Old Cassettes?", "Large Speaker vs. Small Flat: Best Balance?", "Backing Up Vocals?"]
