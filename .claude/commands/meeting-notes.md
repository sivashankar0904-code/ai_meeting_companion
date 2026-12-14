---
description: Write structured notes for a recorded meeting (latest, pending, or a session id) with the meeting-documenter agent
argument-hint: "[latest | pending | <session id or prefix>]"
---

Use the meeting-documenter subagent to document these sessions: $ARGUMENTS
If nothing is given above, document `latest`.

When it finishes, if `meeting_notes/questionnaire.md` has any `## Q` entry, use the questionnaire-answerer subagent to update it: answer open and partial entries, and improve answered ones with meetings recorded since their last check.

Then give me the path of each notes file and its Summary section, and one line per questionnaire entry the answerer worked on.
