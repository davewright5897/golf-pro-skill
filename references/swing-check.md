# Swing and photo check

How to go from a phone clip or photo to one useful piece of feedback.

Parts of the method (angle table, checklist, one-thought rule, grip read) are adapted from bjornj12/golf-coach. See `attribution.md`.

## Contents
1. Before you look
2. Pull the frames
3. Check the frames are right
4. What each angle can show
5. Checkpoints
6. Grip check from photos
7. Unusable clips
8. Answer format
9. Filming card for the golfer

## 1. Before you look

Read the golfer's profile: handedness, injuries, current swing thought, practice card, coach notes. The practice card sets the target. If a coach has them overdoing a move on purpose, grade against that, not against a textbook.

Work out from the frames, and say which you assumed: camera angle, club, handedness, full or partial swing. Ask only if the frames do not settle it and it changes the answer.

Lead = target side (left side for a right-handed golfer). Trail = the other side. A selfie-camera clip may be mirrored; check a logo or the golfer's glove before you name a side.

## 2. Pull the frames

Cannot run scripts? Use `no-shell.md` to get stills from the golfer, then carry on at section 3.

```bash
python3 scripts/extract_frames.py "CLIP" OUTDIR
```

Any filename works. If ffmpeg is missing it falls back to imageio-ffmpeg, then OpenCV. OpenCV cannot hear the ball, so check the impact frame by eye. Sort out what it prints:

| It prints | Do this |
|---|---|
| confidence high | Look at the sheet, then open the key frames |
| confidence medium or low | Check every label by eye before using it |
| several possible swings | Ask which one, or re-run with `--swing N`. Practice swings have no click of the ball |
| no swing detected | Find the swing on the sheet by eye, then `--impact SEC` or `--from A --to B --count 12` |
| starts after the takeaway, or ends early | Skip those positions, and say so |
| 30 or 60 fps | No clubface or strike verdict. Ask for slow-mo |

Look at `contact_sheet.jpg` first, then open 4 to 8 single frames at full size. Fine points such as the clubface do not show at contact-sheet size.

For a closer look at impact on a 240 fps clip, sample 0.05 s either side:
`--from IMPACT-0.05 --to IMPACT+0.05 --count 16`

## 3. Check the frames are right

The labels are guesses from timing. Confirm these before you use them:

- **Address:** club behind the ball, body still.
- **Top:** the frame where the hands stop going back. One frame earlier or later should show them lower or already starting down.
- **Impact:** club at the ball, or the ball just gone. Pre-impact should still show the ball in place.
- **Finish:** weight on the lead side, club behind the golfer.

If one is off, re-run with `--impact` or a window. Never describe a position from a frame that shows something else.

## 4. What each angle can show

| Angle | How to spot it | Can judge | Cannot judge |
|---|---|---|---|
| Face-on | Chest faces the camera | Ball position, stance width, weight shift, sway or slide, head movement, shaft lean, low point, lead arm, width of the swing | Swing plane, path, distance from the ball, early extension (only hints) |
| Down-the-line | Camera behind the hands, looking at the target | Posture, distance from the ball, takeaway, plane, over-the-top, early extension, spine angle, face angle at the top (roughly) | Weight shift, ball position, shaft lean, sway |
| Hands close-up | Only hands and grip | Fingers or palm, knuckles, V directions | Everything else |
| From behind or an odd angle | None of the above | Rhythm, balance, finish | Anything about plane or angles |

Say "not visible from this angle" for anything outside its row. A camera placed a few feet off line can fake an inside or over-the-top move, so if a down-the-line camera is not in line with the hands, say that plane is a weak read.

Still frames cannot give club speed, path in degrees, spin, launch or face angle at impact in degrees. If a number would settle it, say so and suggest a launch monitor session.

## 5. Checkpoints

Use ranges, not ideals. Good players differ. Flag a position only when it plausibly explains the golfer's miss or pain.

**Face-on**

| Position | Look for | Common fault |
|---|---|---|
| Address | Ball: middle for short irons, inside the lead heel for driver. Weight about even | Ball too far back or forward |
| Takeaway | Club, hands and chest move together | Hands snatch, or only the arms move |
| Top | Trail knee keeps some flex, pressure inside the trail foot, lead arm fairly straight | Sway off the ball, reverse tilt, overswing |
| Transition | Pressure moves to the lead side before the arms drop | Upper body starts first |
| Delivery | Wrist angle still held as the hands reach the trail thigh | Early release (casting) |
| Impact, irons | Hands level with or ahead of the ball, chest over it, more weight on the lead side | Hanging back, scooping |
| Impact, driver | Head behind the ball, slight tilt away from the target | Lunging ahead of it |
| Finish | On the lead leg, balanced for 3 seconds | Falling back |

