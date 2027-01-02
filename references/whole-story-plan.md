# One whole story plan

For [delegated goals](goal-review.md), resolve the production choices below, show the complete plan, [record the delegated approval](goal-review.md#record-the-decision) and proceed. Keep personal reservations and the user's actual credit and download limits. No implied spending. Follow the goal planning fallback when a manual switch would otherwise interrupt work.

For every new video, Short or long form. Once the user picks the story, Step 2, Step 3 and the plans for Steps 4–8 are one planning stage with **one approval at its end** (user, 2026-12-26). The step numbers stay the same.

An episode already in production keeps its approvals and carries on from where it is. If the user already approved a script or a voice, or asked to approve them separately, keep to that. Never change words they approved while planning: solve it with staging or a silence, or ask. The one approval then covers only what is still open, so leave the rest out of the question.

**Don't stop in between.** When the script is checked, and again when the draft voice is ready, share the file, say that work continues, and keep going. The user can speak up at any time, and hearing the voice early saves replanning. Wait only when:

- the user asked to see the script or hear the voice first, or will record it themselves;
- the recording would cost more than they agreed to, or more than the account has;
- the story needs a decision only they can make;
- Codex needs them to turn on Plan Mode.

Before the approval, build nothing and download no song or model.

## 1. Settle the voice in Step 1

Ask this in the message that confirms the beat table, premise and settings, so it costs no extra stop:

> **Voice:** [last video's narrator] again? A draft recording costs about [n] ElevenLabs credits and you have [n]. I'd use at most [n], including small line fixes.

Read the balance on ElevenLabs first. As a guide, 343 words with performance tags cost 2,613 credits and gave two reads. The yes covers that limit and saving those recordings, for this video only. Never go over it, buy credits or change the plan. If the balance is too low, say so in the same message and ask whether they will add credits or record it themselves. For their own recording, settle every line and silence on the scene page first, because a later change means recording again. Show the checked script with its pauses marked, say you will add only those silences to their take, then wait for the file.

## 2. Write the words and the pictures together

In Step 2 start the [page the user will read](#5-show-it-once) with one part per scene. Write what we see beside the words, not afterwards. Leave the times blank: on seven finished scripts, times guessed from the words alone were up to 35 seconds off.

**Can we film it?** Before the storytelling audit, name each scene's place, who is there, its hardest action, what already exists and what must be built. Then fix the scene on paper if:

- something the viewer must notice has no shot, or two things need noticing at once;
- in a [new video](targets.md#which-videos), a line names something that is not in the picture (`Seen` 1 or 0 in the [cue list](story-and-voice.md#prepare-the-script-for-review));
- an action takes longer than its words and has no silence planned for it;
- people don't fit, can't reach or can't see what they react to;
- a crowd, a creature or a large set is built for one short moment that an existing one could carry. A place we see for two seconds can be a small set for one camera.

A story that [follows a source](story-and-voice.md#follow-what-the-user-gives-you) keeps its events, places and creatures. Solve the problem with staging, or ask.

Write each planned silence into its scene with what the picture does during it. [Count the story](targets.md#when-to-count) and fix each miss or write its reason. Run the [audit](story-and-voice.md#sensblox-storytelling-audit) and the [first 45 seconds check](first-45-seconds.md#check-it) on this draft.

## 3. Record the draft voice

Record only a script whose audit says PASS. Make one recording, choose the better read, open the planned silences, then [align and measure it](story-and-voice.md#voice-and-alignment). Repeat checks 2 and 3 of the first 45 seconds with its real times, while lines can still change. Send the listening copy at its natural pitch with the raised one beside it. Both have the same timing, so either fits the plan.

The draft becomes the final voice when the user approves the plan.

## 4. Plan to words, not seconds

Write the scene page first and settle every line and silence on it. Then write the five [production plans](production-blueprints.md).

- **Keep frame numbers in the Frames columns of plans 4, 7 and 8.** Anywhere else name the shot and the word (“S01, on *tree*”) or count from the start of the shot (`S01+9` is nine frames after S01 begins). Those stay right when the voice changes.
- **Change the voice once.** Collect every line and silence the planning wants changed. Update the script, run the audit again on it, record only the changed lines with the same voice and settings, join, align and measure. Then move the shots:

```sh
python3 "$HOME/.codex/skills/kreelux/scripts/retime_plans.py" --plans-dir 03_plans \
  --old-words 03_audio/take-01-words.json --old-audio "03_audio/take-01.wav" \
  --new-words 03_audio/take-02-words.json --new-audio "03_audio/take-02.wav" --fps 24
```

It finds the same words in the new take and prints every shot's old and new frames. `shorter` and `longer` mark a shot that lost or gained at least a fifth of its time, and `words changed` one with new lines. Look at each: does its action still fit? It also lists lines that still hold old times. Add `--write` to update the Frames columns and the take's file names. Then fix the listed lines, the length in the Locked inputs tables, the scene times and the times in `03_audio/music.json` ([check it again](scene-music.md)). In a new video also correct the times in `03_audio/room.json` and, when words changed, the word numbers in the [cue list](targets.md#tables-to-fill-in). Then [validate again](production-blueprints.md#validate-plans-and-record-approval).

- **Count the plans.** Fill in the [tables of a new video](targets.md#tables-to-fill-in) while writing the plans. `validate_continuity.py` counts them with the rest and stops at a miss that has no reason.

## 5. Show it once

Save `03_plans/Whole story plan.md` for the user, not for a machine: plain words, no IDs, no frame numbers.

```markdown
# [Title]

[The story in three or four sentences, ending included.]

[Length] · [n] scenes · [n] shots · read by [narrator]

## 1. The tree stays up · 0:00–0:09

- **Words:** [every spoken word of this scene, exactly as in the script]
- **What we see:** [the place, who is there and who speaks, what they do, what changes]
- **Camera:** [how the shots show it]
- **Feeling:** [faces, light, and what the viewer should feel]
- **Sound:** [the song or the silence, and sounds that matter]

## Good to know

- **To build:** [new people, places and things. Everything else is reused]
- **Songs:** [each song and runner-up, why, file, source, size. In one line, the recorded sound of each place]
- **Not from your source:** [everything added, or “nothing”. Leave out for an original story]
- **Not reached:** [each target we miss and why, in plain words, or “nothing”]
- **Risks:** [what may not work, and what we'd do instead]
```

`validate_continuity.py` compares the **Words** lines with the script and stops at the first difference, so put no speaker names there. The approval is tied to this page as well as the five plans. Check the page against the plans last. If they disagree, fix whichever is wrong before showing it.

Send one message: the page, the voice to listen to with any failed voice check they must accept, the five titles with your pick, the audit verdict and script score in one line each, the first 45 seconds answers, the song downloads, credits used, and the five technical plans as optional reading. Put a short scene list in the message itself, because the user may be on a phone. For personal approval, end with this question.

> Do you approve the whole plan: script, voice (the natural one, unless you say the higher one), title, plans and song downloads? You can also say what to change.

A yes approves all of it. Record it with the [approval command](production-blueprints.md#validate-plans-and-record-approval), and the script and voice are locked from then on.

## 6. When the user wants a change

- **A picture, place, camera, song, title or the other pitch of the same read.** Change exactly that, follow it through the plans and go on if they approved the rest. Don't ask again, except before downloading a song they haven't seen. For the pitch, change the audio file in the Locked inputs tables and validate with it.
- **A line or a silence.** Change it, record only that line within the credit limit, move the shots, and send the new recording with only the scenes that changed. Ask once.
- **Another read or narrator.** If they named no narrator, offer two or three with their free samples. If the cost passes what is left of the limit, say so in the same message and wait for a yes. Make any line changes first, then record everything once. Move the shots, fix the marked ones and send the recording with what changed. Ask once.
- **The story.** Go back to Step 1 or 2 with [their own words](story-and-voice.md#follow-what-the-user-gives-you). Never patch the old plot.
