# Risk areas

Before the code, write each case that applies as a failing test: the input and the expected result. A rule in prose does not count.

- Data deletion: symlinks, mounts, files that git tracks (also in a nested repo, or a git dir outside `.git`), two runs at once, old mtimes that tar, rsync, or `cp -a` keep, odd names, paths that escape the root, a run that dies half way.
- Concurrency: two runs at once, a crash half way, a lock left behind.
- Security: untrusted input in paths, commands, or env; a shared `/tmp`; a symlink swapped after the check.
- Numerical accuracy: edge values, and a reference result.
- Public API: every caller and every default.

Also test the existing helpers that the change relies on. Their tests may not cover your inputs.
