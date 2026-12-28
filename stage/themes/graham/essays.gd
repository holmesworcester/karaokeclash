extends Object
## Everything that is written on the pages. All of it was made up for this theme. *Bold*, _slanted_, {link}.

const NAME := "HOW TO SING"

## The column of buttons. Four are what such a page has. The others only look like it from the door.
const BUTTONS := ["Home", "Essays", "R&B", "Hooks", "High C", "Yelps", "Belt", "Lips", "Ham", "Remorse", "FAQs", "RAQs", "Throats", "SOS", "Brio", "Jitters", "Maracas"]

## What an essay about this song is called, one for each mic.
const ABOUT := ["How to Sing %s", "Why %s Is Hard", "%s, Slowly", "The Case for %s"]
const HEARD := "_(I first heard this from %s, who had practiced.)_"
const SONG := [
	{date = "December 2026", text = [
		"Open your mouth before the first word, not during it. This is most of what I know.",
		"The rest is on the screen. It turns from one color to another, and you should be somewhere near the place where it does. [1]"],
		notes = ["[1] I have tried being right instead."],
		thanks = "*Thanks* to the screen for its patience.",
		links = ["How to Stop", "Audience Translation"]},
	{date = "December 2026", text = [
		"It is hard because it sounds easy. Hiding that is what the person on the record was paid for.",
		"Start with the low part. The high part will come to you, and you will not be ready, but at least you will be warm. [1]"],
		notes = ["[1] Bring water."],
		thanks = "*Thanks* to the one who sang it before me for lowering the bar.",
		links = ["Why the Next One Is Harder", "Falsetto Translation"]},
	{date = "December 2026", text = [
		"I learned this song at half speed, and it took all summer. At half speed nearly everyone is good.",
		"Tonight it will be played at the usual speed. I was told an hour ago. [1]"],
		notes = ["[1] I have asked about it twice."],
		thanks = "*Thanks* to the machine for saying that it would see what it could do.",
		links = ["The Same Song, Later", "Slower Translation"]},
	{date = "December 2026", text = [
		"I have a list of reasons not to sing this song, and I will read it out if anyone asks.",
		"The case for it is shorter. It is about to happen anyway. [1]"],
		notes = ["[1] Most good decisions are made this way."],
		thanks = "*Thanks* to everyone who did not ask.",
		links = ["The Case Against", "Duet Translation"]},
]

const ESSAYS := [
	{title = "How to Hold a Note", date = "March 2026", text = [
		"The trick to holding a note is to start it. Most people spend their breath on deciding. By the time they have decided, the note belongs to someone else.",
		"I used to think long notes were for people with large lungs. Then I stood next to one of these people. She was not holding the note. She was just not putting it down. [1]",
		"So if you want to get good at this, pick a note that nobody else wants."],
		notes = ["[1] This is also how I came to own a kayak."],
		thanks = "*Thanks* to my dentist for reading me drafts of this while I could not answer.",
		links = ["Soprano Translation", "The Next Note"]},
	{title = "The Key of the Room", date = "July 2026", text = [
		"Every room has a key. Small tiled rooms are in B flat. I have checked four.",
		"This is why people sing so well in the shower. They are not better there. They are being agreed with by the walls. [1]",
		"Other rooms have no opinion, and you have to bring your own."],
		notes = ["[1] Frosted glass is less supportive."],
		thanks = "*Thanks* to the hotel for asking about the tuning fork.",
		links = ["Hallways", "Bath Translation"]},
	{title = "A Ballad Can Be Debugged", date = "October 2026", text = [
		"A fast song fails all at once. A ballad fails one word at a time, and between the words there is room to think about what went wrong.",
		"Engineers like this. They stand very still and fix the second line while they are singing the third. Everyone else calls it feeling. [1]",
		"It helps that nobody dances."],
		notes = ["[1] It is feeling. It is just not about the song."],
		thanks = "*Thanks* to Accounts for nodding through drafts of the slow part.",
		links = ["Known Issues", "Whispered Translation"]},
	{title = "Nobody Comes In on Five", date = "May 2026", text = [
		"Somebody says one, two, three, four, and then there is music. People think that the numbers are for the band. The band can count.",
		"The numbers are for you. They are there so that when you come in wrong, it is at least clear which of you was late. [1]",
		"I once came in on five. There is a lot of room there."],
		notes = ["[1] It was you."],
		thanks = "*Thanks* to four.",
		links = ["The Case for Three", "Waltz Translation"]},
	{title = "Loud Is Not a Key", date = "January 2026", text = [
		"There are two things you can be at a party, good and loud, and only one of them takes practice.",
		"Loud gets you through the first chorus. After that people begin to notice what you are being loud about. [1]",
		"If I could give one piece of advice, it would be to stand closer to the microphone. If I could give two, the other would be to stand further away."],
		notes = ["[1] This takes longer than you would think."],
		thanks = "*Thanks* to the police for coming to hear drafts of this.",
		links = ["Quiet Translation", "Loud Is Not a Plan"]},
	{title = "What the Bridge Is For", date = "August 2026", text = [
		"Nobody asks for the bridge. It is in the song the way a spare wheel is in a car. You learn where it is when something has happened.",
		"For years I hummed through it. Then someone showed me the words, and they were good. They were better than the chorus, which I had been shouting since college. [1]",
		"I have not told the chorus."],
		notes = ["[1] Shouting is a kind of research."],
		thanks = "*Thanks* to nobody in particular for clapping too early.",
		links = ["Tunnels", "Ferry Translation"]},
	{title = "Two People, One Microphone", date = "November 2026", text = [
		"A shared microphone is a negotiation about height. The tall one bends, the short one climbs, and for one chorus they meet where neither of them can breathe. [1]",
		"The friendships that last are the ones that bought a second microphone."],
		notes = ["[1] It looks like love from the front. From the side it looks like a leak."],
		thanks = "*Thanks* to both of them, separately.",
		links = ["Three People", "Stepladder Translation"]},
	{title = "Songs I Have Ruined for Myself", date = "June 2026", text = [
		"Take a song you love and learn where the singer breathes. There are fourteen breaths in mine. I can no longer hear anything else.",
		"I recommend doing this with a song you hate. You will learn just as much, and nothing will be lost. [1]"],
		notes = ["[1] I did, and now I love it. There were only nine."],
		thanks = "*Thanks* to everyone I told about the breaths. I am sorry.",
		links = ["Coughs, by Decade", "Snored Translation"]},
	{title = "Leaving the Stage", date = "February 2026", text = [
		"The end of a song is the part that everyone agrees on. It is worth getting right.",
		"Put the microphone down. Do not drop it. The people who drop it have never had to buy one. [1]",
		"Then walk. It does not matter where. What matters is that you look as if you chose it."],
		notes = ["[1] I have now bought three."],
		thanks = "*Thanks* to the curtain.",
		links = ["Coming Back for My Coat", "Encore Translation"]},
]

