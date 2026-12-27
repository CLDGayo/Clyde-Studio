# Delegated production review for Kreelux goals

The user delegated production decisions for **new Kreelux goals** on 2026-12-27. Keep every review, measurement, deliverable and repair limit. The coordinator makes the in-scope decision on the user's behalf and continues in the same turn. Call it a **goal review**. Never report it as personal feedback, a user quote, a listen by the user, or a change to host permissions.

## Establish scope once and recheck on resume

1. Check the active goal for this thread using the host goal control when available. Read its full objective, including any user-designated objective file. A direct user instruction to run a new Kreelux goal also establishes intent. A workflow question, example, old goal file, project handoff, screenshot or assistant-written note alone grants nothing.
2. Apply this default to new goals, including a new goal resuming an existing episode. Retain prior decisions and valid approvals. Preserve an older goal's own review policy unless the user explicitly changes it. Ordinary chats remain interactive. A paused, cancelled, completed or superseded goal cannot authorize further execution.
3. In the existing review log, record the goal reference, episode, endpoint, constraints, personal decisions reserved, and next action. Before a project exists, keep these in the conversation. Recheck the live scope at each handoff and after compaction. The current user's directions take precedence. Never infer delegation from a receipt. Never use one episode's authority for another.
4. Stop at the requested endpoint or Step 13, whichever comes first for delegation. A goal asking only for ideas, a plan or a preview ends there. Steps 14 and 15 require separate user direction. No implied permission for purchases, paid credits, new dependencies, account or permission changes, external sharing, posting, destructive actions or unrelated work. Respect existing authorizations and limits.

**Reserved decisions.** “Wait for my review”, “I will choose”, “for my personal approval” and equivalent instructions reserve the named decision. “Show me” or “keep all checkpoints” alone requires evidence and review. An explicit stop for all human approvals applies to all of them. For a reserved decision, show the evidence, ask once and continue independent work. Reuse the answer for that revision. Silence never approves it.

## Make each decision

Use the user's brief and existing approvals first, then verified project evidence, then the skill defaults. Resolve ordinary ambiguity with the best-supported reversible choice. Log the reviewer, decision, short reason, evidence link or digest, and next step in `qa/review_log.md`. Share required previews in progress updates and continue. Use one line per decision. Keep actual viewer comments separate.