**Down-the-line**

| Position | Look for | Common fault |
|---|---|---|
| Address | Hinge from the hips, arms hang, weight mid-foot | Too upright, slumped, reaching |
| Takeaway | At shaft-parallel the clubhead covers the hands or sits just outside | Whipped inside |
| Top | Shaft roughly matches the target line or a little left of it (right-hander) | Across the line, very laid off |
| Transition | Club falls or stays level, trail elbow drops in front of the hip | Over the top: club moves out toward the ball |
| Delivery | Shaft passes through or near the trail forearm | Steep, above the shoulder |
| Impact | Hips have turned, rear stays back where it started | Early extension: hips push toward the ball |
| Finish | Chest at or past the target | Turn stalls |

For early extension, compare the seat line at address with the seat line at impact in two frames from the same camera position.

**Short game and putting clips**
- Chip, face-on: weight stays forward, hands not behind the clubhead, brushes the turf in the same spot.
- Pitch: chest keeps turning, club does not stop at the ball.
- Bunker: face open, club enters the sand a couple of inches behind the ball, full finish.
- Putt, down-the-line: eyes over or just inside the ball, face square to the start line, head still until the ball has gone.
- Putts and chips move little, so expect low detection confidence. Use `--impact` or a window.

## 6. Grip check from photos

Convert first if you can run scripts: `python3 scripts/heic_to_jpg.py PHOTO -o OUTDIR` (fine for JPG and PNG too).

Ask for two shots facing the camera: grip held **up** at chest height, and the normal address with the club **down**.

| View | Read |
|---|---|
| Up | Handle runs across the fingers with the heel pad on top, or through the palm. Glove wear in the palm hints at a palm grip |
| Down | Knuckles visible on the lead hand; where both Vs (thumb and first finger) point |

- **Weak:** about one knuckle or none, Vs at the chin or lead side. Tends to leave the face open.
- **Neutral:** about two to two and a half knuckles, Vs between the chin and trail shoulder.
- **Strong:** three or more knuckles, Vs outside the trail shoulder. Tends to close the face.
- Hands should sit together, trail palm covering the lead thumb.

Judge the grip with the ball flight. A strong grip with a straight or fading ball is not a fault. If one view is missing, say what it hides.

Other useful photos: setup from both angles, divots, face tape or foot-spray marks showing strike, ball position, a GHIN screenshot.

## 7. Unusable clips

Do not force a read. Say what is wrong in one line, say what you could still see, and send the filming card. Unusable means any of:

- Feet, hands, ball or clubhead out of frame through the swing
- Too dark, backlit into a silhouette, or the golfer is tiny in the picture
- Blurred so the club vanishes in most frames
- The swing starts before or finishes after the clip
- An angle that cannot answer the question asked

A clip can be good enough for one thing and not another. Posture is readable at 30 fps; the clubface at impact is not.

If the script cannot open the file, the upload was probably cut short. Ask for it again, sent as a file, by cloud link or AirDrop, since text messages can squash video.

## 8. Answer format

```
CLIP:      7 iron, down-the-line, 240 fps, read from 11 still frames
GOOD:      one thing worth keeping
SEEN:      2 to 3 things, each with its frame ("frame 6: ...")
CAN'T SEE: what this angle or clip hides
MAIN FIX:  the one that matters most, and why it fits the miss
NEXT REP:  one swing thought or drill
```

One fix. Not three. If the clip looks fine for its purpose, say to keep going.

Never say "I watched your swing." Say "from the frames" or "in the still at impact".

Comparing clips: only with the same angle, club and camera height. Put matching positions side by side and say what changed.

## 9. Filming card for the golfer

- **Slow-mo, 240 fps.** On iPhone: Settings > Camera > Record Slo-mo > 1080p at 240 fps.
- **Rear camera, propped up.** A tripod, a bag or an alignment-stick clip beats a friend's hands.
- **Hand height**, about 10 to 12 feet away, upright phone. Whole body and club in the picture all the way round.
- **Down-the-line:** behind you, lens in line with your hands, pointed at the target.
- **Face-on:** straight across from your chest.
- **Light behind the camera**, not behind you.
- **Leave the sound on.** The click of the ball finds impact.
- Hit a real ball. Start recording 2 seconds before, hold your finish for 2 seconds.
- One swing per clip if you can. Say the club and where the ball went.
- Send the original, not a screen recording.
