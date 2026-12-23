# Coaching without running scripts

For chat apps and any agent that cannot run code. The golfer supplies still pictures, and you read them.

## Contents
1. What to ask for
2. Getting stills from a video
3. Photos
4. Scores by hand
5. Remembering the golfer

## 1. What to ask for

Six to eight stills from **one swing**, in order, all from the same clip:

| # | Moment | How the golfer finds it |
|---|---|---|
| 1 | Address | Just before the club moves |
| 2 | Takeaway | Club level with the ground going back |
| 3 | Top | Hands stop going back |
| 4 | Early downswing | Lead arm level with the ground coming down |
| 5 | Just before impact | Hands near the trail thigh, ball still there |
| 6 | Impact | Club at the ball |
| 7 | Just after | Both arms long |
| 8 | Finish | Holding the pose |

If that is too much, ask for four: address, top, impact, finish. Also ask for the club, the camera angle and where the ball went.

Then use `swing-check.md` from section 3 on. Number the pictures in the order they came, and cite them ("picture 3"). Check each one shows what the golfer says it does. In the answer, write "read from 6 stills you sent". Without the clip you cannot give tempo.

Did they send the video itself? Say plainly whether you could open it. If you could, use it only to find the moments, and still ask for stills of anything you want to judge.

## 2. Getting stills from a video

Send the golfer the one that fits.

**iPhone, iOS 27 or later**
1. Open the clip in Photos and pause it.
2. Drag along the strip at the bottom to the moment you want.
3. Tap the ••• button, then **Save Video Frame as Photo**.
4. Repeat for each moment, then send the photos in order.

**Older iPhone, or Android**
1. Open the clip and pause it.
2. Drag slowly along the strip to the moment you want. Tap the picture once if buttons cover it.
3. Take a screenshot. Repeat for each moment.

**Computer with ffmpeg.** One line gives 24 pictures from a two-second stretch. Change `3.0` to the second the swing starts, and send the best eight:

```bash
ffmpeg -ss 3.0 -t 2 -i swing.mov -vf "fps=12,scale=-2:1280" swing_%02d.jpg
```

Clips filmed in slow-mo give the sharpest stills. Send `swing-check.md` section 9 for next time.

## 3. Photos

Some chat apps refuse iPhone HEIC photos. A screenshot of the photo always works, and it leaves out the location data stored in the original. To take JPGs from now on: Settings > Camera > Formats > Most Compatible.

## 4. Scores by hand

Ask for screenshots of the score history in the GHIN app or on ghin.com, or a pasted list.

1. List the rounds you read: date, course, score, differential. Say how many you read and which were unclear. Let the golfer correct them.
2. Use the **Handicap Index shown in GHIN**. Do not work it out yourself unless you have 20 differentials. Then it is the average of the lowest 8, before caps.
3. Give the average score for the last 5 and the last 10, with the count. Do not mix 9-hole and 18-hole rounds. Show the sum so it can be checked.
4. Compare differentials, not raw scores, across courses.
5. Typical minus good: average of all the differentials minus the average of the best 8 of 20. A big gap means consistency is the job.
6. Fewer than 3 rounds: not enough yet. A change of a stroke or so over 5 rounds is usually noise.

Then go to `diagnosis.md`. Skip the leak ranking, which needs the script. Hole stats can still be averaged per round if the golfer sends them.

## 5. Remembering the golfer

If nothing you write is kept between chats, finish each session with two blocks the golfer can copy: the full updated profile (`golfer-profile-template.md`) and the new log entry (`session-log-template.md`). Ask them to save both as text and paste or upload them next time. In an app with projects, they can keep them in the project's files.
