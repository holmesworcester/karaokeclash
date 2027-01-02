extends Object
## Everything that is written on the site. All of it was made up for this theme.

const SITE := "kjslist"
const NO_SONG := "open mic night"
const DATES := ["Sat Jun 02", "Fri Jun 01"]
const FIRST_DAY := 27                 ## The calendar starts on Sunday, May 27,
const MAY := 31
const TODAY := 6                      ## and this many days later it is tonight.

const SIDE := ["help pages", "login", "factsheet", "avoid feedback", "capes + your safety", "best-ofs", "day job boards", "t-shirts", "neighbor neutrality", "system status: loud", "terms of use", "privacy: it's a stage", "about us"]

## The columns of the front page, each from top to bottom: [head, cells across, links].
const COLUMNS := [
	[["community", 2, ["activities", "artists", "duets", "events", "groups", "lost keys", "musicians", "pets", "rideshare", "volunteers"]],
		["personals", 1, ["strictly platonic", "alto seeking tenor", "mic seeking stand", "misc ballads", "missed connections", "missed cues", "rants and raves"]],
		["resumes", 1, []]],
	[["for sale", 2, ["barter", "boas+wigs", "cables", "capes", "cds+vhs", "fog", "free", "furniture", "general", "music instr", "sequins", "tickets", "tools", "wanted"]],
		["services", 1, ["apologies", "clapping, 2 and 4", "key changes", "lessons", "tambourine removal", "therapeutic"]]],
	[["gigs", 2, ["creative", "crew", "crowd", "event", "labor", "talent"]],
		["forums", 2, ["a cappella", "arts", "bridges", "capes", "cowbell", "encore", "falsetto", "film", "haiku", "jokes", "la la la", "manners", "over 50", "psych", "shower", "yodel"]]],
	[["housing", 1, ["green rooms", "parking / encore", "rooms with reverb", "sublets / low parts", "stage left", "stage right"]],
		["jobs", 1, ["admin / encore", "art / media / drama", "counting to four", "hype / mgmt", "security / door", "tv / film / video", "[ETC]", "[ part-time ]"]]],
]

## Where a line that is sung was posted from. Whatever stands in ( ) on this site is a neighborhood of San Francisco, and nothing else is.
const PLACES := ["mission district", "outer sunset", "north beach", "noe valley", "tenderloin", "bernal heights", "inner richmond", "dogpatch", "hayes valley", "SOMA / south beach", "glen park", "lower haight", "excelsior", "russian hill", "castro / upper market", "potrero hill", "cole valley", "bayview", "nob hill", "west portal"]

## What the seller adds to the price, from this much on.
const TERMS := [[1000000, "i know what i have"], [100000, "serious offers only"], [10000, "no lowballers"], [1000, "firm"], [50, "obo"], [0, ""]]

## Who writes when a word lands.
const REPLIES := ["is this still available?", "i have a truck", "can pick up tonight", "cash in hand", "please hold for me", "will trade for jet ski", "does it come with the cape?", "my sister wants one too",
	"is this the original note?", "where can i hear more", "ok what about two of them", "i'll take it", "can you ship to ohio", "is it always this loud?", "sent you a second email", "do you do weddings"]

const MENU := ["avoiding feedback", "personal safety", "capes"]
const FLAGS := ["wrong key", "prohibited", "encore/overpost", "best of kjslist"]
const RULE := "it's NOT ok to contact this poster with song requests"

