# Recognition accuracy: how the matching was tuned

Measured on **40 real clips of two signers**: 24 laptop-webcam clips (640×480,
one signer) and 16 phone clips held upright (474×850, another signer, standing
further away). Signs: hello, alright, thank you, good morning.
Re-run any time with `python cloud/tune.py` (see the bottom of this page).

## What was wrong

The first cloud version compared raw screen coordinates. That works while the
camera and the person stay put, but breaks when anything changes:

| Test (each clip recognized against the others) | Old matching |
|---|---|
| Same signer, same camera | 75% |
| Other signer, phone upright vs laptop | **29–44%** |

Two causes: the coordinates depend on where and how big the person is in the
picture, and a phone held upright stores y as a fraction of a tall picture, so
the same movement looks 2.4× shorter vertically than on a laptop.

## What changed (metric 2, `cloud/api/_core.py`)

1. **Body-relative units.** Every frame is centred on the shoulders and divided
   by the shoulder width, so distance from the camera and position in the
   picture no longer matter.
2. **Video shape.** The browser now sends the camera's width/height with every
   clip, and y is converted into the same units as x. For older examples the
   shape is estimated from body proportions (shoulder width ÷ nose-to-shoulder
   height ≈ 1.66 for adults); on the test clips the estimate was within 3%.
3. **Three separate comparisons:** arm pose (nose, elbows, wrists, the pose
   model's finger points), each hand's position relative to the shoulders, and
   each hand's shape relative to its wrist and size. Weights 1.0 / 0.5 / 0.5,
   2D only (MediaPipe depth was noise), face expressions left out.
4. **Closest 2 examples** score a sign instead of 3: robust to one odd take
   without diluting a sign taught three times.
5. **New cut-offs** from the measured distances: accept below 0.45 with a lead
   of 0.08 over the runner-up; ask "Was this X?" below 0.80; otherwise not
   recognized. The gate's limits were rescaled the same way.

Tried and dropped: trimming rest frames at both ends (hurt), 3D coordinates
(hurt), face expressions (no effect), mirroring (no effect on these clips).

## Results

| Test | Old | New |
|---|---|---|
| Same signer (pooled, leave-one-out) | 75% | **88%** |
| New signer, signs taught only by the other person | 29–44% | **54–81%** |
| Untaught sign wrongly accepted | 75% | **12%** (78% asked, 10% refused) |

The remaining errors are *good morning* vs *hello* (both salutes, only three
clips of good morning). A sign taught only by someone else usually lands in the
"Was this X?" band: tapping **Yes** saves the clip as the signer's own example,
and from then on it is a confident match.

## Rest frames and the INCLUDE reference set

Clips often start and end with the arms down. Those frames are now ignored on
both sides (`active_span` in `_core.py`: a frame is "rest" when every tracked
wrist hangs more than 1.5 shoulder widths below the shoulder line). On the
INCLUDE greetings this took leave-one-out accuracy from 91% to 96%, and a
close-up webcam clip now matches a full-body reference video (alright 6/6,
thank you 8/8 on real clips).

`cloud/import_include.py` turns the public INCLUDE dataset (110 signs, 954
videos, several signers, CC-BY-4.0) into a shared starting vocabulary. Features
are taken in two passes: the whole video first, then 16 frames inside the part
where the hands are up. 772 videos pass the quality gate (the rest have the
hands tracked in under 60% of frames); 104 signs end up with 3+ examples.

Measured on those 772 clips, each against all the others (different signers,
108 signs): **71% top-1, 2.5% wrong accepts**; most misses are "asked" rather
than wrong. The everyday words are strong: hello 15/15, thank you 20/20,
alright 18/18, good 21/21, I 20/21, how are you 18/18, mother 16/16, house 14/14.
Pairs that differ only by hand shape (bad/good, boy/girl) are the weak spot;
weighting hand shape higher did not help because the dataset's signers stand
far from the camera, so finger positions are noisy there.

For a teammate this means: a word they have never taught is usually asked about
("Was this HELLO?"); one **Yes** stores their own take, after which their own
examples are the closest and the match is confident.

## Keep measuring as the team grows

```bash
python cloud/tune.py --supabase https://xxxx.supabase.co      # asks for the secret key
python cloud/tune.py --folder data/training_samples/default   # old-engine folders
```

It reports per-sign accuracy, how a new signer fares on others' signs, how
often an untaught sign is accepted, and suggested cut-offs. It also warns when
two names are probably the same sign ("thankyou" / "thank you"): examples only
pool together under the same name, so teammates should pick the name from the
list when teaching.

## Live (continuous) mode

`cloud/public/js/live.js` watches the camera at about 8–10 frames per second.
A sign starts when the hands are visible and moving for 0.18 s, and ends after
a 0.45 s pause, when the hands leave, or at 3.2 s. Each segment (resampled to
12 frames) goes through the same recognition. Short twitches (< 0.55 s) and
segments with hands visible in under half the frames are dropped.
