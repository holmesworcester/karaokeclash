"""Check whether consecutive four-beat bars share boundaries on both recording grids."""
from bisect import bisect_left


def matching_runs(reference, grid, tolerance=.07):
    runs = []
    predicted = grid["downbeats"]
    for i, count in enumerate(grid["beatsPerBar"]):
        start, end = predicted[i:i + 2]
        j = bisect_left(reference, start - tolerance)
        if (count != 4 or j + 1 >= len(reference) or abs(reference[j] - start) > tolerance
                or abs(reference[j + 1] - end) > tolerance):
            continue
        if runs and runs[-1]["endIndex"] == i:
            runs[-1].update(endIndex=i + 1, end=end)
        else:
            runs.append(dict(firstIndex=i, endIndex=i + 1, start=start, end=end))
    return runs