## Each {name, title, search, posts}. `name` is its link on the front page. A post is [title, price, place, whether it has a picture, what it says].
const SECTIONS := [
	{name = "missed connections", title = "missed connections", search = "harmony", posts = [
		["You sang the harmony from booth 6", "", "mission district", false, ["Saturday, around 11. I was on stage, losing a chorus. A voice came out of booth 6 and found it for me.", "When the lights came up there was only a basket of fries.", "If this was you, tell me which line it was so I know it's you. I still have some of the fries."]],
		["We both reached for the tambourine", "", "haight ashbury", false, ["You said \"go ahead.\" I said \"no, you.\" Then the song was over.", "I think about this on 2 and 4."]],
		["To the person who knew the second verse", "", "noe valley", false, ["Nobody knows the second verse. You weren't even looking at the screen.", "I'm not asking for a date. I just want to know how you live."]],
		["You ran the fog machine, I was in the fog", "", "outer sunset", false, ["I never saw your face. I never saw anyone's.", "You said sorry four times and I could tell you meant three of them.", "Still in here. Bring a coat."]],
		["You held that note, I held your coat", "", "twin peaks", true, ["It was a long note. I have the coat. It is a nice coat.", "No rush."]],
		["You looked right at me, or at the lyrics", "", "castro / upper market", false, ["The screen is directly above my table, so I can't be sure.", "If it was me: hi.", "If it was the lyrics: also fair."]],
	]},
	{name = "free", title = "free stuff", search = "cable", posts = [
		["CURB ALERT: one chorus, slightly used", "", "inner richmond", true, ["Still works. Goes around and around. We have simply had it since Thursday.", "First come, first served. Please do not knock, we just got it to stop."]],
		["FREE tambourine, you must catch it", "", "lower haight", false, ["It has not stopped since New Year's. Bring gloves and a box with a lid."]],
		["40 ft of cable, one end", "", "SOMA / south beach", true, ["I have looked for the other end. It goes into the wall, and the wall goes into the building.", "You haul."]],
		["Piano, you move it", "", "telegraph hill", true, ["Free to a good home. It is on the fourth floor. It was there before the third.", "Piano is in tune. Stairs are not."]],
		["Advice from a retired bass player", "", "western addition", false, ["Play fewer notes.", "That's it. Pick up only."]],
		["Fog, u bag it", "", "outer richmond", true, ["We left the machine on over the weekend. Good thick fog from a smoke-free home.", "Bring your own bags. We can't find ours. We can't find the door."]],
	]},
	{name = "music instr", title = "musical instruments", search = "kazoo", posts = [
		["Drum kit, neighbor must sell", "$1", "glen park", true, ["I am the neighbor."]],
		["Microphone, sung into once", "$40", "pacific heights", true, ["Bought for a wedding. Got through most of one song.", "Some glitter. Will not separate from the glitter."]],
		["Disco ball, has seen everything", "$75", "castro / upper market", true, ["Works. Turns. Won't talk about it."]],
		["Pitch pedal, slightly flat", "$30", "marina / cow hollow", true, ["Priced to move. So is the pitch."]],
		["Kazoo, concert grand", "$9", "hayes valley", false, ["Full size, 4 inches. Plays every note you can hum and one that you can't.", "Serious inquiries only. I can tell on the phone."]],
		["Mic stand. Tall. Good listener", "$25", "bernal heights", true, ["Has held up better performers than me and never said a word.", "Leans a little when the ballads start."]],
	]},
	{name = "talent", title = "talent gigs", search = "cape", posts = [
		["Need somebody to clap on 2 and 4", "", "excelsior", false, ["You must be able to count to 4. You must be able to let 1 and 3 go.", "Our last person was a 1 and 3 person. We are still friends.", "Compensation: drink tickets, 2 or 4"]],
		["Hype person, mon-fri 9 to 5", "", "financial district", false, ["Office setting. You stand next to me in meetings and repeat my last word.", "Word.", "Compensation: yeah"]],
		["Cape person, one night only", "", "tenderloin", false, ["During the last song I fall to my knees. You bring the cape. I throw it off. You bring it again.", "Compensation: per cape"]],
		["Backup singer for my backup singer", "", "potrero hill", false, ["She gets nervous. You would stand behind her.", "Also hiring somebody to stand behind you."]],
		["Crowd wanted, approx. 12", "", "cole valley", false, ["Must bring own lighters. Swaying a plus.", "Please know at least one \"whoa.\"", "Compensation: soup"]],
		["Somebody to say ONE MORE TIME", "", "dogpatch", false, ["I can't say it myself. It has to come from the back.", "Compensation: one more time"]],
	]},
	{name = "rants and raves", title = "rants and raves", search = "encore", posts = [
		["RAVE: the guy who sang the guitar solo", "", "bayview", false, ["There is a three minute guitar solo in that song. You did all of it with your mouth.", "Nobody asked you to stop. Nobody wanted to."]],
		["RAVE: whoever picked the 8 minute song", "", "north beach", false, ["Thank you. I got dinner, a haircut and a very good parking space.", "I was back for the gong."]],
		["re: re: re: WHO HAS THE GOOD MIC", "", "japantown", false, ["It is whichever one you are holding. It has always been whichever one you are holding."]],
		["RAVE: the key change", "", "russian hill", false, ["You all went up together. I have lived here nine years and never saw this town agree on anything."]],
		["To the upstairs neighbor: that was lovely", "", "nob hill", false, ["I had the broom in my hand. I used it to keep time."]],
	]},
	{name = "duets", title = "duet partners", search = "high part", posts = [
		["I do the low part, you do the rest", "", "visitacion valley", false, ["I have one note and I am very good at it.", "Looking for somebody with the others."]],
		["Need partner who points at me", "", "west portal", false, ["I sing. You sing. Then we point at each other.", "You must own a jacket. I have a fan."]],
		["Two altos seek anybody else", "", "inner sunset", false, ["We sound wonderful and exactly the same."]],
		["Whoever did the other half of that duet", "", "chinatown", false, ["I thought I was alone up there. You were across the room and had no mic.", "Same time next week?"]],
		["Key: yours. Song: yours. Mic: mine", "", "portola", false, ["I am flexible about everything except the mic."]],
	]},
]
