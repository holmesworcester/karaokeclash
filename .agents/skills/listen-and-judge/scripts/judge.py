#!/usr/bin/env python3
"""Every listener at once: the ear model, the published roughness standard, a speech recogniser for the words, and the learned sound models.

    judge.py REFERENCE ATTEMPT [ATTEMPT ...] [--start S --end S] [--words "what should be sung"] [--picture OUT.png] [--json OUT.json]

Listeners that aren't installed are named and skipped, never guessed. Where they live: KARAOKE_LISTENING (default /mnt/storage/holmes-karaoke/private/listening)
for models.py, env/ and standard/; KARAOKE_WHISPER_CLI and KARAOKE_WHISPER_MODEL for the recogniser (default: what scripts/install-transcript-model builds)."""
import argparse, concurrent.futures as cf, difflib, json, os, pathlib, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, scipy.signal as ss
from scipy.io import wavfile
import ear
HERE = pathlib.Path(__file__).resolve().parent; REPO = HERE.parents[3]; HOME = pathlib.Path(os.environ.get("KARAOKE_LISTENING", "/mnt/storage/holmes-karaoke/private/listening"))
def first(*p): return next((str(q) for q in p if q and pathlib.Path(q).exists()), None)
WHISPER = first(os.environ.get("KARAOKE_WHISPER_CLI"), REPO/"build/transcript-audit/whisper-cli", "/mnt/storage/holmes-wt/karaokeclash/build/transcript-audit/whisper-cli")
VOICE = first(os.environ.get("KARAOKE_WHISPER_MODEL"), *sorted((REPO/"build/transcript-audit").glob("ggml-*.bin")), *sorted(pathlib.Path("/mnt/storage/holmes-wt/karaokeclash/build/transcript-audit").glob("ggml-*.bin")))
plain = lambda t: re.sub(r"[^a-z' ]", " ", t.lower().replace("’", "'")).split()
def words(paths, wanted, tmp):
    """The share of the wanted words heard in each clip, over three hearings with a little different room noise: one lucky or unlucky reading proves nothing."""
    files = []
    for i, path in enumerate(paths):
        x = ear.load(path).mean(1); x = x/ear.rms(x)*.1
        for j, n in enumerate((0., .004, .01)): y = np.r_[np.zeros(9600), x, np.zeros(19200)]+np.random.default_rng(j).standard_normal(len(x)+28800)*n; f = f"{tmp}/w{i}-{j}.wav"; wavfile.write(f, 16000, (np.clip(ss.resample_poly(y, 1, 3), -1, 1)*32767).astype("i2")); files.append(f)
    with cf.ThreadPoolExecutor(3) as T: list(T.map(lambda part: subprocess.run([WHISPER, "-m", VOICE, "-t", "5", "-l", "en", "-nt", "-np", "-otxt", *part], capture_output=True), [q for q in (files[k::3] for k in range(3)) if q]))        # cutting its listening window short is quicker but misreads clean singing
    out = []; a = plain(wanted)
    for i in range(len(paths)):
        t = [" ".join(q.read_text().split()) if (q := pathlib.Path(f"{tmp}/w{i}-{j}.wav.txt")).exists() else "" for j in range(3)]; got = [sum(m.size for m in difflib.SequenceMatcher(None, a, plain(q), False).get_matching_blocks())/max(1, len(a)) for q in t]; out.append((round(100*float(np.mean(got))), t[0]))
    return out
