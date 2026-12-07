"""Corroborate an edition's forced alignment with independent words on the same clock."""
from transcript_audit import compare, tokens


def corroboration(rows, observations):
    expected = sorted((a,b,t,"lead") for line,spans in rows for w,(a,b) in zip(line,spans) for t in tokens(w))
    if not expected:
        raise ValueError("The reference contains no timed words")
    start, end = expected[0][0], max(b for a,b,t,lane in expected)
    windows = []
    for i in range(4):
        a,b = start+(end-start)*i/4, start+(end-start)*(i+1)/4
        heard = [w for w in observations if a <= w[0] < b]
        matched = compare(expected, heard)["matched"]
        windows.append(dict(heard=len(heard), matched=matched))
    if any(w["heard"] < 6 or w["matched"]/w["heard"] < .55 for w in windows):
        raise ValueError(f"Independent vocal words do not corroborate all four quarters: {windows}")
    return dict(startMs=start, endMs=end, windows=windows)


def apply_clock(original, aligned, start, end):
    """Keep outside vocal cues and their recording times when the sheet covers only part of the track."""
    def outside(before):
        result = []
        for words,spans in original:
            kept = [(w, [a,min(b,start)] if before else [max(a,end),b])
                    for w,(a,b) in zip(words,spans) if (a < start if before else b > end)]
            if kept:
                result.append([[w for w,_ in kept],[span for _,span in kept]])
        return result
    return outside(True) + aligned + outside(False)
