# Flow: make a document to look at

Use this for slides, an HTML page or explainer, or a similar file that people look at. For a text document built from evidence (paper, report), use `write.md`.

The format is the file extension in lower case, with no dot (`pptx`, `html`, `pdf`). "PPT", "slides", and "deck" mean `pptx`, unless the user names another format (for example, a PDF deck or HTML slides keeps that format).

The goal must cover the format, the reader and the occasion, the language, and where the content comes from. If the user did not give the reader and the occasion, ask before step 1. Do not assume them. Do not ask for a style. Use the style source below.

The style source sets the look. It is a saved or named style. Pick one before step 1. Use the first that applies:
- User style: a style that the user gives in this task, and does not say is for this task only. Save it to `.gostack/style/<format>.md` in the project: the user's words, and the path of any template or example file. If the file exists, update it: change only what the user's words change, and keep the other lines and the template path. Replace the whole file only if the user says to replace the style.
- Project style: the file `.gostack/style/<format>.md`, if it exists.
- User skill: a skill that the user-level instructions (for example `~/.claude/CLAUDE.md`) name for this format. Do not copy that rule into the project. The reviewer reads that skill's `SKILL.md` for the look.
- Own style: the plan step (step 1) writes a plain style to `<notes>/summary-style.md`.

Task-only change: if the user says a style is for this task only, do not save it. If it names a skill, that skill is the style source for this task. It replaces the project style and the user skill for this task. Do not change the project file. Otherwise, it is not a style source. Pick the style source from the list without it. Then apply the user's words on top of that source.

Put the style source in every brief as a path or a skill name, with "Use no other style skill." If the task-only change has words other than a skill name, also put "Task-only change: `<words>`" in every brief. Where the two differ, the task-only change wins. "Use no other style skill" stays true: words name no skill, and a skill named for this task is the style source, so it is the one skill allowed.

1. Plan: a `general-purpose` agent with `model: opus, effort: medium`. Own style: also write `<notes>/summary-style.md`. The outline: one message per slide or section, and for each number and figure, its source. Do not include a claim that has no source. Ask the user for the source, or leave the claim out.
2. Build: a `general-purpose` agent with `model: sonnet, effort: medium`. Numbers, tables, and figures come from scripts that read the stored data, not from memory. The file opens with no network.
3. Render: you run this, not an agent. Make page images of the real file in a new folder `<big>/render-<n>/` (n = 1 for the first render, then 2, ...). Export slides to PDF, then one image per page. Open HTML in a headless browser and take a full-page screenshot. Check that there is one image per page and that each image shows the full page. If the render fails, send the output to the builder (SendMessage).
4. Check: the `gostack:review` skill. Give the reviewer the page images, the file, the style source, and the plan. It looks at every image and keeps only problems that it can point to on an image or in a source: text cut off or outside its box, overlap, text too small to read, a break from the style source and the task-only change, a claim or number that does not match its source. A page image path and the place on it count as proof.
   If the review fails, send the findings to the builder (SendMessage). Do not use the `gostack:tdd` skill. Render again, then ask the same reviewer to check again.
5. Report: the path of the file, the style source used, any task-only change, and the mismatches found. If a user style replaced an old style file, say so. If the source was own style, say that the user can keep it. If the user says yes, copy `<notes>/summary-style.md` to `.gostack/style/<format>.md`.