STANDARD = """
import sys,numpy as np
from scipy.io import wavfile
from sottek_hearing_model.shm_roughness_ecma import shm_roughness_ecma as R
sr,x=wavfile.read(sys.argv[1]); r=R(x.astype('f8'),sr,wait_bar=False,out_plot=False,binaural=True,parallel_cores=1); t=np.asarray(r['roughness_t']); t=t[:,-1] if t.ndim>1 else t; print('ROUGH',float(np.atleast_1d(r['roughness90pc'])[-1]),float(np.median(t)))
"""
def standard(path):
    out = subprocess.run([str(HOME/"standard/bin/python"), "-W", "ignore", "-c", STANDARD, path], capture_output=True, text=True, env={**os.environ, "MPLBACKEND": "Agg", "OMP_NUM_THREADS": "1"}); l = [q.split() for q in out.stdout.splitlines() if q.startswith("ROUGH")]; return [round(float(v), 2) for v in l[0][1:]] if l else None
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("reference"); p.add_argument("attempts", nargs="+"); p.add_argument("--start", type=float); p.add_argument("--end", type=float); p.add_argument("--words"); p.add_argument("--picture"); p.add_argument("--json"); q = p.parse_args(); os.nice(5); skipped = []
    ref = ear.load(q.reference, q.start, q.end)
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp, cf.ThreadPoolExecutor(4) as T:
        clips = [("reference", ref)]+[(pathlib.Path(a).name, ear.line_up(ref, ear.load(a, q.start, q.end))[0]) for a in q.attempts]; files = []
        for i, (n, y) in enumerate(clips): f = f"{tmp}/{i:02d}.wav"; wavfile.write(f, ear.SR, (y/ear.loudness(y)*.08).astype("f4")); files.append(f)
        ears = list(T.map(lambda c: ear.hear(c[1]), clips)); rows = [dict(name=n) for n, _ in clips]
        for r, h in zip(rows[1:], ears[1:]): r["ear"], r["where"] = ear.compare(h, ears[0], True); r["worst"] = [f"{k} ({s:.1f} steps)" for s, k in ear.worst(r["ear"])[:3]]
        jobs = {}
        if (HOME/"standard/bin/python").exists(): jobs["roughness"] = [T.submit(standard, f) for f in files]
        else: skipped.append("roughness standard")
        if q.words and WHISPER and VOICE: jobs["words"] = T.submit(words, files, q.words, tmp)
        elif q.words: skipped.append("speech recogniser")
        if (HOME/"models.py").exists(): jobs["models"] = T.submit(lambda: subprocess.run([str(HOME/"env/bin/python"), str(HOME/"models.py"), *files], capture_output=True, text=True))
        else: skipped.append("learned models")
        for r, j in zip(rows, jobs.get("roughness", [])): r["roughness"] = j.result()
        if "words" in jobs:
            for r, w in zip(rows, jobs["words"].result()): r["words"] = w
        if "models" in jobs:
            out = jobs["models"].result(); got = [json.loads(l) for l in out.stdout.splitlines() if l.startswith("{")]
            for r, g in zip(rows[1:], got): r["models"] = {k: v for k, v in g.items() if k != "file"}
            if len(got) != len(rows)-1: skipped.append("learned models (failed: "+(out.stderr.strip().splitlines() or ["no reason given"])[-1][:120]+")")
    r0 = rows[0]; print("reference"+(f"  roughness {r0['roughness'][0]} at its roughest, {r0['roughness'][1]} typically" if r0.get("roughness") else "")+(f"  words {r0['words'][0]}%  \"{r0['words'][1]}\"" if r0.get("words") else ""))
    for r in rows[1:]:
        print(f"\n{r['name']}\n  ear        "+"  ".join(f"{k} {v:+.1f}" for k, v in r["ear"].items())+"\n  biggest    "+", ".join(r["worst"]))
        for k in ("holes", "spikes", "clicks"):
            if r["where"][k]: print(f"             {k} at {r['where'][k][:8]}")
        if r.get("roughness"): print(f"  roughness  {r['roughness'][0]} at its roughest, {r['roughness'][1]} typically")
        if r.get("words"): print(f"  words      {r['words'][0]}%  \"{r['words'][1]}\"")
        if r.get("models"): print("  models     "+"  ".join(f"{k} {v:.3g}" if isinstance(v, (int, float)) else f"{k} -" for k, v in r["models"].items()))
    if skipped: print("\nnot heard from:", "; ".join(skipped))
    if q.picture: ear.picture(clips, q.picture); print("picture:", q.picture)
    if q.json: pathlib.Path(q.json).write_text(json.dumps(rows, indent=1))
if __name__ == "__main__": main()
