# Files that people look at

The format is the file extension (`pptx`, `html`, `pdf`). "PPT", "slides", and "deck" mean `pptx`.

Style: use the first that applies, and no other style skill.
1. A style that the user gives in this task. Save it to `.gostack/style/<format>.md` (the user's words, and the path of any template). Change only what the words change. If it is for this task only, use it and do not save it.
2. `.gostack/style/<format>.md` in the project.
3. A skill that the user-level instructions (`~/.claude/CLAUDE.md`) name for this format.
4. Your own plain style. Tell the user that they can keep it.

Make: one message per slide or section. The file opens with no network.

Look: render the real file to page images in `<big>/render-<n>/` and look at every page. Fix text that is cut off, overlaps, or is too small before the check. Give the reviewer the images, the file, the style source, and the data. A place on an image counts as proof.