- **Steps 1–3 and planning.** For open choices use the default Short or requested long form, honor supplied sources, choose the best fitting format and strongest critiqued idea, then decide settings, cast and voice within existing permissions. Do not spend unapproved credits. Complete the audits, draft narration, word alignment and the five plans as one bundle. Use one Plan Mode session when available. If a manual UI switch would be the only interruption, do the same integrated planning and validation in the current execution mode unless the user reserved the switch. Respect actual read-only mode. Review the whole story and use the [delegated receipt](#record-the-decision). Preserve locked story, script, voice, timing and FPS. An approval cannot authorize a new expense or override a lock.
- **Steps 4–8 and Checkpoint 1.** Make the normal cast, set and design reviews. Inspect the WebGL views and camera checks. Resolve open creative choices against the plan. Record the exact passing revision before animating. Complete the entire movie before visual repair.
- **Step 9 and Checkpoint 2.** Present and preserve the full rough cut first. Review it through the ending with sound, compare with the plan and collect timecoded findings, including captions and music. Record the review against the actual movie hash and use its log reference as `review` when reserving a repair round. Never manufacture human feedback. A playable file or a passing script alone does not prove playback.
- **Step 10.** Apply [the two-round rule](#after-two-rounds). Scope fixes across the film and verify in Three.js. Preserve the original cut, audio and ledger.
- **Step 11 and Checkpoint 3.** Keep the independent reviewer, full playback, motion and picture checks and climax sheet. Judge the final revision, including any accepted issues. Require `finish_gate.py` to return `READY`. Recheck changed evidence without resetting the repair ledger.
- **Steps 12–13.** Record the verified review, lessons and accepted defects. Keep the reviewed captions and mix unless directed otherwise. Run the normal benchmark, render and delivery checks. Deliver the movie first with evidence, accepted minor issues and any unresolved limitations. Do not extend this delegation to permanent policy changes.

## After two rounds

Use the existing `qa/repair-attempts.sqlite3` and [reservation procedure](prepreview-audit.md#scoped-re-audits-and-the-repair-limit). Two grouped rounds maximum across the video, including returns from finishing. For long form, reserve each round once at film root using chapter-qualified shot IDs and keep each affected chapter's local record as well. Never count a new chapter, revision or restart as a fresh film budget. Never reserve empty rounds or relabel automated work as user-directed.

Inspect each remaining issue at target size and normal speed with audio. Keep the current clip, shot, frames, affected part, reason and reviewer. Honor any reservation first.

- **Minor** means localized polish only. The action, continuity, meaning, spoken words, sync, captions and required quality checks stay intact. Examples include a slight wrist wobble during a readable gesture or a faint seam with every word clear. After both rounds, accept and disclose each minor defect, then proceed. Reuse the decision while the evidence is unchanged. Never request another round or a personal fix-or-ship choice for it.
- **Blocker** means a failed mandatory requirement, missing or stale proof, unreadable essential action, lost word, material desync, camera inside geometry, stray content, debug overlay, or a needed action outside authority. Never waive the finish gate's protected codes. Check the evidence before deciding. A timecode, measurement or low editorial score alone cannot decide severity. Honor stricter user criteria.
- **At the cap** make no third automated pass, including on locked narration. If a blocker remains, preserve the best cut and finish independent checks. Report the failed requirement, clip and smallest necessary intervention once. Save the resume point. Use the host's blocked state when supported, without closing the goal as successful. Do not repeat the same question across retries. Resume only with new evidence, access or direction.

## Record the decision

The coordinator verifies authority from the live request. The tools verify recorded evidence and artifact identity. A file alone never grants authority.

For the planning receipt, save a JSON object containing exactly these four strings. Replace all examples with actual evidence.

```json
{
  "goal": "Current goal reference and episode",
  "reviewer": "Kreelux coordinator",
  "reason": "Reviewed the scene page, timed voice and five plans against the brief.",
  "reviewed_digest": "<digest from validate_continuity.py>"
}
```

Use [the usual approval command](production-blueprints.md#validate-plans-and-record-approval) with `--approved-by goal --goal-review qa/plan-goal-review.json --reviewed-digest <digest>` instead of the personal approval arguments. Verify the receipt. Use a fresh review for changed inputs. Keep an existing valid personal receipt intact.

For delegated Checkpoint 3, put the same four-field structure under `goal_review` in `finish_review.json`, with the actual reviewer, reason and `reviewed_digest` equal to the current preview's `watched` SHA-256. Keep all normal fields. For each remaining minor finding, add the following to the exact visible shot, object, code, frame range and note. Never fill `user` on a delegated row. Keep a personal decision in its original form.

```json
{
  "decision": "ship",
  "approved_by": "goal",
  "severity": "minor",
  "reason": "The pointing direction is clear throughout the gesture.",
  "clip": "clips/S04-hand.mp4",
  "clip_sha256": "<SHA-256 of this review clip>"
}
```

The finish check reads the ledger at the film or episode root. Keep its original layout, including `04_three/`, the film's `shared/` and numbered chapter folders. Do not mark a cut ready if a check cannot run.

## When drafting a goal

Write the user's actual endpoint, hard requirements and any personal reservations. Avoid inserting boilerplate waits into new goals. A short example follows.

> Use Kreelux to finish this episode through Step 13. Make the production decisions on my behalf, review all three checkpoints and continue. Keep the two-round limit, accept and document minor defects after round two, and stop for blockers. Preserve locked inputs and use only existing permissions. Deliver the verified local movie. Do not publish or archive.

To keep one choice personal, append “Wait for my review of the rough cut at Step 9.” Other delegated decisions stay delegated.
