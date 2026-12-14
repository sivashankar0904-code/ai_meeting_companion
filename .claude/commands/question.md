---
description: Add my own question to meeting_notes/questionnaire.md (answered later from meetings and online), or list the open ones
argument-hint: "<question> [-- note] | answer [Q<n>]"
---

Request: $ARGUMENTS

- **Nothing given:** read `meeting_notes/questionnaire.md` and list the entries that are `open` or `partial` (number, question, status, last checked). Change nothing.
- **`answer` or `answer Q<n>`:** use the questionnaire-answerer subagent to update all entries (open and partial ones in full, answered ones against newer meetings), or to redo that one entry in full. Then show me each one it worked on, with its new status and answer.
- **Anything else is my question to add, exactly as I ask it.** Only I add entries: never add questions of your own or ones taken from meetings. Text after ` -- ` is an optional note of mine, for example `How do we promote a build to production? -- for my onboarding notes`. Do this:
  1. Read `meeting_notes/questionnaire.md`. If it is missing, create it with the header and format comment that `.claude/agents/questionnaire-answerer.md` expects (a `# Questionnaire` heading, one line on how it works, and the entry format).
  2. If an existing entry already asks the same thing, do not add a duplicate. Tell me its number and status.
  3. Otherwise append the entry below at the end of the file. `<n>` is one more than the highest number used so far. Fix the spelling of the question but keep its meaning, and end it with `?` if it is a question. Get the time from `date "+%Y-%m-%d %H:%M %Z"`.

```markdown
## Q<n>. <question>
- **Added:** <YYYY-MM-DD HH:MM zone>
- **Context:** <my note, or ->
- **Status:** open
- **Last checked:** -

### Answer
_Not answered yet._
```

  4. Reply with one line: `Added Q<n>.` Do not answer the question now: it gets answered after the next meeting-notes run, or with `/question answer`.
