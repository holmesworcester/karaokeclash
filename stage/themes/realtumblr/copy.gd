extends Object
## What people wrote. Nobody here is real, and all of them can sing.

const BLOGS := ["yowlbum", "marblemouth-bc", "whalesonglyrics", "koalafied-singer", "roo-the-day-i-stopped", "tiny-tenor-energy", "wickedgoodvibrato", "gingerbreadth", "kitten-on-the-high-c", "moonbythemic", "pinesandneedles", "nebulous-lyrics"]
## For each GIF set: whose it is, and the tags under it.
const SETS := {
	shoes = [4, [["#ootd", "#boots", "#these were made for vocals"], ["#sole music"], ["#laced up for the key change"], ["#new kicks", "#same key"], ["#soft grunge", "#loud chorus"]]],
	denim = [7, [["#denim", "#fashion", "#the donut stays on"], ["#jean therapy"], ["#ripped jeans", "#intact vocals"], ["#thrifted", "#like this melody"], ["#good jeans run in the family"]]],
	shades = [2, [["#sunglasses", "#indoors", "#at karaoke"], ["#who is she", "#mic 4"], ["#too cool for the second verse"], ["#throwing shade at the high note"], ["#indie", "#until the chorus"]]],
	pug = [0, [["#such pitch", "#very chorus", "#wow"], ["#blanket statement: this one can sing"], ["#pug life"], ["#he was told there would be a solo"], ["#me at 3 am", "#one more song"]]],
	hats = [9, [["#roses", "#pale", "#feelings"], ["#wish i was here"], ["#summer", "#but make it a ballad"], ["#pastel", "#pitch perfect"], ["#film", "#no filter", "#ok one filter"]]],
}
## What somebody adds when a line was good.
const ADDED := ["#SAME", "#in tune tho", "#i felt that in my knees", "#crying in tune", "#queued forever", "#ok but the vibrato"]
## The posts in between. A `chain` is who wrote what, the oldest first.
const TALKS := [
	{kind = "chat", who = 4, from = 7, tags = ["#based on a true evening"],
		lines = [["me:", "ok just one song"], ["me:", "*lowers the mic stand to a height nobody has ever used*"], ["me:", "so this next one goes out to the first one"]]},
	{kind = "ask", who = 3, asker = "Anonymous", question = "why do you always pick the one with the key change",
		text = ["because on the other side of the key change i am a different person"], tags = ["#taller, for one"]},
	{kind = "photo", who = 9, from = 5, source = "marblemouth-bc", photo = "sea", over = ["i sang it to the sea.", "the sea left."], tags = ["#tough crowd", "#tide's out"],
		chain = [[2, "in its defense the sea has heard whales"], [5, "SAME"]]},
	{kind = "text", who = 5, from = 10, chain = [[8, "karaoke is just group therapy with a score"], [6, "mine had a smoke machine"], [10, "mine was the smoke machine"]], tags = ["#i am unwell", "#4 stars"]},
	{kind = "quote", who = 11, from = 1, text = "The second verse is where you find out who your friends are.", by = "somebody holding both microphones", tags = ["#wisdom", "#feedback"]},
	{kind = "audio", who = 0, from = 11, track = "Chorus (Everyone Version)", artist = "The Back Table", album = "Live, Unfortunately", plays = 48213, tags = ["#on repeat", "#i am in this one"]},
	{kind = "text", who = 7, title = "songs i have warmed up with in the car", text = ["all of them", "we are parked"], tags = ["#the car has heard things"]},
	{kind = "photo", who = 8, from = 9, source = "yowlbum", photo = "reeds", tags = ["#he is holding the note", "#he has been holding it since 2 pm"],
		chain = [[0, "local soloist does not require your backing track"], [9, "the breath support on this man"]]},
	{kind = "ask", who = 1, asker = "tiny-tenor-energy", question = "do you take requests", text = ["i take them very personally"], tags = ["#no but what is it"]},
	{kind = "photo", who = 6, from = 11, source = "moonbythemic", photo = "drops", over = ["it is raining", "in the bridge"], tags = ["#only in the bridge", "#the last chorus is sunny"]},
	{kind = "text", who = 10, from = 4, title = "Personal best", text = ["Got through the whole song without looking at the words.", "Different words, but still."], tags = ["#growth"]},
]
const LABELS := ["Text", "Photo", "Quote", "Link", "Chat", "Audio", "Video"]