## The page that lists them, with some that nobody ever opens.
const LIST := {title = "Essays", lead = "Most of these were better in the car.", names = [
	"How to Hold a Note", "The Key of the Room", "A Ballad Can Be Debugged", "Nobody Comes In on Five", "Keys, and Where I Lost Them", "Loud Is Not a Key",
	"What the Bridge Is For", "Two People, One Microphone", "Humming as Research", "Songs I Have Ruined for Myself", "Leaving the Stage", "Why I Own Three Microphones"]}

## The essay that goes on while somebody sings: a sentence, and the note that takes it back.
const DRAFT := [
	["Learn the last line first. It is the one people take home.", "Some of them leave before it."],
	["Breathe where the comma is. That is what it is for.", "There are no commas in the chorus."],
	["You do not need a good voice. You need one that gets there in time.", "Mine took the stairs."],
	["Point at the crowd only if you know what happens next.", "I pointed. He thought I meant him."],
	["Everyone has one song that fits, and another that they keep trying on.", "I kept the receipt."],
	["If two people start at different times, the louder one was right.", "The one with the microphone agrees."],
	["You can whistle any part that you forgot.", "You cannot whistle a rap."],
	["An echo makes everyone better. This is why churches have them.", "My kitchen has a carpet."],
	["The machine does not judge you. It only remembers.", "It has asked about last week."],
	["A fast song forgives a mistake, because it has left by the time you notice.", "A slow one sits down next to it."],
	["Dancing while you sing is two jobs. Take the one that you are better at.", "I was let go from both."],
	["The word \"baby\" can replace any word of two syllables.", "Not in the national anthem."],
	["Never sing a song at the person it is about.", "Above all not at the wedding."],
	["The fade-out was invented by someone who did not know how to end.", "It does not work on the telephone."],
	["A wrong note is only wrong until you sing it again. Then it is a melody.", "Three times is an argument."],
	["Hold the microphone like an ice cream that you have paid for.", "Not in every respect."],
	["It is fine to sing in a language you do not speak. The song speaks it.", "So did the waiter."],
	["Look at the back wall. It has seen worse.", "It has been repainted since."],
	["Warm up with something small, such as your name.", "I went flat on the second half."],
	["The silence after a song is only people looking for their hands.", "One of them found a phone."],
	["A song is three minutes long so that anyone can survive it.", "There are exceptions, mostly from 1974."],
	["Wear shoes that you can keep time in.", "Somebody asked me to stop keeping it."],
]
