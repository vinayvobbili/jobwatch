# Rebuild the videos

The tour, under three minutes (`site/jobwatch-demo.mp4`) and the seven tutorials (`site/tutorials/jobwatch-0N-*.mp4`) are screen
recordings of the real `jobwatch ui` and of the Chrome extension's side panel, on made-up data (Acme, Globex, Initech,
Umbrella, Hooli): nothing reads your own watchlist, reaches a job board or calls a model. They show the UI, with a
visible cursor, a ripple on every click and nothing cut off at the frame's edges. No command is on screen: installing
is named as two ways (the Claude Desktop extension, or a terminal with uv).

```
source .venv/bin/activate            # jobwatch's environment, with playwright and slidecast[mlx,yaml,playwright]
python -m playwright install chromium
scripts/videos/make-videos --dry     # a screenshot after each action, to check framing (cheap, no video)
scripts/videos/make-videos           # record and render every video (Kokoro narration; needs Apple Silicon)
scripts/videos/make-videos jobwatch-demo jobwatch-04-applying    # just those
python scripts/videos/publish.py     # copy them into site/ (their one home), with posters
python scripts/videos/gif.py         # the README's animated demo, site/demo.gif (silent, captioned, under 5 MB)
python scripts/videos/sheet.py OUT.png VIDEO.mp4    # a contact sheet to check a video or a dry run by eye
```

While writing a scene:

```
python scripts/videos/probe.py OUTDIR today list shot    # steps on the demo's page, a picture, what can be clicked
python scripts/videos/cards.py OUTDIR                    # the cards as pictures
scripts/videos/make-videos --dry --keep-going            # every broken scene at once, not just the first
scripts/videos/make-videos jobwatch-demo --clips-only --scene apply    # record one scene again, to look at it
```

Output goes to `scripts/demo/out/videos/NAME/` (git ignores it): `clips/`, `NAME.mp4`, its poster, and for the tour a
1440p `jobwatch-demo-youtube.mp4`. Music: `slidecast compose -o scripts/demo/out` writes the bed that
`build.py` reads by default.

