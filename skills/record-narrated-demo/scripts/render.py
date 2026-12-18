"""Add English stock narration to a silent take. Times are seconds from frame zero."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import soundfile as sf
from kokoro_onnx import Kokoro


def stamp(seconds):
    minutes, ms = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02},{ms % 1000:03}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--captions", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or args.output.suffix.lower() != ".mp4":
        parser.error("Choose an unused .mp4 output path")
    plan = json.loads(args.plan.read_text())
    cues = plan.get("cues")
    if not isinstance(cues, list) or not cues:
        parser.error("Expected a non-empty cues array")
    duration = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=duration", "-of", "csv=p=0", args.take]))
    cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "record-narrated-demo"
    engine = Kokoro(str(cache / "kokoro-v1.0.onnx"), str(cache / "voices-v1.0.bin"))
    voice = plan.get("voice", "bm_lewis")
    if voice not in engine.get_voices() or not voice.startswith(("af_", "am_", "bf_", "bm_")):
        parser.error("Choose an English stock voice listed by setup.sh")
    lang = "en-gb" if voice.startswith("b") else "en-us"
    with tempfile.TemporaryDirectory() as work:
        subtitles = []
        rate = 24000
        with sf.SoundFile(Path(work) / "speech.wav", "w", rate, 1) as track:
            for i, cue in enumerate(cues, 1):
                start, text = cue["start"], cue["text"]
                if not isinstance(start, (int, float)) or not math.isfinite(start) or start < 0:
                    parser.error(f"Cue {i} needs a nonnegative start time")
                if not isinstance(text, str) or not text.strip():
                    parser.error(f"Cue {i} needs narration text")
                text = " ".join(text.split())
                if round(start * rate) < track.tell():
                    parser.error(f"Cue {i} overlaps speech. Start at or after {track.tell()/rate:.3f}s")
                audio, sr = engine.create(text, voice=voice, lang=lang, speed=1.0)
                if sr != rate or not len(audio):
                    parser.error(f"Unexpected audio for cue {i}")
                track.seek(round(start * rate))
                track.write(audio)
                end = track.tell() / rate
                print(f"Cue {i}: {start:.2f}–{end:.2f}s")
                if end > duration:
                    parser.error(f"Cue {i} exceeds the {duration:.2f}s recording")
                subtitles.append(f"{i}\n{stamp(start)} --> {stamp(end)}\n{text}\n\n")
        (Path(work) / "speech.srt").write_text("".join(subtitles))
        video = ["-c:v", "copy"]
        if args.captions:
            video = ["-vf", "subtitles=speech.srt", "-c:v", "libx264",
                     "-crf", "18", "-pix_fmt", "yuv420p"]
        subprocess.run(["ffmpeg", "-nostdin", "-n", "-loglevel", "error",
                        "-i", args.take.resolve(), "-i", "speech.wav",
                        "-map", "0:v:0", "-map", "1:a:0", *video,
                        "-af", "apad", "-shortest", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", args.output.resolve()], cwd=work, check=True)


if __name__ == "__main__":
    main()
