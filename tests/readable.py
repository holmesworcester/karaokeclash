"""What a singer has to get from the screen, checked against what the stage wrote down in each frame
(stage/tests/witness.gd). The words are there in time, they stay where they are, nothing covers or touches
them, the dots of the count stand apart, and the light reaches each word exactly when it is sung."""
import json

NOTICE = 2.     # Seconds before its first word that a line has to be readable.
READABLE = .55  # How solid that is.
DOT = .185      # From the middle of a dot to its rim, of the font size.


def notes(path):
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def problems(path, seconds, notice=NOTICE):
    """Everything wrong with a performance, in words. `seconds` is the length of a bar."""
    said, up, begins, spots, before_it, after = [], {}, {}, {}, {}, {}
    frames = [frame for frame in notes(path) if frame["rate"] > 0]
    if not frames:
        return ["Nothing played"], 0
    began = frames[0]["bar"]
    painted = {}
    for frame in frames:
        bar = frame["bar"]
        if frame["above"]:
            said.append(f"Something is painted over the words, on layers {frame['above']}")
        # Lines of one window never touch.
        solid = sorted((line["lane"], min(w[2] for w in line["words"]), max(w[2] for w in line["words"]) + line["tall"], line["words"][0][0])
                       for line in frame["lines"] if line["alpha"] >= .3)
        for (lane, _, low, first), (other, top, _, second) in zip(solid, solid[1:]):
            if lane == other and low > top + 2:
                said.append(f"{bar:.2f}: the lines at {first:.2f} and {second:.2f} touch on mic {lane}")
        for line in frame["lines"]:
            bar = line["bar"]
            key, lane = (line["lane"], line["id"]), str(line["lane"])
            # The words move with their window, and when the commercial opens or closes.
            if painted.setdefault(lane, (line["by"], line["rect"])) != (line["by"], line["rect"]):
                painted[lane] = line["by"], line["rect"]
                spots = {k: v for k, v in spots.items() if k[0] != line["lane"]}
            words, first = line["words"], line["words"][0][0]
            if line["alpha"] >= READABLE:
                up.setdefault(key, bar)
                begins[key] = first
            if line["alpha"] < .3:
                continue
            where = [(x, y) for _, x, y, *_ in words]
            old = spots.setdefault(key, where)
            if max(abs(a - b) for p, q in zip(old, where) for a, b in zip(p, q)) > 1:
                said.append(f"{bar:.2f}: the line at {first:.2f} moved on mic {lane}")
                spots[key] = where
            size, before = line["px"], {}
            for time, at, row in line.get("dots", []):
                word = min(((left, start) for start, left, _, _, on in words if on == row and start > time), default=None)
                if word and word[0] - at < (DOT + .1) * size:
                    said.append(f"A dot of the count crowds the word at {word[1]:.2f} on mic {lane}")
                if at - before.get(row, -1e9) < 2 * DOT * size:
                    said.append(f"Two dots of the count touch before {first:.2f} on mic {lane}")
                before[row] = at
            x, y, w, h = line["rect"]
            for start, left, top, wide, row in words:
                if left < x - 1 or left + wide > x + w + 1 or top < y - 1 or top + line["tall"] > y + h + 1:
                    said.append(f"{bar:.2f}: the word at {start:.2f} is outside the window of mic {lane}")
                # The light crosses the edge of a word between the last frame before it and the first one in it.
                ahead = (line["light"][row] - left) / line["px"]
                if bar < start - 1e-4:
                    before_it[key, start] = bar, ahead
                elif bar > start + 1e-4:
                    after.setdefault((key, start), (bar, ahead))
    last = frames[-1]["bar"]
    for (key, start), (bar, ahead) in after.items():
        was, behind = before_it.get((key, start), (-1e9, 0))
        if bar - was < .05 and not (behind < .06 and ahead > -.06):
            said.append(f"The light passes the word at {start:.2f} at the wrong time ({behind:+.2f}, {ahead:+.2f} letters)")
    for key, bar in up.items():
        first = begins[key]
        if began + .2 < first < last and (first - bar) * seconds < min(notice, (first - began) * seconds - .7):
            said.append(f"The line at {first:.2f} on mic {key[0]} was up only {(first - bar) * seconds:.1f} s before it")
    return sorted(set(said)), len(up)
