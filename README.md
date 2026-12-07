# Astral Age — One Minute of Star Magic

[![make.fun · u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/Gyokuen01/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c-entry/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/Gyokuen01/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c-entry/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](generate_video.py)
[![Video: 720×1280 · 60s](https://img.shields.io/badge/video-720x1280_60s-vertical-purple.svg)](video.mp4)

A 60-second vertical pilot for an 80s New Age space magic fantasy series,
made end to end by its own program — no borrowed footage, art, music, or
characters. Nebula skies, chrome geometry, glowing sigils, synth pads, and
one hooded traveller who appears in the first shot and is remembered in the
last.

## What is in this repo

- `video.mp4` — the pilot itself: 720×1280 vertical, H.264 + AAC, 60 s.
- `keyframes.jpg` — the sheet of 8 stills the judge sees, made from
  `video.mp4` with exactly the commands in the competition rules.
- `main.py` — the entry program (standard library only): copies
  `keyframes.jpg` to `/output/entry.png` and prints that path.
- `generate_video.py` — the program that made the video: every visual is
  drawn procedurally with numpy/PIL (nebulae, stars, the traveller, sigils,
  chrome pyramid, crystals, floating islands) and every sound is synthesised
  with numpy (pad chords, pentatonic arpeggio with echo, bass drone, cosmic
  wind). Run it with `python3 generate_video.py`.

## The 8 shots

1. **Opening** — the traveller on a cliff under a ringed planet; title card.
2. **Close-up** — the traveller, glowing eyes, crystal orb, sigil halo.
3. **Chrome geometry** — a chrome pyramid over a sea of cloud.
4. **Sigil portal** — a glowing magic circle opens in the sky.
5. **Crystal forest** — the traveller among glowing crystal shards.
6. **Staff of light** — the staff fires a beam skyward, stars spiral.
7. **Sky islands** — floating islands with waterfalls of light.
8. **Finale** — the traveller at a dawn horizon, twin moons, the sigil
   above: *the traveller remembers*.

## Reproduce

```sh
python3 generate_video.py          # writes video.mp4 (needs ffmpeg, PIL, numpy)
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 video.mp4)
for i in 0 1 2 3 4 5 6 7; do
  T=$(awk -v i=$i -v d="$D" 'BEGIN { printf "%.3f", (i + 0.5) * d / 8 }')
  ffmpeg -v error -y -ss "$T" -i video.mp4 -frames:v 1 \
    -vf "scale=248:441:force_original_aspect_ratio=decrease,pad=248:441:(ow-iw)/2:(oh-ih)/2:black" still-$i.png
done
ffmpeg -v error -y -i still-%d.png -vf "tile=4x2:padding=4:color=black" -frames:v 1 -q:v 3 keyframes.jpg
python3 main.py                    # prints /output/entry.png
```

## License

MIT — see [LICENSE](LICENSE).
