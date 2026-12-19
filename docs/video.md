# Video generation

`python -m viral_scout video <profile> ...` turns a recording and a script into a finished vertical video for one business. It also clones the owner's voice, renders animated films with HyperFrames and makes stills. Every brand value (name, colors, fonts, logo, caption spelling, voice, folders) comes from the profile. The `/studio-video` skill drives it: script, edit, film, week plan, review, repurpose and the compliance step.

It is the generic version of the `tools/video` scripts a project repo used to carry (moving one over: [below](#moving-a-repo-from-its-own-toolsvideo)). The method behind it is the vault playbook `shared/playbooks/05 Marketing/video-generation.md`.

## What it does

```
recording (voice .wav/.m4a/.mp3, or a phone video) + script (.md)
  → WhisperX word timings (GPU large-v3, CPU small fallback)
  → rough cut: the best take of every script line; flubs, retakes and "uh" dropped (the last good take wins)
  → pauses tightened by word timings (> 0.30 s → 0.12 s), so captions stay frame-exact
  → caption words fixed against the script (spelling, case), then the profile's vocabulary; numbers kept as digits
  → word-highlight captions (accent color, 1-3 words per screen, above the bottom 20%)
  → audio: high-pass, FFT denoise, gentle compression, loudnorm -14 LUFS, limiter
  → picture: camera mode = your footage cropped 9:16; voice mode = brand cards with a slow push-in (+ B-roll)
  → <slug>.mp4 (1080×1920, 30 fps, H.264 + AAC 48 kHz), <slug>.srt, cover.png, edit.json, report.md
```

Then `python -m viral_scout check <profile> <slug>.mp4` runs the pre-publish check on the master.

Modes, as the playbook names them:

| Mode | What it is | Command |
|---|---|---|
| REAL | the owner on camera | `cut` / `make` with a video file (camera mode) |
| VOICE+CARDS | voice + animated brand cards ([motion cards](#motion-cards)), plus hand-made motion clips for the key moments | `cut` / `make` with an audio file (voice mode) |
| FILM | an animated HyperFrames film, the voice is the clock | `film words`, `film check`, `film render` |
| TWIN | a paid avatar service | not run by this tool |

`video.modes` in the profile lists the modes a business allows. The tool refuses the others.

## Install

Research-only users need none of this. Everything below is optional and lives outside the main install.

| Part | For | Install |
|---|---|---|
| FFmpeg with libass | everything | `choco install ffmpeg` (Windows), on PATH |
| `.venv-video` (Python 3.11, WhisperX, CUDA torch 2.8) | `cut`, `make`, `transcribe`, `film words` | `pwsh scripts/setup-video.ps1` |
| `viral_scout/video/node` (Playwright, HyperFrames, Chromium) | cards, voice-mode `render`, `film check/render` | `pwsh scripts/setup-video.ps1 -Node` (Node.js 22+) |
| `.venv-voice` (Python 3.11, Chatterbox, CUDA torch 2.6) | `voice` | `pwsh scripts/setup-video.ps1 -Voice` |
| Pillow | `still` | `pip install pillow` in the Python that runs viral_scout |

`-All` does the three, `-Check` prints the plan and installs nothing, `-Cpu` skips the CUDA builds. The first transcription downloads the Whisper model (about 3 GB for large-v3).

WhisperX and Chatterbox need separate envs: Chatterbox pins torch 2.6 and numpy 1.26, WhisperX needs torch 2.8 and numpy 2. The main CLI calls them through a subprocess, so it keeps running on any Python 3.10+.

Already have the tools elsewhere? Point at them instead of installing again:

```
VIRAL_SCOUT_VIDEO_PY=D:/repo/<your-site>/tools/video/.venv/Scripts/python.exe
VIRAL_SCOUT_VOICE_PY=D:/repo/<your-site>/tools/video/.venv-clone/Scripts/python.exe
VIRAL_SCOUT_VIDEO_NODE_MODULES=D:/repo/<your-site>/tools/video/node_modules
```

These can go in `.env`. While they point at a business's install, that install is what every video command and the film job run on: don't delete or move those folders (the venvs, `node_modules`, fonts, films) until `setup-video.ps1 -All` has run here and `video doctor` passes without the env vars. HyperFrames' own Claude skills then come from `$VIRAL_SCOUT_VIDEO_NODE_MODULES/hyperframes/dist/skills/`, not from `viral_scout/video/node/node_modules/`.

`python -m viral_scout video doctor` lists what is installed (`--deep` also reports CUDA). A command that needs a missing tool exits with code 3 and says how to install it.

## Profile blocks

Two blocks in `profiles/<name>.yaml`. `${ENV}` is expanded everywhere, so `${OBSIDIAN_VAULT}` works in nested paths. Relative paths are read from the profile's folder. Brand files (logo, fonts, voice samples) stay outside git, for example under `D:/Videos/<project>/brand/` or in a git-ignored `brands/` folder.

### `studio:` (shared by every studio skill)

| Field | What |
|---|---|
| `brand` | the business name shown on cards and stills |
| `vault_dir` | the project's root in the vault, e.g. `${OBSIDIAN_VAULT}/projects/mysolar` |
| `instructions` | a vault note with free text for this business: voice, offer, pillars, CTA keyword, banned words. Overrides the skill's defaults, never its hard rules |
| `compliance` | the vault note with the industry rules and the disclosure line |
| `cta` | `{text, link}`: the default call to action |

### `video:`

## Brand look

Every video, card, caption, still, 3D film overlay and ad creative uses the business's own colors and fonts, read from its website. Nothing is typed into the profile by hand: `viral_scout/video/brand.py` reads `studio.site_repo` (the site's code: CSS custom properties, the Tailwind theme, `next/font/google` imports, Google Fonts links) or, without a repo, `studio.site_url` / the domain of `studio.cta.link` (the public home page and its stylesheets).

- Colors: the site's tokens become the video roles by how much the site uses them: the main dark brand color → `bg` (its darker and lighter steps → `bg_deep`, `bg_light`), the most-used saturated color → `accent` (lightened in the same hue only when it would not read on `bg`), a second brand color → `accent_2`, the site's paper white → `text`. Status colors (success, error…) are skipped.
- Fonts: the heading font (`--font-display`/`--font-heading`, else the non-plain one) at 800 for headlines and captions, the body font at 700 and 400. The files come from Google Fonts as static instances in `data/brand/<profile>/fonts/` (unique family names such as "Manrope ExtraBold", so libass, ffmpeg drawtext, Pillow and Chromium all pick the same file).
- Cache: `data/brand/<profile>/brand.json`, rebuilt when a site CSS or font file changes (a URL source every 14 days, a failed read after a day). `data/brand/<profile>/brand.css` holds `@font-face` rules and `--brand-*` / `--site-*` variables for hand-made HTML creatives (ad images, thumbnails).
- Precedence: neutral defaults < the site < the profile's explicit `video.colors` / `video.fonts`. `video.brand: off` skips the site.
- Dashboard: **Settings → Brand look** (local dashboard) shows it: the website and code folder fields, a preview card, the fonts in their real faces, the site's palette and every color role marked "from the site" or "your color". A color set there is saved as `video.colors.<role>`; "Use the site's" clears it. "Read the site again" = `brand --refresh`.
- 3D films: `film new` and the render chain (right before `compose.py`) write `work/brand.json` (ffmpeg `0xRRGGBB` colors: `accent`, `accent_2`, `text`, `muted`, `plate`, `bg`) and copy the brand fonts to `work/fb.ttf` (headlines) and `work/fs.ttf` (labels). `compose.py` reads its colors from `work/brand.json`; never hardcode a color in it.

```
python -m viral_scout video <profile> brand              # what was read, which token became which role, the font files
python -m viral_scout video <profile> brand --refresh    # read the site again
python -m viral_scout video <profile> brand --film <dir> # write work/brand.json + fonts into a film
```


| Field | Default | What |
|---|---|---|
| `owner` | `""` | fills `[NAME]` in scripts and the AI label line |
| `language` | `en` | Whisper language code, or `auto` to let WhisperX detect it |
| `modes` | `[REAL, FILM, VOICE+CARDS]` | allowed modes; add `TWIN` only if the business uses an avatar service |
| `script_dir` | | where the skill writes scripts; `cut` also looks for a script file name here |
| `footage_dir` | | recordings, voice samples, B-roll (outside the vault and git) |
| `output_dir` | `<footage_dir>/out`, else `data/video/<profile>` | one folder per video (`<slug>/`) |
| `films_dir` | `<footage_dir>/films` | HyperFrames film folders; `film` commands take a name from here |
| `music_dir` | | the owner's own licensed tracks; `--music` takes a file name from here (see [Music](#music)) |
| `whisper_model` | large-v3 on GPU, small on CPU | |
| `voice` | `{reference, cfg: 0.5, exaggeration: 0.5, seed: 1, pause: 0.25}` | the owner's 8-12 s reference wav and the Chatterbox knobs |
| `brand_label` | `studio.brand` in capitals | the small label on top of each card |
| `logo` | a glowing dot | PNG or SVG next to the label |
| `card_template` | `viral_scout/video/node/card.html` | your own card page; keep the placeholders and `window.CARD` |
| `colors` | the business's site (see [Brand look](#brand-look)), else neutral charcoal | `bg`, `bg_deep`, `bg_light`, `accent`, `text`, `muted`, `caption`, `caption_outline` (hex); optional `brand_label`: the label's color on the cards (default: `accent`) |
| `fonts` | the site's fonts, else Segoe UI | `display`, `body`, `caption` (installed font names), `files` (`[{family, path, weight}]` loaded into the cards), `still_bold`, `still_regular` (.ttf for stills) |
| `vocabulary` | none | caption fixes: `{regex: text}` (case-insensitive), or a list of words to keep as written |
| `stat_units` | none | extra units that make a number a stat card (`kwh`, `homes?`) |
| `cta_card` | `{big: studio.cta.text, pill: "Link in bio", triggers: [link, comment, dm, check]}` | the auto-drafted CTA card; a CTA line with a trigger word gets it |
| `ai_label` | `AI voice.` | last line of every caption and description when the voice or a realistic visual is AI (`{owner}` → the owner's name, e.g. `AI voice of me. -{owner}` for a clone) |
| `goals` | none | what each video goal means for this business: `{views, follows, trust, leads}` → one line each. Every script picks one goal (`goal:` in its frontmatter); see the studio-video skill, "One goal per video" |
| `formats` | none | formats the owner marked as good references: `[{name, goal, mode, tool, guide, references: [swipe notes], structure, topics, length, rules}]`. `/studio-video` reads them (and their swipe notes) before `script` and `film`. See [3D cutaway films](#3d-cutaway-films) |

Example (solar):

```yaml
studio:
  brand: "Bright Solar"
  vault_dir: ${OBSIDIAN_VAULT}/projects/mysolar
  instructions: ${OBSIDIAN_VAULT}/projects/mysolar/05 Marketing/studio-instructions.md
  compliance: ${OBSIDIAN_VAULT}/projects/mysolar/07 Jurisdiction/2026-10-20-compliance-checklist.md
  cta: {text: "Free Backup Power Check", link: "https://solar.example.com/links"}
video:
  owner: Alex
  modes: [REAL, FILM, VOICE+CARDS]
  script_dir: ${OBSIDIAN_VAULT}/projects/mysolar/05 Marketing/Video Studio/scripts
  footage_dir: D:/Videos/bright-solar
  voice: {reference: D:/Videos/bright-solar/voice/work/refB.wav, cfg: 0.5, exaggeration: 0.6}
  colors: {bg: "#0b1124", bg_deep: "#070b16", bg_light: "#121a33", accent: "#ffc45c", text: "#fbfaf7", muted: "#9aa3c0"}
  fonts: {still_bold: D:/Videos/bright-solar/brand/bricolage-800.ttf, still_regular: D:/Videos/bright-solar/brand/bricolage-600.ttf}
  vocabulary:
    '\bcity ?power\b': CityPower
    '\bstate ?power\b': StatePower
    '\bkwh\b|\bk w h\b': kWh
    '\bkw\b': kW
    '\bpowerwall\b': Powerwall
    '\bgenerac\b': Generac
    '\benphase\b': Enphase
  stat_units: [kwh, kw, "homes?", "outages?"]
```

`python -m viral_scout video <profile> info` prints the resolved settings.

## Commands

```
python -m viral_scout video doctor [--deep]
python -m viral_scout video <profile> info
python -m viral_scout video <profile> cut <media> <script.md> [--section N] [--slug S] [--broll DIR] [--name X] [--mode auto|voice|camera] [--model M] [--out DIR]
python -m viral_scout video <profile> make <media> <script.md> ... [--music FILE] [--still-cards]   cut + render
python -m viral_scout video <profile> cards <job>                                           preview the card PNGs
python -m viral_scout video <profile> render <job> [--music FILE] [--still-cards]          animated cards unless --still-cards
python -m viral_scout video <profile> transcribe <media> [--out FILE.txt] [--language CODE|auto] [--force]   default: video.language, else en; auto = WhisperX detects it
python -m viral_scout video <profile> voice <ref.wav|profile> <out.wav> <text|script.md|file.txt> [--section N] [--cfg 0.5 0.3] [--exaggeration 0.6] [--seed 1]
python -m viral_scout video <profile> film new <name> --from <reference film>
python -m viral_scout video <profile> film words <film> <voice.wav> <script.md> [--section N] [--force]
python -m viral_scout video <profile> film captions <film>
python -m viral_scout video <profile> film check <film>
python -m viral_scout video <profile> film render <film> [--out FILE] [--quality delivery]
python -m viral_scout video <profile> still --top a.png --bottom b.png --top-text "DON'T ..." --bottom-text "DO ..." --out still.png [--source "Source: CDC"]
```

### Music

No music in the master. Music from a platform's library is added by the owner in the app when posting, where the license covers it. The one exception is `--music`, which is off by default: only for a track the owner made or licensed for this use (mixed −20 dB under the voice), never a download from the web or another creator's post.

`<job>` is a folder in `output_dir` (or any path). `<film>` is a folder in `films_dir` (or any path). `<profile>` can also be a path to a YAML file.

### The cut, step by step

1. `cut` writes `<output_dir>/<slug>/edit.json` and keeps the auto draft as `edit.draft.json`. Every script line should print ✓. A ✗ line is not in the recording.
2. Read `dropped` in edit.json (also in report.md). With an AI voice nothing should be dropped.
3. Edit the cards in edit.json: `visuals[].card` is `{kind: stat|headline|list|cta, kicker, big, small, items[], pill, source}`; `*word*` in `big` is highlighted. Or set `broll: <path>` instead of a card. `cover.big` is the cover text (≤ 4 words). Fix caption typos in `words[].w`, never the times.
4. `cards` renders only the card PNGs to `work/cards/` for a quick look at the text. `render` builds the master with every card animated ([motion cards](#motion-cards)); `--still-cards` gives the old still cards for a fast timing draft, never a post. A stat card with `source: "ADD SOURCE"` prints a warning and must not be posted. If `work/voice-48k.wav` was deleted, `render` extracts it again from `recording` in edit.json; when that file is gone too it stops with exit code 1 and names both paths.

The auto draft reads a number spoken digit by digit as one number ("nine one one" → `911`, "one eight hundred" → `1-800`). The fallback cover (a hook without a number) is its first 4 words, minus a trailing function word ("the", "of", "to", "and").

### Motion cards

Posted videos move on every beat (owner, 2026-11-29: "static cards are boring"). In voice mode `render` turns every card in `edit.json` into an animated clip, and the words land on the voice:

| Kind | What moves |
|---|---|
| `headline` | each word rises in as it is spoken; the `*key*` word pops in the accent color and an underline sweeps under it |
| `stat` | the number counts up and lands as it is spoken (or at about a third of the card when it's said as a word, "hundred"), a bar fills with it, the kicker, `small` line and source follow |
| `list` | each item slides in on its first spoken word with a check drawing itself; a highlight moves to the item being said |
| `cta` | the words rise in, the pill pops on the trigger word (`cta_card.triggers`, "link", "bio"), a cursor comes in and clicks it, a ring ripples out |

Every card also drifts slowly (background glow, a slight push-in), so nothing sits still. The hook card (the first visual) is fully on screen at frame 0. The first word or item of any card is up by 0.25 s, even when it is spoken later, so a card never opens empty.

How it works: `viral_scout/video/motion.py` plans the timing from `words` in edit.json (tested in `tests/test_video.py`), and `node/motion-card.html` draws it in the profile's colors, fonts and brand label, with content in y 260-1040 above the captions. `node/render-motion.mjs` renders it frame by frame in Chromium (Playwright), 4 sub-frames per frame for motion blur, encoded like the other clips. Clips are cached in `<job>/work/motion/` by a hash of their plan: after editing one card, `render` redoes only that card. Speed: about 5 minutes of rendering per 45 s video. To look at one card while editing, open `<job>/work/motion-card.html` in a browser (it plays the default preview; the real plans are in `work/motion.json`).

Cards are the floor, not the ceiling. For the 2-3 moments that carry the video (the number, the before/after, the thing that switches off), make a hand-made motion clip as in the [motion-broll trial](#turn-claude-into-a-video-editor-list-checked-2026-11-29) (a toggle, a gauge, a distance bar) and set `visuals[].broll` to it. Motion cards are for voice mode; REAL mode (footage) doesn't use cards yet.

The spring maths in `node/motion/engine.js` is adapted from Barty-Bart/motion-graphics (MIT); the notice is in `node/motion/LICENSE.txt`.

### Script files

The format the skill writes and `cut` reads (one script per `### N. Title` section):

```markdown
### 1. Storm night
**Hook:** "Last year storms left over two million homes in the dark."
**Body:** "I'm [NAME]. The test is on the seventeenth."
**CTA:** "Comment BACKUP and I'll send you the link."
```

The quoted text after **Hook**, **Body**, **CTA** (also `Line N`, `Close`, `Outro`) is spoken. One sentence is one line for the cut and the cards. A file without these labels is plain text: every line that isn't a heading is spoken. `--section 1` picks `### 1. ...`; `--section storm` picks the first heading that contains "storm".

### Number matching

Scripts for an AI voice spell numbers out ("seventeenth", "nine one one"); Whisper writes digits ("17th", "911"). The cut maps both to digits (0-20, 30, 40, 50, 100 and the ordinals to 20th and 30th) and splits "911" into one digit per word. Other spelled-out numbers ("forty eight") still mismatch. Mid-line that is harmless, but at the edge of a line the word can be trimmed off, so check `dropped`. English number words only.

### Films

A film folder holds `SPEC.md`, `index.html`, `compositions/`, `assets/` and `REVIEW.md` (see the playbook §8 and HyperFrames' own skills in `<node_modules>/hyperframes/dist/skills/`, where `<node_modules>` is `$VIRAL_SCOUT_VIDEO_NODE_MODULES` when set, else `viral_scout/video/node/node_modules`).

- `film new <name> --from <reference>` starts a film from a reference film: it copies the folder into `films_dir/<name>` (or to a path) with its code, fonts, sound effects and their credits, and leaves out `out/`, `work/`, `.hyperframes/`, `assets/voice/` contents, `work-words.json`, `voice-check.md`, `REVIEW.md`, `POST.md`, `still.png` and `make_captions.py`. An existing folder is never overwritten. This is how an unattended job gets binary assets it can't write itself.

- Transcripts are cached (`<out>.json` for `transcribe`, `work/words-<size>.json` for `film words`) and reused only while they are newer than the media. A new take or a new render is transcribed again under the same `--out` name; `--force` redoes it anyway.
- `film words` transcribes the voice, aligns it to the script, writes `work-words.json` (`[{w, s, e, i}]`, `i` = script sentence, `w` exactly as in the script) and `voice-check.md`: missing sentences, extra speech (repeats like "two two"), and words longer than 0.8 s, which can hide a repeat the aligner merged. Exit code 1 when it finds any. A first or last word of a sentence that Whisper heard as another word ("Do" as "so", "Save" as "Tape") is kept with the script's text and listed as `heard differently: so → Do`, not as extra speech; listen to those spots. Spelled numbers keep the script's words ("one eight hundred", not "1-800") with the heard word's time shared among them.
- `film captions` writes `compositions/captions.html` from `work-words.json`: 1-3 words per screen (a new group after 3 words, past 16 characters, after `. , ? !` or a pause over 0.15 s), each word highlighted while it is spoken. The look (the composition's `<style>` and the two word colors) is kept from the film's current `captions.html`, which `film new` copies from the reference film; without one it comes from `video.colors` (`caption`, `accent`, `caption_outline`) and `video.fonts.caption`. Per-film settings go in the optional `<film>/captions.json`:

  ```json
  {"merge": {"three hundred": "300", "five minutes.": "5 minutes."},
   "fix": {"backup": "BACKUP"},
   "max_words": 3, "max_chars": 16, "gap": 0.15,
   "color": "#ffffff", "highlight": "#ffc45c", "css": "<the whole style block>"}
  ```

  `merge` turns a run of words (as written in `work-words.json`, punctuation included) into one caption item, `fix` replaces one word. Run it again after every `film words`; it overwrites `captions.html`. It replaces the per-film `make_captions.py` scripts (same output), which an unattended job can't run, and `film new` no longer copies them.
- `film check` runs `hyperframes check` (lint, runtime, layout, contrast).
- `film render` renders to `<film>/out/<name>-film.mp4` and reports loudness against about -14 LUFS and -1 dBTP. It changes nothing. A ⚠ line → change the voice and sound effect levels in the composition and render again; as a last resort normalize the audio only (`ffmpeg -i in.mp4 -c:v copy -af loudnorm=I=-14:TP=-1:LRA=11 out.mp4`) and run `check` again.

### 3D cutaway films

An animated 3D explainer of one job: the camera goes where a phone can't (inside the wall, behind the siding). One part lights up at a time, force arrows show where the weight or water goes, pointer labels name the parts, red is wrong and green is right, and 2-3 caption words at a time sit on dark plates. Proven on TikTok by home-improvement and "how to operate X" channels. It suits home services: a danger hook, then the job done right, then a check the homeowner can do from outside, then "get it checked" as the CTA.

The same 3D tools serve different goals, so pick one per video:
- **Cutaway explainer for leads:** it ends on a check the viewer can do and the CTA.
- **Cutaway explainer for views:** a "how to operate X" part tour, ending on a question.
- **What-if hypothetical for views:** an absurd "what if you…" that escalates with big measurement labels, then a twist ending that lands at the business. The brand appears only in the last seconds, as the punchline. Numbers in a what-if are sourced or obviously fictional.

**Save a reference.** `python -m viral_scout save <profile> <url> --note "GOOD REFERENCE (format): …"` stores the post in the database, tracks it and writes a swipe note. Set `format: "3D cutaway explainer"` in the note and add the tags `reference` and `format/3d-cutaway`. Then list the note under the profile's `video.formats[].references`. To study it frame by frame: `python -m yt_dlp <url>` from `$VIRAL_SCOUT_YTDLP`, `video <profile> transcribe <mp4>`, and a contact sheet (`ffmpeg -i in.mp4 -vf "fps=1/4,scale=360:-1,tile=4x2" sheet%02d.png`).

**Unattended (the film job).** With `jobs.film.kind: 3d` the film job uses `viral_scout/jobs/prompts/film-3d.md`: whole films are 3D, and 2D appears only inside them as `compose.py` overlays (stats, small diagrams, source tags, check cards). A flat 2D film got 3 views and "worst reel ever" from the owner, 2026-12-12. The job builds the film and checks it with `video <p> film3d stills <dir> --frames 30,240,600` (Blender `--preview` stills in `work/stills/`). It queues the film as `⏳ rendering (3D)` and starts `video <p> film3d render <dir>`, which runs in its own process outside the job:
1. It waits while any other Blender runs (one GPU), then renders and resumes after the last frame on disk.
2. It runs `smooth_cuts.py` and `compose.py`, then `check`. Any ❌ line fails the chain.
3. It writes the final transcript, sends the master with `notes send` (caption from `work/send-caption.txt`), and flips the queue row to `✅ auto`.

A failure leaves the row at `⏳ rendering` and alerts the business's bot. Run `film3d render` again to resume. A chain that dies with the PC (a GPU driver crash, a power cut, a forced restart) can't alert, so the notes job (every 15 min, and right after a reboot) runs `film3d watch`: it finds a chain whose log says it's still working but whose process is gone, resumes it and tells the bot. It resumes one chain at a time, oldest first, and only when no other chain is alive. After two resumes at the same frame count it gives up and asks the owner. A new chain also waits for every live chain started before it, so two films don't take turns on the GPU chunk by chunk. `film3d pause <dir> [--until "driver != <version>" | --until "after <film slug>"]` stops a chain and its Blender. The watchdog leaves a paused chain alone until its condition holds: the NVIDIA driver has changed, or the named film is done. With no condition, only `film3d render` resumes it. `film3d status <dir>` prints `work/chain.log` and the frame count. The PC stays awake for the whole chain, render through send, and may sleep again only once the master is sent (the owner's rule, 2026-12-17). Nothing in the chain shuts the PC down.

Long films: `film3d render <dir> --eevee --chunk 500`. `--eevee` passes `--eevee` to `scene_full.py`, for scenes that support it. On the laptop GPU a kitchen frame took 1.8 s in Eevee and 14.5 s in Cycles, so a 2:20 film renders in about 2 h instead of 17+ h. Use Cycles when water, glass or glow carry the shot. `--chunk N` renders N frames per Blender session, waits for the GPU to cool below 80 °C before each chunk and tries each chunk 3 times. It needs a scene that accepts `--to` and prints `frames N` on `--check`. Each chunk is also watched every 10 s. Its frames start at ~2 s and slow to 6-8 s as the laptop GPU throttles, which is normal. The chunk is stopped early when frames reach 4× the chunk's starting pace and at least 12 s, when the GPU hits 87 °C, or when no frame arrives for 5 min. Then the GPU cools and the render goes on from the next frame. On 2026-12-18 frames jumped to 22-28 s, the NVIDIA driver logged errors, and five minutes later the whole PC crashed. Both options are saved to `work/render.json`, so a plain `film3d render <dir>` resumes with them. Blender's path is `VIRAL_SCOUT_BLENDER`, or the default 5.3 install.

**Blender library.** Every finished film's scene is kept for reuse (the owner's request, 2026-12-17). After the send, the chain runs `scene_full.py --check --save` and copies `work/scene.blend` to `<films_dir>/../blender-library/<slug>.blend`. It also writes an inventory, `<slug>.json`, and refreshes `README.md` in that folder: objects by group, materials, and how to append them. Run `film3d save <dir>` to do the same by hand, for example for an older film. A new film appends the room, cabinets or materials it needs with `bpy.data.libraries.load`, instead of coding them again. Clear the appended objects' animation (`o.animation_data_clear()`) before keying new moves. A failed save is logged and never fails the chain. The scene needs a `--save` option that ends with `bpy.ops.wm.save_as_mainfile`.

**Build it in Blender.** Blender is free and GPL; install it from blender.org, because winget's download gets a 403 from download.blender.org. The 3D is rendered there, and the text, captions and sound go on top. Browser 3D (Three.js inside a HyperFrames composition) was tried first and dropped. With box geometry and no collision it looked like an old video game, with objects passing through walls.

A film folder (`<films_dir>/<name>/`) holds:

| File | What |
|---|---|
| `scene_full.py` | the whole film as one Blender Python script: materials, models, animation, lights, camera keys, plus checks. Run headless: `blender -b -P scene_full.py -- out/full` (`--preview` = half size and fewer samples; `--frames 1,200,…` = stills only; `--check` = build and check, no render; `--from N` = resume the animation at frame N) |
| `assets/tex/` | CC0 textures (Poly Haven: diffuse, normal, roughness, md5-checked), credited in `assets/CREDITS.md` |
| `assets/voice/` | the voice; `work-words.json` from `video <profile> film words` (the voice is the clock) |
| `labels.json` | written by the scene script: each pointer label's screen position (the 3D anchor projected through the camera) and its time window, plus the shot cuts and key word times |
| `smooth_cuts.py` | turns every shot change in `labels.json` into a 0.5 s dissolve with a small push (the old shot drifts forward as it fades, the new one settles from a slight zoom). It blends the rendered frames into `out/smooth/`, so it takes a minute and needs no re-render. `compose.py` reads `out/smooth/` when it exists |
| `compose.py` | puts the overlay on the Blender frames with ffmpeg: headline at frame 0, cards with their source line, labels, captions from `work-words.json`, ✓/✕ marks, the CTA, sound effects and the voice. Output: `out/<name>-film.mp4`. It mixes the audio to `work/mix.wav` first, then muxes it with the video: mixed in the same ffmpeg run as the slow 1080p encode, most audio packets were dropped (2026-12-11, heard as dropouts). `check` flags that as "Audio complete" |

How the scene script works:
- **The voice is the clock.** It reads `work-words.json` and finds every cut and event by its word (`T("lift")`). Re-voice the film and the shots follow.
- **Coordinates:** the layout is written Y-up (x along the wall, y up, z out of the house). One root object turns it to Blender's Z-up.
- **Sets:** a cutaway slice (the cut face at x = 0, open to the camera) for the shots inside the house, and a separate full set for the outside shots.
- **Models:** real thickness and bevels. Profiles such as a K-style gutter or a clip are extruded from a 2D outline with Solidify and Bevel. Stains, rot and wet spots are spreading masks in the material (a radius value keyed over time), not stickers on the surface.
- **Transitions: no hard cuts (owner, 2026-12-11: "smooth transitions instead of rough cuts between scenes or sentences").** Every shot stays on screen at least ~2.5 s, usually 3-5 s (owner, 2026-12-11: "do not make cuts every 1s because it hurts my eyes to watch"), and every change is a move or a dissolve, never a jump cut. A quick list of steps ("then insulation, then drywall, then the cabinets") stays in one shot: the camera keeps moving while the steps happen inside it. The pacing check is met by that in-shot action, never by shorter shots. Two ways: a camera glide from one shot to the next where nothing pops in or out during the move, and `smooth_cuts.py` (dissolve + push) everywhere else, including every switch between sets (room ↔ cutaway) and every object that appears at a cut. `smooth_cuts.py` runs in the render chain before `compose.py`. Ease each shot's camera in and out at its keys, so the frame held during a dissolve matches the motion it stands in for. No whip moves inside a shot: a big move (close-up to wide, or a swing of more than ~45°) takes at least 2.5 s, or it smears into motion blur. Look at frames in the middle of each move, not only at the keys.
- **Checks:** every frame, the script checks that the camera never enters the solid and prints the frames where it does. Look at one preview still per shot before the full render.
- **Render:** Eevee at 1080×1920, 30 fps, a PNG sequence. About 1-2 s per frame on a laptop RTX GPU, so a 45 s film takes 20-40 min. If one frame takes much longer than that (the first overnight render ran at 40-60 s per frame), stop and find out why before leaving it unattended. For shots with water, wet surfaces, glass or glowing bulbs, use Cycles (real reflections and refraction). Time one Cycles still first and multiply by the frame count.
- **Resume:** `--from N` starts the animation at frame N and keeps the frames already on disk, so an interrupted render carries on instead of starting over.
- **Unattended render and send:** `resume_and_send.ps1` in the light-clips film is the pattern: keep the PC awake, render (resuming from the last frame on disk), `smooth_cuts.py`, `compose.py`, then `send_direct.py` to the review group, logging to `work/send.log`. There's no timeout: each step runs until it finishes, and a failure is logged as `FAILED: …`. Don't make a waiter with a fixed timeout. The first film's waiter gave up after 4 h, which let the PC sleep with the render 84% done.

**Quality bar (owner's review of the first film, 2026-11-17).** It was accepted only as a sample, because it looked cheap: the holes were rectangles, the water was a thick blue line, and the textures were flat. Detail had been cut to save render time, but the time was never the constraint. Next time:
- **Damage:** puncture holes are round, with depth and a torn or raised edge. Never a box cut into the surface.
- **Water:** droplets, and a trickle that follows the surface and gravity, plus darkened wet wood or drywall with a sheen around it. Never a solid tube or a flat colored line.
- **Materials:** full PBR sets (diffuse, normal, roughness, and displacement where it shows) with wear, dirt and color variation. Use real models for anything that would look like a primitive: CC0 only, so Poly Haven, ambientCG, or a Sketchfab model whose licence is CC0. Credit them in `assets/CREDITS.md`.
- **Approval:** before the full render, send the owner 3-4 close-up stills of the hero details (the hole, the water, the product) and render only after they say yes.
- **Text:** the headline and brand tag sit on a dark plate whenever the background behind them is light.
- **Render budget (owner, 2026-11-17):** the bar above is for hero objects only. Background and filler (lawn, ground, flower beds, grass scatter, rain) stay cheap: plain muted colours, few tufts, glossy rain streaks with a constant instance count (hide by scale 0, never by Selection, or motion blur stalls), transparent bounces ≤ 8. Time 3-4 heavy frames at 20 % before any full render. Details and shader traps: the vault's `shared/playbooks/05 Marketing/3d-explainer-videos.md` §4, "Render budget".

### Blender MCP (live control of Blender)

[MCP for Blender](https://github.com/ahujasid/blender-mcp) (`mcp-for-blender` on PyPI) connects Claude to a running Blender: it can run code in the open scene, take viewport and render screenshots, and search and import Poly Haven models, textures and HDRIs, Sketchfab models and Poly Pizza models. Use it to build and look at hero details interactively instead of writing the script blind.

Setup (Windows, once per PC):
1. `python -m pip install --user uv`. `uvx` lands in `%APPDATA%\Python\Python3xx\Scripts\`.
2. `uvx mcp-for-blender==2.3.0 install-addon` copies the add-on into Blender's user add-ons folder. Then in Blender: Edit → Preferences → Add-ons → enable **MCP for Blender**. In the 3D view sidebar (N) → BlenderMCP, start the server (localhost:9876) and tick Poly Haven (and Sketchfab with a free API key).
3. `claude mcp add blender --scope user -e DISABLE_TELEMETRY=true -- uvx mcp-for-blender==2.3.0`. In PowerShell, quote the `'--'` or PowerShell swallows it, and use the full path to `uvx.exe` if `Scripts\` isn't on PATH.

Notes:
- **Pinned version:** pin it and review the add-on before upgrading. The add-on can update itself from the repo's `main`, so only accept an update after reading it.
- **Telemetry:** by default the server sends an anonymous usage record (tool name, success, timing, versions). `DISABLE_TELEMETRY=true` turns that off. Never tick the add-on's content-collection consent: that sends prompts, code and screenshots.
- **Premium and paid generators:** the premium server and the paid AI-model generators (Hyper3D, Tripo, Meshy, Hunyuan, World Labs) are only contacted when a key is entered, and we don't enter one.
- **The script stays the source of truth.** Anything built through MCP goes back into `scene_full.py` (or an imported `.blend` or `.glb` asset under `assets/`), so the film can be re-rendered headless, re-voiced, and resumed with `--from`. MCP is for building and checking. The final render is the headless script.

The rest is the normal film flow:
- `film new <name> --from <reference film>` copies the scene script, textures and compose script.
- `film words` makes the word times.
- `film check` and `film render` are for HyperFrames compositions, so a Blender film skips them. Check the composed mp4 with `python -m viral_scout check <profile> <mp4>` instead: loudness, hook, pacing, CTA. A film with no voice by design (a build or transformation short) adds `--no-voice`: the speech and spoken-CTA checks are skipped, so the next step must be on screen at the end.
- The method and the build rules (thickness, no pass-through, damage in the surface, camera outside the solid, shots of at least ~2.5 s, usually 3-5 s, with action inside each shot; changes by camera moves and dissolves, never hard cuts) are in the shared vault playbook `3d-explainer-videos.md`.

- Models and textures: CC0 only (Poly Haven, ambientCG). Never the reference's models, voice, music or words: only the format.
- Shots: one step = one visible action. Labels carry real numbers only with a source tag (code section, manufacturer's table).
- Length: 45-75 s. The first film is built live with the owner and becomes the quality bar; later films start from it with `film new --from`.

## Triggering it from another repo

Project repos don't copy the tool. They call it:

- **From Claude Code:** `/studio-video <profile> script "<topic>"`, `/studio-video <profile> edit <recording>`, `/studio-video <profile> film <idea>`. The skill lives in this repo at `.claude/skills/studio-video/`; junction it into `~/.claude/skills/` the way `/viral-scout` is (the Obsidian rollout repo owns those junctions) so every repo sees it. A repo can override it with its own `.claude/skills/studio-video/`.
- **From a script or a scheduled job:**
  ```powershell
  $env:PYTHONIOENCODING = "utf-8"
  python -m viral_scout video <profile> make "D:\Videos\<project>\2026-11-15-rec.m4a" "<script.md>" --section 1
  ```
  with the viral-scout repo as the working directory (`Push-Location "<path to viral-scout>"`). Exit codes: 0 done, 1 a step failed (message on stderr), 2 bad arguments or profile, 3 an optional tool is missing.
- **Outputs** land in the profile's `output_dir`, never in the calling repo. Read `report.md` and `edit.json` there.

## Moving a repo from its own tools/video

A project repo that grew its own video scripts (a `tools/video` folder, per-repo video skills) can hand them over to this tool. The steps, in order:

1. Add the `studio:` and `video:` blocks to `profiles/<profile>.yaml` (the example above). Check the voice reference, font and logo paths.
2. Copy the brand files (fonts, logo) from `tools/video/assets/` to a folder outside git, e.g. `D:/Videos/<project>/brand/`, and point `video.fonts` and `video.logo` at them. For the cards, add the fonts to `video.fonts.files` and set `display`.
3. Reuse the existing installs instead of downloading them again: `VIRAL_SCOUT_VIDEO_PY`, `VIRAL_SCOUT_VOICE_PY` and `VIRAL_SCOUT_VIDEO_NODE_MODULES` in viral-scout's `.env` (see [Install](#install)). Or run `scripts/setup-video.ps1 -All`. Then `python -m viral_scout video <profile> doctor`.
4. **Acceptance test: re-render something the old tool made.** Run one old recording through `make` (and one old film through `film words`) and compare with the old output: the same takes, the same `dropped`, the same caption words and times in `edit.json` / `work-words.json`. Captions identical to the old tool's are the bar; any difference is either a bug here or a fix you can name. Don't move on until it passes.
5. Point `video.films_dir` at the film folders, or move them there (they are brand content, so they stay out of this repo), and run `film check` on one.
6. Replace the repo's video skills (script, edit, review, week plan, repurpose, compliance) with `/studio-video <profile> ...` triggers. Move their business-only text (program rules, vocabulary, the CTA keyword, carousel and blog paths) into the note named by `studio.instructions`, the compliance note and `video.vocabulary`.
7. Update any unattended job that called `tools/video` to call `python -m viral_scout video <profile> ...`.
8. Once a week of videos has gone through the new path, delete `tools/video` from that repo (keep the films and recordings). Folders the `VIRAL_SCOUT_*` env vars still point at stay until this repo has its own installs and `video doctor` passes without the env vars.

## Editors we checked and skipped

### Palmier Pro (checked 2026-11-29)

[Palmier Pro](https://www.palmier.io/) ([GitHub](https://github.com/AmazingPhotoVideo/palmier-pro), YC S24) is an open-source timeline editor that agents drive over MCP (Claude, Codex, Cursor) or through its own built-in agent. The editor and its MCP server are GPLv3 and free. Image and video generation (Nano Banana, SeeDance) needs a login and a subscription.

Skipped, because:
- **Mac only.** It's a Swift app for macOS 26 on Apple Silicon. Our video PC runs Windows.
- **It's a GUI editor.** Our cuts and films run from the command line with no window open, so an unattended job can render and post them. A timeline that has to be open in an app doesn't fit that.
- **We already have what it offers.** Cutting a long recording is `cut` (best take per script line, flubs dropped, pauses tightened). Effects and motion are cards, B-roll, HyperFrames films and Blender films. Music is left out on purpose (see [Music](#music)).
- **The paid generators make realistic AI visuals.** That would put the AI label on every post, and it costs money per clip.
- Reviewers say the agent can read a project, trim, split and reorder, but it operates the cut and doesn't finish it ([nemovideo](https://www.nemovideo.com/blog/palmier-pro-mcp-video-editing), [eesel](https://www.eesel.ai/blog/palmier-pro-review)). Our weak spot is the 3D quality bar ([3D cutaway films](#3d-cutaway-films)), and a timeline editor doesn't help with that.

The one idea worth keeping is a visual timeline for reviewing a cut. For now that review comes from `edit.json`, the `cards` previews and the approval stills sent to the owner.

### "Turn Claude into a video editor" list (checked 2026-11-29)

An Instagram carousel listed 15 GitHub repos. Most of them we already have or already ruled out:

| Repos | Verdict |
|---|---|
| yt-dlp, Whisper, HyperFrames | already in use (`$VIRAL_SCOUT_YTDLP`; WhisperX, which adds the word timings the cut needs; FILM mode) |
| two FFmpeg skills | not needed: the pipeline calls FFmpeg directly |
| Ghost Editor, Claude Shorts | clip short pieces out of long videos (podcasts, streams). Our recordings are scripted, and `cut` already picks the takes |
| two Three.js skill packs | ruled out: browser 3D looked like an old video game; 3D is done in Blender ([above](#3d-cutaway-films)) |
| two MotionClone repos | a research model that moves motion from one video into AI-generated video. Heavy GPU, realistic AI visuals (AI label on every post) |
| awesome-claude-video-skills | an index of other repos |

We read the three motion-skill repos in full (README, file tree, licence):

- **[Barty-Bart/motion-graphics](https://github.com/Barty-Bart/motion-graphics)** (MIT, ~1.6k stars). **Worth a trial.** Six skills, two of which fit:
  - `motion-broll`: give it a video and its transcript and it makes motion-graphic B-roll clips timed to the words, as full-frame cutaways (MP4) or transparent panels (ProRes 4444). It works like HyperFrames: small HTML pages where every frame is a pure function of time, rendered in headless Chromium, with motion blur blended by ffmpeg. It never invents numbers (placeholder bars until it gets real figures). This would fill a gap in REAL mode, where B-roll today is either our own footage (`broll: <path>`) or a static card.

    **Trial (2026-11-29):** no REAL recording existed yet, so the test used a voice-mode cut of an existing solar film's voice. Three spots were swapped from still cards to motion clips (a distance bar growing to 20 ft, a battery draining, a grid/battery toggle), and both versions were rendered for comparison. What we learned:
    - It plugs in with no code change. Render a clip at 1080×1920, 30 fps and the line's exact length, then set `visuals[].broll` to it (merge the visuals it covers into one). `broll_clip` darkens it slightly (brightness −0.06).
    - Run it with `NODE_PATH` set to our existing `node_modules`. Playwright and Chromium are already there, so the skill's `setup.sh` isn't needed.
    - Its `beats.js` still sheets are hard-coded to a 1920×1080 viewport and crop vertical clips. Patch it to set the viewport to the stage size.
    - **Keep clip content above y ≈ 1190.** Our burned-in captions sit around y ≈ 1230-1310. A full-height card put the key line under them. `cam: 0.86` with `center: [540, 650]` on a 960×1300 card clears them.
    - Brand: the clips take `video.colors` and the brand fonts (a `@font-face` with a `file:///` URL) in their own CSS. They don't carry the brand label the cards show at the top.
    - Every clip is hand-written (one HTML file per clip, timed to word times from `edit.json`). Three clips took about an hour including fixes, and rendering is ~1 s per frame of clip. That's fine for an approved video, but there's nothing an unattended job can run yet.
    - The pre-publish `check` reported "0 cuts" for both versions: its cut detector didn't see changes between dark cards. Since 2026-12-11 it counts every visual change (hard cuts, dissolves, big moves: the frame compared with 0.5 s earlier), so this line means something on voice-mode videos and films too.
    - **Verdict (owner, 2026-11-29): adopted.** The motion version was judged far better and still cards boring. Even version B wasn't production-ready, because it still had about 14 still cards between the 3 clips. Rule from now on: a posted video moves on every beat, and still cards are only for tests and timing drafts. The open problem is cost: hand-writing every clip doesn't scale, so the next step is reusable animated templates for the card kinds (stat, headline, list, CTA) that render straight from `edit.json`, with hand-made clips kept for the hero moments.
  - `sound-effects`: builds a cue list from the animation, places one real effect per cue and measures the mix on the exported MP4. It bundles about 110 CC0 sounds (Kenney, Freesound, each checked and credited in `LICENSES.md`). The CC0 library and the cue-list method are useful for films. Skip the music half (beat grid, Mixkit music: we add no music, see [Music](#music)), its Mixkit sounds (downloaded at runtime under Mixkit's own licence, not CC0) and its -16 LUFS target (ours is -14).
  - `object-separation` (cutting a person out of the background), and three product-demo explainers aimed at software products. Not needed for local service businesses.
- **[iart-ai/motion-skills](https://github.com/iart-ai/motion-skills)** (MIT, ~2.4k stars). **Skip for now.** The repo itself is a showcase and a list of 19 skill packs, each in its own repo. It's a funnel for iArt, a paid motion agent with an MCP server. Its video skills render with Remotion, a second renderer next to HyperFrames, and Remotion has its own licence terms for companies. The `tiktok-video-skills` pack (caption animation, countdown, lower thirds, short-form) overlaps with what our captions and cards already do.
- **[mattypark/Motion-graphics-skill](https://github.com/mattypark/Motion-graphics-skill)** (~170 stars). **Skip.** It has no licence file, so its code can't be reused. Its README installs from a different GitHub account, which suggests a re-upload. It relies on ElevenLabs for the voice (we clone it locally) and on Pinterest and Behance browsing for references. Its process (brief, script, storyboard, preview contact sheets, approval, render at -14 LUFS) is the one `/studio-video` already follows.

## Limits

- The cut and the card drafts assume English (number words, stop words). Other languages transcribe and cut, but check `dropped`.
- Voice clone and WhisperX on CPU work but are slow.
- The tool never posts, uploads or calls paid services. TWIN mode is a decision for the skill and the owner, not a command here.
