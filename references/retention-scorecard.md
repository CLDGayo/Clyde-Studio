# Kreelux 100-point retention scorecard

Use this editorial rubric to explain what earns the viewer's next few seconds. Audience retention remains unknown without authorized analytics. Points measure evidence in this version of the story. They never certify a cut, predict a percentage watched, trigger a repair or add an approval.

## When to score

- **Step 2, script.** In the existing storytelling audit, rate the ten story rows using line IDs and planned pictures. Treat timings and judgments about what a viewer could infer as provisional. Keep the five playback rows blank. Report earned and assessed points (up to 74), the setup → choice → payoff and the most useful change. Record the separate storytelling PASS or REVISE against the clean text hash. Reuse evidence across those checks. Only the existing storytelling audit governs readiness to record.
- **Steps 3–8.** Update cue times from the draft voice and carry them into the five plans. Do not score shots, interrupt animation, request another plan or fix clips for points.
- **Steps 9–11.** Show the entire narrated review movie first. After the personal or [delegated assessment](goal-review.md), use the reviewer’s observations to prioritize the existing review. At Step 11 judge the story again from what actually reads at speed and rate the five playback rows with the same revision's evidence. Reuse planned cues, playback notes and measurements. Keep missing evidence unrated. Report the strongest moment, the largest supported weakness with a timestamp and any unresolved critical row. No extra screening, render or repair round for scoring.
- **Steps 12–13.** Save the Step 11 result in the existing record. If the final mix or captions were unavailable, complete or revise affected rows using the approved delivery encode at Step 13. Log the delivery result separately against its revision. Keep earlier records intact. On resume reuse matching evidence, revisit only changed or dependent rows and preserve existing approvals. Never backfill a score by guessing.

## Rating guide

Use the IDs in the first column. **E** means editorial judgment. **Both** means a timing, coverage or technical check plus editorial judgment. An automated flag alone cannot decide a rating. Give each rated row one concise line, shot, timestamp or report reference in the existing audit or review log. Describe missing evidence as unknown. If a row has mixed evidence, use warning unless a failure condition applies.

| ID and criterion | Points | Review | Pass | Warning | Fail |
|---|---:|---|---|---|---|
| `hook` Opening hook | 10 | Both | Image and voice start together. The anomaly reads by 6s. | Clear by 10s or weak first frame. | No identifiable promise by 10s. |
| `world` World-building | 6 | E | Two everyday adaptations show the rule. One matters later. | One effective demonstration. | Contradictory or explained only. |
| `storytelling` Storytelling | 9 | E | The incident, choice and outcome form a clear causal chain. | One weak transition. | Core cause missing. |
| `curiosity` Curiosity | 8 | Both | Question by 10s, later discovery and identifiable main answer. | Question with weak development. | Central question never matters. |
| `character` Character development | 7 | E | Want and potential loss clear by first third. Clyde makes a consequential choice. | Only stake or agency reads. | Interchangeable lead. |
| `emotion` Emotional engagement | 8 | E | Vulnerability or a bond changes a decision and earns a visible response. | Feeling stated without response. | No personal cost or feeling. |
| `progression` Narrative progression | 8 | Both | Pressure changes by the middle. Each gap over 12s has an intentional hold or readable action. | One unexplained lull. | Repeated static exposition. |
| `payoff` Foreshadowing and payoff | 9 | Both | Visible clue returns with changed meaning and supports the outcome. | Late or underused clue. | Unsupported solution. |
| `ending` Ending satisfaction | 5 | E | Core question answered. Last image shows a changed state and still moves. In a series it opens a bigger question. | Exposition alone resolves it. | Core question accidentally left open. |
| `originality` Originality | 4 | E | Independent premise, world, character roles and solution compared with references and recent stories. Keep the series cast. For a story that [follows a source](story-and-voice.md#follow-what-the-user-gives-you), likeness to it is the goal: pass when the narration, pictures and sound are our own and nothing outside the source was added. | Familiar combination needs a different choice or cost. | Distinctive sequence or borrowed expression repeated. |
| `visual` Visual engagement | 6 | Both | Three long passages each reveal a focal detail or justify a pause. | One passage lacks purpose. | Two or more unmotivated stretches. |
| `camera` Cinematography | 5 | Both | Spatial orientation, scale change and hero cue visibility all read. | One ambiguous angle. | Action obscured or disorienting. |
| `animation` Animation | 6 | Both | Contact, weight and reactions read at speed on three critical cues. | One minor drift. | Important action physically unreadable. |
| `narration` Narration | 5 | Both | Approved profile, intelligible key lines and purposeful opening and closing pace. | One rushed section. | Meaning lost to speed or gaps. |
| `audio` Audio design | 4 | Both | Clear speech, motivated accents, safe peaks, legible synchronized captions. | One distracting mix or text issue. | Clipping or masked information. |

## Counted rows

A [new video](targets.md#which-videos) has four rows that are counted, not judged: words whose thing is in the picture, places, actions a minute and the share of talk. They carry no points. A [missed one](targets.md#target-stop-line-and-reason) without a reason keeps the verdict at a warning at best. `plan_counts.py` writes them and `--counts` sets them beside the score. An older video or a calm Short has no counts, so leave out `--counts`.

```sh
python3 scripts/plan_counts.py story EPISODE --seconds 140 --json EPISODE/qa/story_counts.json
printf '%s\n' '{"hook":"pass","payoff":"warning","audio":null}' | \
  python3 scripts/retention_score.py script --revision example-draft --counts EPISODE/qa/story_counts.json
```

## Calculate and report

Use [retention_score.py](../scripts/retention_score.py) with the actual revision and rated rows. Pass earns full weight, warning earns half, fail earns zero. Omitted or null rows have no weight. With less than 100 assessed points show **partial, earned/assessed**, state what remains and flag any known critical failure. Never scale a partial result to 100.

With all 15 rows rated, **fail** below 70 or for any failure in storytelling, ending or originality. Otherwise **warning** below 85 or for any other failed row. **Pass** at 85 or above with no failures. Keep this result separate from the mandatory story audit and production checks. A creative exception can remain documented. A technical violation follows its existing rule regardless of the score.

Example from the skill directory, illustrating partial arithmetic only. Substitute the script SHA-256 or use `cut --revision` with a unique take and revision identifier. Supply all supported rows as one JSON object.

```sh
printf '%s\n' '{"hook":"pass","payoff":"warning","audio":null}' | \
  python3 scripts/retention_score.py script --revision example-draft
```

This returns 14.5 of 19 assessed points and a null total. Save the JSON with the evidence references in the existing review. For a complete card present the total, verdict, concise row breakdown or link to it, and one concrete recommendation. For a score-only request, evaluate the supplied material and stop. Do not start production.
