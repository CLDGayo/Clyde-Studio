# Story and voice

## Reference channel and settings

Other files link to this table instead of repeating its numbers. [Targets](targets.md) holds the limits that scripts count in every new video, and the [numbers older videos keep](targets.md#older-videos). New Shorts default to the **continuous long take** (`continuous`). Follow the action through each scene, easing closer for reactions and widening for scale. Keep the current voice range for narration and dialogue. Hybrid and film edits remain available by explicit request or for existing approvals. For older episodes approved with `reference`, keep the original long-take voice limits of 180–195 wpm, at most 15 pauses over 0.4 s and a longest pause of 1.2 s. The long-take camera was measured from SensBlox’s *The Ocean Freezes* (`Roblox Second Brain/3D Roblox Shorts/01_formula/The Ocean Freezes reverse-engineering.md`). The **fast-cut profile** (*Fall World*, *The Gods Weapon World*) applies when the user names it. The **ocean profile** (*The Ocean Pulls Back*) applies only when the user names “ocean settings” or “ocean”; if they mention *The Ocean Freezes* or are otherwise ambiguous, ask which profile they mean.

| Setting | Continuous long-take (default) | Hybrid (optional) | Film (optional) | Fast-cut | Ocean (named by the user only; from SensBlox’s *The Ocean Pulls Back*, #1 in `Roblox Second Brain/3D Roblox Shorts/01_formula/SensBlox top ten story study.md`) |
| --- | --- | --- | --- | --- | --- |
| Length | About 2:20 (130–150 s) | Same as long-take | Same as long-take | 2:30 | About 2:15 (125–150 s) |
| Words | About 340–500 at 145–215 wpm. Told by Clyde: about 430–500 at 180–215, about 20 short pauses, and other people speak at most a fifth of the words. Led by [talk between characters](first-45-seconds.md): about 340–370, slower, with more silences where someone reacts. That calm style [keeps the older numbers](targets.md#which-videos) | Same as long-take | Same as long-take | 758–800 (300–325 wpm) | About 430 at 180–205 wpm, easing from about 215 wpm in the intro to about 175 at the ending; median sentence about 5 words, about 30% of 3 words or fewer; at most 15 pauses over 0.4 s, the longest (at most 1.5 s) for the signature sound |
| Shots | About 12, at most 15 cuts; median shot at least 6 s (aim 8–11 s); 4–5 takes of 15 s or more | Continuous route through each scene with selective cutaways. Choose by story beat. | About 40–80, 14–36 cuts a minute, most of them in action; middle shot 1.4–3.2 s with very different lengths: runs of 0.6–2 s and some of 5–10 s | 105–109, averaging 1.376–1.429 s; 34–42 start in the first minute; the 32nd ends at 0:44.300–0:57.500 | About 45 (34–54 cuts, about 19.5/min); median shot 2–3.2 s (aim 2.5 s), mean about 3 s; no take of 15 s or more; the first and last shots are the longest (6–8 s); from the stakes on, shots run about 1–3 s, with short bursts of 0.5–1.8 s shots (about 7 of them) |
| Cuts | Only for a change of place, time of day or height; at least 70% of hard cuts within −0.1 to +0.3 s of a sentence start | Cut into a visible change, then rejoin the action at the current frame. Keep handoffs intact. | On a look, action, hit, light change or finished pose; inserts often | On the beat table | On new information: a new consequence, character, action or place; at least 70% of hard cuts within −0.1 to +0.3 s of a sentence start; in the climax one action line may span 2–3 shots, cut on its keywords; straight cuts only |
| Camera | Moves in at least 95% of frames; push in by default, pull back for scale, roll only on impacts | [Hybrid](hybrid-camera.md) starts near 72% tracking and 28% inserts by screen time. Adjust to the story. | Moves slowly at least 85% of the time; at most one shot in ten completely still, each with its reason in plan 08; every move has a job; no overshoot, and shake only on a vehicle or a hit ([guide](film-camera.md#still-or-moving)) | Per shot | Moves in at least 95% of frames, no shake; the hook is one 6–8 s `path_ride` take; push in on characters and dialogue, `crane`, `pull_back` or `path_ride` for scale, low skims over ground, tracking for climbs; whips only inside a scene |
| Format | 9:16, 1080 × 1920 at constant 24 fps; PNG frames encoded to H.264. Frames = ceil(runtime × fps): 2:20 is 3,360 | Same as long-take | Same as long-take | Same as long-take; 2:30 is 3,600 frames | Same as long-take; 2:16 is 3,264 frames |
| Look | [City Crossing for built settings and Glacial Shore for nature](world-backgrounds.md#primary-visual-references), cinematic lighting, drawn by [Three.js](three-finish.md) | Same as long-take with selective close focus on inserts | Same surfaces, with [film light and focus](film-camera.md#light) and no motion blur | Same as long-take | Same as long-take, with dense set dressing and crowds in most exteriors. Lighting follows story time in up to three phases. |
| Sound | [Songs chosen for what each scene means](scene-music.md), 12 LU under the voice, over recorded room sound that never stops; a planned silence takes away only the music; one swell where the biggest thing appears; sparse SFX; a hard cut within about 1 s of the last word. A calm Short keeps the [older sound](targets.md#older-videos) | Same as long-take | Same as long-take | [Scene music](scene-music.md) with its biggest change at the climax | [Scene music](scene-music.md) to the last frame, with no lift after the last word; a stereo whoosh under the first second; one signature sound in the longest pause, captioned as stretched capitals (`burn_captions.py --sfx`); sparse SFX; a hard cut within about 1 s of the last word |
| `measure_short.py` | `--profile continuous` | `--profile hybrid` | `--profile film` | `--profile fast-cut` | `--profile ocean` |

**All profiles.** Clyde from *My Map Only Shows Lost Things* leads and narrates in the first person. Use the user’s premise when supplied. If they gave something to study or follow, [follow it](#follow-what-the-user-gives-you). Otherwise develop an original premise. Vary the opening sentence to fit the image and Clyde’s voice. Characters are classic R6 blocks on Kreelux’s Blocky rig in the [default Kreelux look](blender.md#default-character-look): modelled clothes and hair, satin toy-plastic finish. Build photoreal scenery, buildings, furnishings, vehicles and props around that cast. Keep both looks in every profile. Render at 1080 × 1920 and 24 fps in [Three.js](three-finish.md), with one shadow key, depth of field and no shake. Only a planned Blender finish uses EEVEE at 8 TAA samples with the `photoreal` look, AgX Medium High Contrast and 180° motion blur (none in film style). Single-word captions cover at least 97% of frames after the first word. The master measures −10 to −11 LUFS (from −12.5 to −9.5 only a warning), LRA at most 2 LU (warn up to 4), true peak −1.0 dBTP or lower.

For an explicit alternate format use the [delivery presets](production-fidelity.md#delivery) across the entire take. Pacing remains independent of the delivery raster.

The table sets production targets for pacing, sound and picture. New videos also meet the [counted targets](targets.md), or say in one line why not. Use the same storytelling principles across all profiles. Keep the approved choices of an episode already in production.

**Confirm the inputs.** “Use defaults” fills open settings from the continuous long-take column and keeps what the user supplied. A story number picks that premise; a delegated premise is yours to choose. If runtime, shot count or shot length conflict, ask which wins. Scale the word count to a custom runtime from the wpm range. Record the profile and values for Steps 2–13. An episode in production keeps its approved profile, timing, frame rate and raster, whichever profile it uses. A direct later-step request uses defaults plus stated values.

## Follow what the user gives you

When the user names or attaches a video, game, show or story and asks you to study it, follow it, base a story on it or make something like it, tell that story. Don't turn it into a different one. “Just follow what I say” (user, 2026-12-24). Where any other rule in the skill about the story, format, cast, places, look, critique or scoring disagrees with this section, this section wins. A loose version needs the user's own words, such as “only use its style”. It then goes through the normal Step 1 with that source as the style reference.

**Start again when the user corrects the story.** If a source arrives after pitching has started, drop those pitches. When the user rejects a story or corrects what it is about, write a fresh one from their own words and carry nothing over unless they ask. On We Woke Up in Steal An Egg the old plot was patched twice and refused twice, and the fresh version was approved at once.

1. **Study all of it.** Take the sources in the order the user gives. Watch a video to its end through timed frames and a transcript. Check a game or another real thing on its own pages or wiki. If you can't open something, say so and ask. Never fill the gap with a guess.
2. **List what is in it.** Save `01_formula/source-list.md`: the premise, the goal, the events in order with times or levels, every character and creature with how it looks and acts, the places, the rules, the running jokes and the ending.
3. **Keep it.** Use the same premise, goal, order of events, creatures, places, rules and ending. A creature keeps its real name, look and behavior. If sources disagree, the user's words win, then the video, then the real game.
4. **Add nothing.** Invent no creature, power, rule, villain, secret, twist, theme or holiday. If the story needs something the video lacks, take it from the real game and list it under “Not in your source”. If the game lacks it too, ask. If the user gives only a game or place with no story, build a simple one from its real goals, creatures, items, places and rules, and show in the match table which ones each event uses.
5. **Fit the length by cutting.** Drop whole events. Keep the ones the ending needs and the reason each kept scene leads to the next. Never swap an event for a new one. If the ending can't fit, ask which part to keep.
6. **Put Clyde in it.** Clyde takes the main role and his family or friends take the roles of ordinary people. Creatures and named game or show characters stay themselves. Use Kreelux's cast style, camera and format. Its realistic surfaces and light go on the source's real shapes and colors, so a blocky world stays blocky. Write new narration and build every model, picture and sound yourself. Never reuse its sentences, footage, voice, music or files. An explicit [1:1 recreation](production-fidelity.md#full-film-reconstruction) keeps its own rules.

**Show the match in Step 1.** Above the beat table put one row per source event: what happens in the source, what happens in ours, and `kept`, `cut` or `changed` with the reason. `kept` means nothing is missing. If part of an event is dropped, write `changed` and say what is gone. Under it write “Not in your source:” and list everything you added, or “nothing”. The user approves this with the beat table.

**Suggest, never apply.** Critics, audits and scores may find a weakness in the source's story. Put the fix under “Ideas that would change it” and use it only after a yes. A weakness the source already has never blocks a PASS. If a name, logo or character design worries you for rights reasons, say so in one line with the official page and ask. Never redesign it quietly.

**Carry the list to the end.** The script, the five plans, the models and the reviews use the same list. Before modeling a creature or place, look at pictures of the real one. Any creature, place, event or key prop on screen that is on neither the list nor the approved table is a mistake to fix, background life included.

## Study the stories

**Skip this section for a story that [follows something the user gave you](#follow-what-the-user-gives-you).**

Do this once in Step 1 **before** offering hooks, outlines or full story batches. On a direct Step 2 start, reuse the recorded comparison or supply it now. For vault access use the project’s Obsidian instructions. Start with the existing studies under `Roblox Second Brain/3D Roblox Shorts/01_formula/`:

- `SensBlox top ten story study.md` compares eight imaginary-world stories and two historical adventures. Read the story table and recurring beats. The imaginary-world group is the closest match to Clyde’s usual stories.
- The [2026-12-15 paired study](#retention-guidance) adds timing evidence and counterexamples. Use its summary below unless a particular comparison needs more detail.
- `The Ocean Freezes reverse-engineering.md` sections 1–5 show how one child’s habit connects a clue, discovery, choice and aftermath. Its timing is an example for the reference profile.

Compare at least three distinct stories with different ways of resolving a question. Include examples beyond the two ocean stories. For the selected pitch, include a comparable lower-viewed story among the examples when available. Identify one thing both do well and one meaningful difference. Reuse the comparison across the batch. For each, identify the opening image, ordinary consequence, personal stake, early detail, later meaning and visible change where supported. A reunion, an act of empathy and a reversal in a friendship can each carry a climax. Distinguish recurring patterns from details unique to a particular Short. Name the examples and give a compact takeaway in the existing beat table notes. Cite the study section or available time, and distinguish study summaries from exact transcripts.

If a saved study is unavailable, use other available transcripts or notes and state gaps. Ask for missing examples only when the comparison cannot be made. Never claim to have watched a video from a summary. From these saved studies carry only the storytelling technique into an original situation with different characters, events, language and resolution. Keep Clyde and the established series cast.

### Retention guidance

The December 15, 2026 study compared ten high-view Shorts with ten distinct lower-viewed Shorts matched by format, duration and publication date. Use the **eight fantasy pairs** for Clyde's usual stories. The two much shorter historical pairs use different pacing. Public views cannot establish retention or causation. These are flexible writing choices for original work, subordinate to the approved profile and story. Source for deeper checks — paired report and scene explorer (local folder, not included) and measurement workbook (local folder, not included). The summary stands alone.

Our own viewer curves outrank this study. Where they disagree, use [the first 45 seconds](first-45-seconds.md).

- **Show the rule.** All eight top fantasies made the premise readable within six seconds. Start with Clyde's voice over an intriguing action, make the premise clear around 3–6s and raise a question by 10s. Show what someone does differently by 15s. Let two or three ordinary adaptations carry the world-building in roughly 15–25s spread across the story, inside scenes about the problem. In one of our Shorts, many viewers left just as it turned from the hook to a tour of the town.
- **Give the detail a second job.** The selected setup appeared by 30s in 8/8 versus 2/8. Counting any clue changes the comparison to 5/8. Aim for a memorable, useful detail by 30s. Give Clyde a specific want, vulnerability or bond by the first third. Make that experience affect his decision. Test what the audience loses if the clue or personal stake disappears.
- **Change the options.** Each group averaged about 5.2s between selected developments. For a 140–150s story, try a change in knowledge, risk, relationship or available action every 4–7s. Inspect gaps above 12s for expressive acting or intentional quiet. Pressure often mounts around 40–55% of runtime. A discovery can answer one question while making the next urgent.
- **Leave time to act.** In 7/8 pairs, the top fantasy left longer between the selected reversal and climax (mean 26.4s vs 14.3s). If the story has a reversal, try placing it around 50–65% with roughly 15–25% of runtime for a choice, resistance and consequence before the decisive moment. A revelation may come later. Allow a compact comic turn or a gradual realization. Never insert a twist, filler or a rescue to meet a range.
- **Prove the ending.** Let the decisive action read around 76–86% when it fits. Make its emotional response visible and leave roughly 7–13s after resolution for a familiar object, relationship or routine to show what changed. The character's fear may remain even as their relationship to it changes.

**Use counterexamples.** In *The Thunder Scares Me* (T10), survival at 17s hints that the threat is misunderstood. Recognition around 62s leads to an action around 86s. *The Frozen Creature* (C10) also uses empathy and a remembered gesture. *The Stone Gives You Animal Powers* (T04, 28s → 83s) and *Your Plushie Comes to Life* (C08, 32s → 100s) both turn an underestimated ability into a rescue. Invent another cause, choice and cost. High view counts do not justify copying that plot.

### Choose distinct premises

For every Step 1 request, including idea-only batches and full stories, [resolve the story format](story-formats.md#choose-the-format) before drafting. Use the strongest fit for a [delegated goal](goal-review.md). For an open personal choice, ask and wait. Honor the requested format, count, theme, setting and tone. When the premise is open, give ten one-line hooks or the requested count. Label each pitch with its primary format beside the working title. Pair it with a striking, filmable situation and a personal question it raises. Keep the answer out of the pitch. When the premise is already chosen, develop it directly.

Before showing a batch, compare the ideas side by side and against recent scripts, story notes and unproduced drafts such as `output/Ten Stories from Clyde.md` when available. Include the way the magic works and who receives the payoff. For example, changing a snowball to a shell while keeping a sound memory for Grandpa may still repeat the same emotional idea. Look at what Clyde wants, who wants something different, what creates the conflict, how the clue pays off and the last image. If swapping the prop and names makes two plots interchangeable, change the cause, decision or outcome in the unapproved draft. Rotate supporting roles for a reason. Keep family or familiar characters when their relationship matters. A new setting alone does not make the same rescue fresh.

If only ideas or stories are requested, deliver those and stop. Defer production decisions such as render fallbacks to production. A pacing profile alone never requires a particular setting. For the selected production story use the existing beat table to show how each event changes the viewer’s understanding or Clyde’s options. Note which early image will return and how it changes. Include approximate timing and the chosen settings for approval. Preserve an approved outline. If the selection is a user-supplied or previously drafted script, check its actual narration in Step 2.

### Critique each premise

In Step 1, read each idea as a first-time viewer. Use the existing SensBlox comparison and originality check. Hide the format label and apply its [story test](story-formats.md#build-the-story). Can the opening image explain the problem? Why does Clyde care? Does the pressure build through his choices? Could the viewer recognize the early clue when it returns? Would the last image feel earned? Judge only what the pitch or outline establishes. Flag an unanswered question as a risk when the evidence is still missing.

Keep the one-line hook intact. Beneath it, show one or two spoiler-free sentences identifying a specific strength, the most consequential weakness or risk, and one filmable fix. For a batch, recommend one idea and explain its advantage using the same criteria. For a supplied or already chosen premise, focus on that story. Respect explicit output limits and locked choices.

**Example critique**

“Clyde’s shadow boarding the bus without him makes the mystery clear at once, but we don’t know why he needs to catch it. Show his little sister saving him a seat as the doors close.”

Carry the main concern into the chosen story’s existing beat-table notes. Point to the beat that addresses it or mark a suggested change to locked material for the user's decision. Keep this qualitative and within the usual Step 1 review. Leave the scored retention review and PASS or REVISE verdict to Step 2.

## Script and cue inventory

### Story formula

Use these questions while writing. They can overlap, recur or be answered in a different order. Let the story determine the number of scenes and revelations within the approved production settings.

- **What makes the first image impossible or intriguing?** Start in the event, with Clyde’s first words and a clear visual promise. In the default profile aim to make the premise readable within about five seconds. A single, understandable rule can reshape an entire town.
- **How have people learned to live with it?** Let viewers discover consequences through routines, objects, jobs or relationships. A detail can be funny now and important later. Spend time on the consequences that affect the plot. Cut unrelated sightseeing.
- **Why does this matter to Clyde?** Give him a specific want, fear, responsibility or difficult relationship. Show what he stands to lose in an ordinary action before the hardest decision. Give the other person an intention of their own. Introduce Clyde naturally through what he does.
- **What does the audience want to find out?** Establish a central question or contradiction. Use the [early detail](#retention-guidance) to give viewers a prediction they can revisit. Give it an immediate purpose and a plausible first interpretation. Answer smaller questions along the way. Each discovery should change the next decision.
- **What changes the meaning of the clue?** Make the later evidence reframe something viewers already saw. Let them recognize the connection. A revelation can concern identity, a motive, a relationship or the world rule. Avoid a last-minute ability, unexplained exception or lecture that hands Clyde the solution.
- **What does Clyde choose, and what changes because of it?** Make the choice specific to his experience. Make clear what he risks, gives up, hopes for or finally understands. Play out its consequence in a filmable action, gesture or exchange. The audience should see why this choice matters even if the physical problem is small.
- **What can we see at the end that could not have happened at the start?** Close the main question and show the changed relationship, behavior, understanding or use of a familiar thing. In a series the answer then opens a bigger question in the last ten seconds, and the last picture is that new thing, the biggest so far, for at least 3 s. A story that stands alone keeps its closed ending, and a quiet final gesture can carry it. Either way something still moves on the last frame, and the film stops within a second of the last word, or about two in a [calm Short](targets.md#older-videos). Keep a final joke only if the emotional moment survives it.

Write in concrete first-person language a child would naturally use. Let humor come from observation, character and consequences. Vary rhythm as wonder turns into tension or tenderness. Never stop the story for a [biography](first-45-seconds.md#write-it). Nicknames, mentors, advice, signs, rescue sequences, countdowns, sound refrains, double twists, public praise, town traditions and time jumps are optional. Never impose a quota of jokes or require a stock opening, cast combination or closing line.

#### Ocean formula

For the named ocean profile, keep the camera ride, tighter cuts, changing pace, sound accent and ending hold from the settings table. Let each cut reveal a consequence, decision or discovery. Give the signature sound a story reason. Choose the personal question, clue and ending from this episode. Avoid recycling the tide, wave, signal or rescue sequence from *The Ocean Pulls Back*. Fast-cut likewise uses its approved pacing with an original beat table.

**Ocean production.** Expect about 3.75× the long-take profile’s cameras, manifest rows, framing and hero checks and picture audits. Steps 6–8 may take roughly 2–3× as long. The two-round repair limit still applies. Use Three.js instancing and distance-based detail, and group shots by Scene Block so cameras share sets. Choose a crowd aerial as `benchmark_shot` (at least 11 frames). Every shot pays a scene setup and first frame. The [forecast for all shots](youtube-packaging.md#render-and-encode-the-short) counts them and must stay under 14,400 s (with about 20 s of loading per shot, roughly 4.1 s per frame on average). Check the densest crowd frame in Three.js before Step 8, run native `inspect` during finishing, and agree a fallback at Step 1 (720 × 1280 upscaled, or 6 samples).

### Give the camera enough to show

For every [new video](targets.md#which-videos). The [limits](targets.md#the-numbers) come from three SensBlox Shorts. A story that [follows a source](#follow-what-the-user-gives-you) or uses real facts keeps its own places, events and creatures: never add one to reach a number, write the reason instead.

- **Show what the voice says.** While a thing is named, that thing is in the picture. If only a part of it or only the speaker is there, give the line its own picture or cut it.
- **Go places.** At least eight, five of them before 0:30 and three of those wide and outdoors. The problem takes us there, so it never becomes a tour. We may see a place for only two seconds: build it small, for one camera, from sets and models we already have. Eight good small views beat fourteen poor ones. In a long take the middle shot still has to last 6 s or more. So when the early places are short, let more than half of the shots run longer than 6 s.
- **Keep bodies busy.** About twelve times a minute someone does something with the body that moves the story, and at least ten times in the film it is Clyde. Once, let eight sentences in a row be action without talk.
- **Change the light.** At least twelve kinds of light, about six changes a minute, none longer than 25 s. Weather, a storm, evening, a cave or a flare all count, and so do a lamp, a TV or an open door in a story that stays in one room. [Weather](world-backgrounds.md#change-the-light-and-the-weather) is ready to use. Once, show one place in four seasons within 3 s, if the story has a reason for it.
- **Pause only when something happens.** Plan about 20 pauses, and write down [what we see](targets.md#tables-to-fill-in) in each one over 0.8 s. The voice, the people and the camera never rest together. A scare or a big reveal may take its time.

### Prepare the script for review

Give each shot a spoken cue, camera move, action, effect and expression. A sentence can span shots. Plan each long take as one camera path past its subjects in narration order. Reframe within that path for expressions and details. Only for an explicitly selected hybrid edit, mark the few reactions or key details that benefit from a closer view and protect handoffs from cuts. In film style split the line into its shots instead, each with one thing to see. Keep a clean narration-only copy for timing, and the same lines as `Script_tagged.md` with ElevenLabs v3 cues such as `[whispers]`. Keep both in sync.

**Build the script cue inventory.** For every thing, place, action and collective reaction the narration says the viewer sees, record the spoken phrase and its visible asset, setting or action, with counts and targets for group cues. Record every audible shout and each visible speaker’s or reactor’s emotional intention. After Step 3, bind these cues to the aligned words in the [integrated production plans](production-blueprints.md). Use this reviewed inventory to require an exact asset and camera witness for every in-range cue before Step 8 execution. [Audit inputs](prepreview-audit.md#plan-and-source-records)

Save it as `02_script/Cue inventory.md`, with the [columns and word numbers that the count reads](targets.md#tables-to-fill-in). Mark `Seen` in every row: 2 when the thing itself is in the picture while we hear about it, 1 when only a part of it or the speaker is there, 0 when it is missing. Name in `Acts` who does something with the body meanwhile, or write `-`. List the places, the kinds of light and the last question in the [story table](targets.md#tables-to-fill-in), then count them:

```sh
python3 "$HOME/.codex/skills/kreelux/scripts/plan_counts.py" story EPISODE --seconds 140
```

In a [new video](targets.md#which-videos) rewrite each line marked 1 or 0 and fix every miss it prints, or write its [reason](targets.md#target-stop-line-and-reason).

**Write Clyde as the protagonist.** His choices drive the turning point and outcome. Preserve user-specified material and flag any conflict with that role. Reuse a returning character when their relationship fits. Use first names on screen ([cast rules](blender.md#cast-and-expressions)).

**Check originality.** For a story that follows a source, check it against the [source list](#follow-what-the-user-gives-you) instead. Otherwise compare the premise, rule and payoff against prior story notes with the vault search. Revise close repeats and flag overlaps in a supplied script.

**Check the tone.** Use the chosen mood, or infer it and state it.

- **Title.** Each of five titles fits the hook and mood. Include a searchable one naming the premise, a curiosity one pointing to a real moment and, for the film, long-take and ocean profiles, about three words plus an emoji compressing the first line. If a title or the script names a real game or brand, read its owner's rules for fan videos before offering titles. If the page won't load, say so and try again before the title is locked. Tell the user what the rules say about names and notices.
- **Script.** Read the opening, turning point and ending aloud for mood. The cues in `Script_tagged.md` carry it too, and its words match the clean script.

Fix mismatches, then run the audit below. In the result, state the tone and how titles, script and cues support it in one sentence. Link the clean script and `Script_tagged.md` separately with the shot breakdown and titles, verify the links, then [go on to the draft voice](whole-story-plan.md#3-record-the-draft-voice) without waiting. For a script-only request, ask what to change.

## SensBlox storytelling audit

**At the end of Step 2, before voice work**, read the clean narration straight through as a first-time viewer. Judge only what the words and planned pictures communicate. An explanation buried in the outline cannot repair a missing setup. Use the Step 1 comparison and the actual story, including its last lines. Keep the audit inside the existing Step 2 review or shot breakdown.

| Check | Evidence to identify in this draft |
| --- | --- |
| Promise and world | The first image, the rule or surprising situation and an ordinary consequence that matters later. Where Step 1 selected a [format](story-formats.md#build-the-story), point to the action that delivers its promise. |
| Personal stakes | What Clyde wants, why it matters to him and what could change for someone else. |
| Curiosity and causality | The question viewers carry, what they might initially believe and the discovery that changes their understanding. Trace how it affects the next action. |
| Fair setup and payoff | Pair a specific early line or visual cue with its later return. Remove the early clue in thought. Does the resolution lose meaning, or could a surprise fact still solve everything? |
| Choice and emotional impact | Identify Clyde’s consequential choice and the reaction it earns. If a stranger could take his place with no loss, strengthen the personal connection. |
| Ending | Point to the final image and the concrete difference from the opening. Remove the last joke in thought. Does the audience still understand what changed? In a series, name the new question and the new thing we see. |
| Shown and counted | For a new video, the misses that `plan_counts.py story` prints, each one fixed or with its reason. |
| Originality and variety | For a story that [follows a source](#follow-what-the-user-gives-you), name anything on neither the source list nor the approved table and remove it. Otherwise name the closest reference and recent Clyde premise available. Explain how the conflict, choice and outcome differ. Check for recycled story structure as well as repeated words. |

In the same pass, [rate the ten script rows](retention-scorecard.md#rating-guide) from these checks and the beat table. Cite the early detail and its new meaning, the decision after the turn and the last image. Mark estimated times. Include the partial result with the existing verdict and link the row evidence. Recheck affected rows on the final draft. Never convert a point threshold into the storytelling verdict.

Before recording the verdict, run the [first 45 seconds check](first-45-seconds.md#check-it) in the same pass.

Record **PASS** or **REVISE**, the clean script path and revision (use `shasum -a 256` on the clean text file), concise line or shot evidence for the checks and any correction. For a chat or anthology draft identify the exact version and story heading. Before recording, compare that story’s narration with the clean text and bind the verdict to that file alone. Include the setup → payoff pair and verdict in the Step 2 response. Editorial PASS leaves script approval with the user, who gives it with the [whole story plan](whole-story-plan.md#5-show-it-once). Use editorial judgment. A high score for timing, word count or camera coverage cannot offset an unearned ending.

If a material check fails, name the earliest missing cause and its effect. Group the fixes in one focused rewrite of the unapproved draft, synchronize clean and tagged scripts, cues and shot notes, then test affected links through the ending. If still unresolved, present the specific story decision for direction. Never silently alter user-locked text. Avoid repeat drafting loops or extra approval stages. Story-only requests end at the requested deliverable.

## Voice and alignment

For a new script, match the **PASS** to the exact clean narration before Step 3, including on direct entry. If absent or changed, run the [storytelling audit](#sensblox-storytelling-audit) on that version before recording. Ignore tag-only changes that leave the spoken words and meaning intact. Reuse the existing user script approval if the text is unchanged. A script revised after its approval needs a new one. Leave earlier approved productions and their recorded takes intact unless a rewrite is requested.

**Voice targets.** Clyde sounds child-like and lively. Emphasis comes from pitch, not loudness. The voice is dry, mono and centered, and stays within about ±1.5 dB across 5 s windows.

**Generate and pitch the narrator.** Generate with ElevenLabs v3; keep the dry original. After assembling retakes, raise the narration’s pitch, starting at **+3 semitones** with tempo preserved, into a review WAV such as `take-02-pitch.wav`. Adjust by ear from the dry original so consonants stay clear. Send the natural pitch of the same take beside the raised one, plan with the natural one and lock the one the user picks in the whole plan approval. The last three locked voices were all at the natural pitch. Use a supplied take as is unless asked.

**Review and align.** Check that the pitched edit keeps the duration, pauses and final syllable. Share it, labeling takes by filename and duration. Record the planned take’s filename, duration and SHA-256 with the timing file. Align that exact recording with the clean script using the [word aligner](../scripts/align_words.py). If you added silences, align the recording from before they went in, move the times by the known edits and check that no word falls inside an added silence. Aligning the padded file stretched 24 words into the gaps. Re-align after any other edit; check coverage, flagged substitutions, and the first and last cues by ear.

```sh
uv run "$HOME/.codex/skills/kreelux/scripts/align_words.py" "03_audio/take-02.wav" \
  --script "02_script/spoken.txt" --output "03_audio/take-02-words.json"
```

Use a fresh output filename. The helper needs FFmpeg and faster-whisper; `--model` takes a cached model.

**Listen across inserted pauses.** Before locking the voice, compare each new join with the dry recording from the last stressed vowel through the next word. A word can end inside the aligner's time box while its final s, z or breath continues beyond it. Listen for a detached consonant after the new silence. If it belongs to the preceding word, leave the sound attached and place the pause in the following quiet interval. Preserve the next onset and recheck the timing map. In Four Beds, both “beds” and “ones” passed word coverage with their endings split. An intact ending followed by a quiet gap needs no change.

**Measure the voice before locking.** With only `--words`, the script checks wpm, pauses over 0.4 s and the longest pause against the profile, and exits 1 on a failure. New videos also have a limit on [how many pauses there are, how long they last together and how many pass 1 s](targets.md#the-numbers). A calm, talk-led Short keeps [the older limits](targets.md#older-videos). The hybrid, continuous and film profiles allow talk-led reads, so compare a narrator-led take with its own numbers in the [table](#reference-channel-and-settings).

```sh
uv run "$HOME/.codex/skills/kreelux/scripts/measure_short.py" \
  --words "03_audio/take-02-words.json" --profile continuous --out "03_audio/take-02-voice.json"
```

If the read is only too fast, set the story pauses and slow the rest evenly at the same pitch before paying for a retake, but ask first if the user supplied the take. One slowed 17% passed and was the one the user chose. Fix any other failure with a retake or trim. Then align it (added silences as above), measure and share the new file. If the user wants the slower or fuller take, show the exact numbers and ask in the whole plan message whether to accept them, because after animation the voice can't change. Log the accepted check names and values. My Family Has Never Played was only asked after its final render. Use `--profile continuous`, `--profile film`, `--profile fast-cut` or `--profile ocean` for those styles. In-flight episodes use their approved profile or `--profile none`.

### Measure story timing

Reuse the word alignment and duration. Once per take, calculate pace for 0–10%, 10–35%, 35–70%, 70–90% and 90–100% of the full runtime by word onset. The top fantasy mean fell from about 215 to 181 wpm. All eight slowed in the ending, as did seven comparisons. Favor clarity on the last line. Use the selected profile for overall pace. The study's 204 wpm mean and faster editing are context, never automatic replacements for the reference settings.

Run [retention_score.py](../scripts/retention_score.py) from the episode folder. Replace the example path and numbers with this take's actual values. Use full seconds or the exact `duration_seconds` fraction from an existing matching receipt. For `--events` supply chronological seconds of meaningful developments, including internal changes within a shot. Omit it if a full beat list is unavailable. Supply `--turn` and `--climax` together only when both apply.

```sh
python3 "$HOME/.codex/skills/kreelux/scripts/retention_score.py" pace \
  "03_audio/take-02-words.json" --seconds 145 --turn 85 --climax 116
```

Keep the compact result with the existing take or cue notes. Inspect highlighted intervals at playback. These diagnostics do not trigger retakes. Preserve the separate mandatory `measure_short.py` checks and the locked narration.

Once the draft take is aligned and measured, follow the [single Plan Mode session for Steps 4–8](production-blueprints.md#one-planning-session) before Step 4. Reuse an existing verified approval on resume.
