"""How well a lyric sheet fits a singer, by the word-timing model's own letter scores.

Whisper mishears sung words, so its transcript cannot say which published sheet is right. The timing model is
asked a narrower question: given these words, are they what is sung here? Two numbers answer it. `sure` is how
confident the model is of the sheet's words. `covered` is how much of the singing the sheet's words account for,
so a sheet that leaves out a verse does not win by being short.

How sure the model gets depends on the voice: a robot or a shouted rap scores low with every word right. So whether
the best sheet is right at all is measured against the same words in reverse order on the same recording."""
import numpy as np

FRAMES = 50        # letter scores per second
WHOLE = .4         # another song's words reach about .15, the right words start near .55
QUARTER = .1
SILENT = 5         # seconds without words before anyone would miss them
SUNG = 4           # of which this many hold singing


def sung_letters(emissions, vocab):
    """The frames in which the model clearly hears a letter."""
    letters = np.ones(emissions.shape[1], bool)
    letters[[vocab["<pad>"], vocab["|"]]] = False
    best = emissions.argmax(1)
    return letters[best] & (emissions[np.arange(len(best)), best] > np.log(.5))


def voice_fit(emissions, raw, vocab):
    """Judge one alignment. `raw` holds [start, end, confidence] per word, in seconds, line by line."""
    words = [word for line in raw for word in line]
    sung = sung_letters(emissions, vocab)
    inside = np.zeros(len(sung), bool)
    for start, end, _ in words:
        inside[max(0, int(start*FRAMES)-2):int(end*FRAMES)+3] = True
    sure = np.array([word[2] for word in words])
    return dict(words=len(words), sure=round(float(np.median(sure)), 4),
                quarters=[round(float(np.median(part)), 4) for part in np.array_split(sure, 4)],
                covered=round(float((sung & inside).sum() / max(1, sung.sum())), 4))


def score(fit):
    """One number for ranking sheets of the same recording."""
    return fit["sure"] * fit["covered"]


def backwards(rows):
    """The same words in reverse order, with as many on each line as before."""
    words = [word for _, line in rows for word in line][::-1]
    result = []
    for start, line in rows:
        result.append((start, words[:len(line)]))
        words = words[len(line):]
    return result


def gain(raw, baseline):
    """How much better the sheet fits than its own words backwards, as a mean log ratio, whole and by quarter."""
    sheet, reverse = (np.log(np.array([word[2] for line in lines for word in line]) + 1e-4) for lines in (raw, baseline))
    quarters = [round(float(a.mean() - b.mean()), 4)
                for a, b in zip(np.array_split(sheet, 4), np.array_split(reverse, 4))]
    return dict(gain=round(float(sheet.mean() - reverse.mean()), 4), quarterGains=quarters)


def left_out(emissions, spans, vocab):
    """Where somebody sings and the sheet has no words, as [startMs, endMs]. `spans` holds [startMs, endMs] per word.

    A second counts as sung if it holds at least 0.4 times as many clear letters as the sheet's own words do."""
    sung, seconds = sung_letters(emissions, vocab), len(emissions)/FRAMES
    timed = sorted((a/1000, b/1000) for line in spans for a, b in line)
    inside = np.zeros(len(sung), bool)
    for a, b in timed:
        inside[int(a*FRAMES):int(b*FRAMES)+1] = True
    usual = sung[inside].mean()
    result, end = [], 0
    for a, b in [*timed, (seconds, seconds)]:
        if a - end >= SILENT:
            passage = sung[int(end*FRAMES):int(a*FRAMES)]
            whole = passage[:len(passage)//FRAMES*FRAMES].reshape(-1, FRAMES).mean(1)
            if (whole >= .4*usual).sum() >= SUNG:
                result.append([round(end*1000), round(a*1000)])
        end = max(end, b)
    return result


def sung_here(fit):
    """Whether these words are sung on this recording, from start to finish."""
    return fit.get("gain", 0) >= WHOLE and min(fit["quarterGains"]) >= QUARTER
