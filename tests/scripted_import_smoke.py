"""Exercise an actual new Add Song request against the provisioned recording and local CPU models."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    repo = Path(__file__).resolve().parents[1]
    data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
    source = data / "private/linux-four/sources/studio-firework"
    recording = Path(os.environ.get("KARAOKE_TEST_RECORDING", source / "master.webm"))
    lrc = Path(os.environ.get("KARAOKE_TEST_LRC", source / "reference.lrc"))
    evidence = repo / "build/evidence/scripted-import"
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp)
        clip = job / "Audio.flac"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", recording, "-t", "38", clip], check=True)
        rows = []
        for line in lrc.read_text().splitlines():
            stamp = re.match(r"^\[(\d+):([\d.]+)\]", line)
            if stamp and int(stamp[1])*60+float(stamp[2]) < 36:
                rows.append(line)
        clip.with_suffix(".lrc").write_text("[ti:Import test]\n[ar:Test edition]\n[la:en]\n[Verse 1]\n" + "\n".join(rows))
        imports = job / "songs"
        env = dict(os.environ, KARAOKE_IMPORTS=str(imports), KARAOKE_CODEX=str(job/"no-cloud"))
        with (evidence/"worker.log").open("w") as log:
            subprocess.run([repo/"scripts/karaoke-playground-4", "--add-song", clip, "--bars", "4"],
                           env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        manifest, = imports.glob("*/song.json")
        data = json.loads(manifest.read_text())
        full, = data["cuts"]
        assert data["keySource"] == "detected" and data["key"] == data["keyDetection"]["key"]
        assert data["keyDetection"]["sections"][0]["startMs"] == 0
        assert data["loopScheme"] == "song-sections-v1"
        assert data["importRequest"]["mode"] == "scripted"
        extraction = full["extraction"]
        assert extraction["plan"] == data["importRequest"]["plan"] == "dettato-stem-vocals-v1"
        assert all((manifest.parent / c["audio"] / "all-parts.mid").is_file() for c in data["cuts"])
        patterns = json.loads((manifest.parent / extraction["patternReport"]).read_text())
        assert patterns["bars"] == full["downbeats"] == extraction["detectedGrid"]["downbeats"]
        assert {a["id"] for a in patterns["arrangements"]} == {"rawMidi", "arrangementMidi", "parts"}
        audit = json.loads((manifest.parent / full["transcriptAudit"]).read_text())
        assert any(r["matched"] > 10 for r in audit["sources"])
        assert audit["publishedLyrics"]["source"] == "edition LRC"
        assert audit["publishedLyrics"]["matchedWords"] > 10
        assert any(r["kind"] == "verse" for r in full["lyricRegions"])
        assert full["rows"]["lead"] and full["lyricRegions"] and "lyricPatterns" in full
        # The recorded singer is heard under most of the sung words.
        cents = full["leadPitch"]["cents"]
        sung = [c is not None for _, spans in full["rows"]["lead"] for a, b in spans for c in cents[a // 10:b // 10]]
        assert abs(len(cents) / 100 - full["end"]) < .1 and sum(sung) > .6 * len(sung), sum(sung) / len(sung)
        output = dict(plan=extraction["plan"], bars=len(full["downbeats"])-1,
                      partCount=len(extraction["parts"]), matchedWords=audit["sources"][0]["matched"],
                      sungWordsWithPitch=round(sum(sung) / len(sung), 2))
        (evidence/"summary.json").write_text(json.dumps(output, indent=2))
        print(output)


if __name__ == "__main__":
    main()