| File | What it holds |
|---|---|
| `stories.py` | The tour, every scene's narration and mouse actions (`Scene`), the page helpers |
| `tutorials.py` | The seven tutorials |
| `ask_pip.py` | The tour's Ask Pip scene: the chat opened on the Interviews tab, one question, the answer streaming in |
| `insert_scene.py` | Adds one new scene to a rendered video without recording the others again (`python scripts/videos/insert_scene.py jobwatch-demo ask-pip --old DIR/jobwatch-demo --out NEWDIR --as-of 2026-12-11`) |
| `extension.py` | The extension's demo: its answers, its "check" tags, the panel docked beside a LinkedIn list |
| `beside.py` | An application's form and the side panel recorded side by side, so the tags sit inside the form |
| `realpages.py` | The company's pages from a real Chromium: the job posting (recorded), the side panel coming in beside the application, and the forms in the opening's "same form" picture. Nothing of a company's page is drawn |
| `gif.py` | `site/demo.gif`: Today, the extension on an application, the tracked applications |
| `cards.py` | The title card (silent 3 s), the warm opening with its drawn pictures, the turn, the bridge cards and the closing card with the next step, with Pip. The tour's last card is `chrome-extension/tools/pip_slide.py`'s, shared with the on-form suggestions video |
| `install_card.py` | The two ways to install, as worded on the getting-started card and the tour's closing card |
| `thumb_art.py` | The big picture on each video's title card (a thumbnail shows the first frame): `THUMBS` maps every video to one, and a new video must be added there |
| `swap_title_card.py` | Gives already-rendered videos their title card picture without recording again (`python scripts/videos/swap_title_card.py OUTDIR`, then `--promote`, then `publish.py`) |
| `pictures.py` | The opening's original drawings (a stale spreadsheet, job-board cards, a form typed again, a laptop and a cloud...) on made-up data; no real site's logo or page |
| `review_frames.py` | Stills at every scene change of a rendered video, to review it as a first-time viewer (`python scripts/videos/review_frames.py VIDEO.mp4 OUTDIR`) |
| `github_copies.py` | Copies under GitHub's 10 MB attachment limit (`python scripts/videos/github_copies.py OUTDIR VIDEO.mp4 ... --thumbs DIR`, DIR/NAME.jpg shown as the first frame, from `publish.py --first-frames DIR`); `swap_uploads.py OLD=NEW ...` points the players at new uploads; after changing the players of README.md or a guide page, `python scripts/check_videos.py --page URL --play --ours OUTDIR` |
| `probe.py` | Tries a few steps on the demo's page, for finding a scene's selectors |
| `apply_demo.py` | The demo the applying scenes run on: the job whose Apply button is pressed is the one whose page opens |
| `sheet.py` | A contact sheet of a video's frames or a dry run's pictures |
| `swap_end_card.py` | Replaces only the closing card of a finished video, keeping its sound (`python scripts/videos/swap_end_card.py OLD.mp4 NEW.mp4 --demo-closing`) |
| `common.py` | The seeded demo, `Scene` and `Video`, the narration timing |
| `build.py` | Records the scenes, assembles the reel, renders it, writes its captions, a subtitled review copy (`OUT/review-with-subtitles/NAME.mp4`), and fails when the narration doesn't match |
| `band.py` | Finds the flat grey strip a recording sometimes has along its bottom; build.py records the video again when it does (`python scripts/videos/band.py CLIP.mp4`) |
| `frame.py` | The browser window the recordings sit in, and the crossfade from the turn into the app |
| `narration_check.py` | Does each video say what its script says (lengths, and with `media-text` the words): `python scripts/videos/narration_check.py --out DIR` |
| `prepare_demo.py` | Made-up answers for the Prepare dialog (no resume-kit, no model) |
| `short_fill.py` | YouTube Short 1, "One-press Fill on a form" (1080 x 1920, about 33 s): story, narration, captions and the build (`python scripts/videos/short_fill.py build`, then `--reuse-recording` to redo the look without filming again) |
| `short_build.py` | What every Short shares: the beats on the clock, the layers, voice and music (every Short opens and closes on the chimes, and the build fails if the finished sound lacks one), the poster and the `.vtt` (the caption track to upload; burned-in captions are off unless `--burn-captions`). Each Short opens with a hook line about the pain, then the feature. `dry` records a still after each beat |
| `chimes.py` | The videos' two chimes, made of the tour's own sound (slidecast's calm bells, kick and reverb, in the bed's key): one struck Cmaj9 chord to open; to close, the tour's falling bells (or `--closing chord`, one low Cmaj7) rung out for 3 s to silence. `python scripts/videos/chimes.py VIDEO.mp4` measures a finished video's; the Short build and `remix.py` fail one that ends abruptly (last 0.3 s above -50 dB), holds its picture more than 1 s after the sound dies away, or whose sound and picture end more than 0.1 s apart |
| `music.py` | The music beds, one named by each video (`bed`, default `upbeat`: slidecast's 124 BPM bed; the others are `beds.py`'s), all in the chimes' key with the speech band carved out, and `tour_mix`: the video's bed heard as a beat (0.5, 9 dB down under the voice, back up in every pause) with the chimes; a mix of known length gets a fitted bed that builds into the closing chord, lands on C with it and fades out. `python scripts/videos/music.py [BED ...]` lists them with their tempo and sound, composing any missing into `~/.cache/jobwatch-videos/music/BED/` |
| `beds.py` | Five more energetic beds, written note by note from slidecast's instruments (no samples): sunrise (house piano, 128), pulse (synth-pop, 120), bounce (disco, 132), anthem (pop anthem, 118), spark (electro, 126); each builds every 8 bars into a C landing, so every one fits the chimes and the closing |
| `end_frame.py` | Does a video end on the right end card: its last frame against the original's (`python scripts/videos/end_frame.py VIDEO ORIGINAL`); `remix.py` fails a remix whose last frame lost the card's details, and the Short build fails an end card missing its tagline, headline, chips or link |
| `mix_levels.py` | The voice against the bed: the bed mixed alone, then the loudness of the voice, of the bed under it and in the pauses, the duck and the voice's margin over the bed (`remix.py --levels`) |
| `remix.py` | A rendered reel's sound mixed again with the current bed and chimes, rendering nothing, to hear a change first; `--tagline` speaks a Short's new closing line over the old end card (its last frame, everything on it), `--bed` picks the music, `--closing` picks the closing chime, `--volume`/`--duck-db` try another bed level, `--levels` measures it (`python scripts/videos/remix.py WORK/reel OUT.mp4`) |
| `sound_probe.py` | Measures a stretch of a video's sound: LUFS, level envelope, key and chord, tempo and beat grid, strikes against it, the hits a listener hears as new events, brightness, ring-out and silent gaps (`python scripts/videos/sound_probe.py VIDEO.mp4 --at 0:8 --at -8:8`) |
| `short_page.py` | The pictures of a Short about jobwatch's own page: the seeded demo on a port of its own, recorded at the card's size with the page zoomed |
| `short_score.py`, `short_resume.py`, `short_prep.py` | Shorts 2 to 4 (fit score and why, tailored resume and the ATS check, interview prep and a mock interview): each one's story, narration and build (`python scripts/videos/short_score.py build`) |
| `short_pip.py` | Short 5, Ask Pip: the button, one question and its canned answer, what the chat reads and where its model runs; captions burned in, the address to get jobwatch on the end card (`python scripts/videos/short_pip.py build`) |
| `short_queue.py` | Short 6, the Apply queue: the order jobs wait in, the four steps for each job, the daily goal (`python scripts/videos/short_queue.py build`) |
| `short_applications.py`, `short_referrals.py`, `short_comps.py`, `short_company.py` | Shorts 7 to 10, one per tab (whose move it is and the next step; people you know and whom to ask; jobs ranked, scored and set against your pay target; one company on one page), each with its designed thumbnail (`python scripts/videos/short_comps.py build`; `NAME_thumbnail.jpg` lands beside the MP4) |
| `short_thumb.py`, `short_thumb.css` | A Short's designed thumbnail: a short bold title, a drawing of the feature, Pip in a fitting pose, the Short's accent colours (Ask Pip keeps its chat) |
| `short_thumb_heroes.py`, `short_thumb_heroes.css` | The drawing of each feature on a thumbnail, in made-up data |
| `short_thumbs.py` | Every Short's thumbnail and the command that redraws them without the videos: `python scripts/videos/short_thumbs.py [NAME ...] [--out DIR]` (default `~/Movies/jobwatch-shorts/<short>_thumbnail.jpg`) |
| `short_record.py` | The Short's pictures: the real extension on the demo form in headless Chromium, the form's tab and the side panel recorded one page each, zoomed in Chrome so the text is drawn at its final size |
| `short_art.py`, `short_art.css` | The Short's background, overlay (headline, address bar, rings, Pip, stickers, captions) and end card, as HTML on the Short's clock |
| `short_layers.py`, `short_layout.py` | Stepping an HTML animation into frames (with alpha) and layering background, recording and overlay with ffmpeg; where everything sits in the 9:16 frame |
| `captions.py` | `NAME.vtt` from the narration and the rendered segments' lengths; run alone it captions videos already rendered, with no re-render (`python scripts/videos/captions.py`, then `publish.py --captions-only`) |

The story follows slidecast's shape, warmed: a silent title card, a warm opening (a bright emoji and a smiling Pip while
the voice sets the context, then one drawn picture per part of the problem; the opening never names jobwatch, and the
story never goes back to the problem after it), "Meet jobwatch. Your job hunt shouldn't be a full-time job." at the turn, the walkthrough with a bridge line before every change of place, and a closing card that
says what to do now and which video is next. Each clip is held as long as its narration. `build.py --keep-as TAG` keeps
the last render as `NAME.old-TAG.mp4` (and its poster and captions) before overwriting it.
slidecast's `Recorder` moves the cursor and fails a scene when a sticky or fixed element is sliced by the frame's edge;
`slidecast check` on each finished video checks the ends. The demo is `scripts/demo/seed.py` (`--more` adds comps,
contacts, interviews and a saved package); the chat's canned reply is `scripts/demo/chat-reply.md`.

Keep demo figures invented: never a real pay figure, employer or place.
