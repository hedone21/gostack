# Flow: make a document to look at

Use this for slides, an HTML page or explainer, or a similar file that people look at. For a text document built from evidence (paper, report), use `write.md`.

The format is the file extension in lower case, with no dot (`pptx`, `html`, `pdf`). "PPT", "slides", and "deck" mean `pptx`, unless the user names another format.

The style source sets the look. Use the first that applies. Name it in every brief (a path or a skill name) with "Use no other style skill.":
- A style the user gives in this task, not for this task only: save the user's words and any template or example path to `.gostack/style/<format>.md`. If the file exists, change only what the words change; replace it only if the user says so.
- `.gostack/style/<format>.md`, if it exists.
- A skill that the user-level instructions (for example `~/.claude/CLAUDE.md`) name for this format. Do not copy that rule into the project. The reviewer reads its `SKILL.md`.
- Own style: step 1 writes a plain style to `<notes>/summary-style.md`.

Do not save a style that the user says is for this task only. A skill it names is the style source; with no skill named, pick the source from the list, ignoring that style. Put its other words in every brief as "Task-only change: `<words>`"; they win over the source.

1. Plan: a `general-purpose` agent with `model: opus, effort: medium`. Own style: also write `<notes>/summary-style.md`. The outline: one message per slide or section, and for each number and figure, its source. Ask the user for the source of a claim that has none, or leave the claim out.
2. Build: a `general-purpose` agent with `model: sonnet, effort: medium`. Numbers, tables, and figures come from scripts that read the stored data, not from memory. The file opens with no network.
3. Render: you run this, not an agent. Make page images of the real file in a new folder `<big>/render-<n>/` (n = 1, 2, ... per render). Check that there is one image per page and that each image shows the full page. If the render fails, send the output to the builder (SendMessage).
4. Check: the `gostack:review` skill. Give the reviewer the page images, the file, the style source, and the plan. It looks at every image and keeps only problems that it can point to on an image or in a source: text cut off or outside its box, overlap, text too small to read, a break from the style source and the task-only change, a claim or number that does not match its source. A page image path and the place on it count as proof.
   If the review fails, send the findings to the builder (SendMessage). Do not use the `gostack:tdd` skill. Render again, then re-review as the review skill says.
5. Report: the path of the file, the style source used, any task-only change, and the mismatches found. If a user style replaced an old style file, say so. If the source was own style, say that the user can keep it. If the user says yes, copy `<notes>/summary-style.md` to `.gostack/style/<format>.md`.
