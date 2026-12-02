# Flow: make a document to look at

Use this for slides, an HTML page or explainer, or a similar file that people look at. For a text document built from evidence (paper, report), use `write.md`.

The goal must cover the format (`pptx`, `html`, or another file extension), the reader and the occasion, the language, and where the content comes from. Do not ask for a style. Use the style source below.

The style source sets the look. Pick one before step 1. Use the first that applies:
- User style: a style that the user gives in this task. Save it first to `.gostack/style/<format>.md` in the project: the user's words, and the path of any template or example file. It replaces the old file.
- Project style: the file `.gostack/style/<format>.md`, if it exists.
- User skill: a skill that the user-level instructions (for example `~/.claude/CLAUDE.md`) name for this format. Do not copy that rule into the project.
- Own style: the builder chooses a plain style and writes it to the work folder as `style.md`.
Put the style source in every brief as a path or a skill name, with "Use no other style skill."

1. Plan: a `general-purpose` agent with `model: opus, effort: medium`. The outline: one message per slide or section, and for each number and figure, its source. Do not include a claim that has no source. Ask the user for the source, or leave the claim out.
2. Build: a `general-purpose` agent with `model: sonnet, effort: medium`. Numbers, tables, and figures come from scripts that read the stored data, not from memory. The file opens with no network.
3. Render: you run this, not an agent. Make page images of the real file in `<work folder>/render/`. Export slides to PDF, then one image per page. Open HTML in a headless browser and take a full-page screenshot. If the render fails, send the output to the builder (SendMessage).
4. Check: the `gostack:review` skill. Give the reviewer the page images, the file, the style source, and the plan. It looks at every image and keeps only problems that it can point to on an image or in a source: text cut off or outside its box, overlap, text too small to read, a break from the style source, a claim or number that does not match its source. A page image path and the place on it count as proof.
   If the review fails, send the findings to the builder (SendMessage). Do not use the `gostack:tdd` skill. Render again, then ask the same reviewer to check again.
5. Report: the path of the file and of the page images, the style source used, and the mismatches found. If a user style replaced an old style file, say so. If the source was own style, say that the user can keep it. If the user says yes, copy `style.md` to `.gostack/style/<format>.md`.
