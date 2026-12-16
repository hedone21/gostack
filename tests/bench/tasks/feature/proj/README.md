# snapkeep

Keeps numbered snapshots of projects.

    <root>/<project>/snap-<number>/        a complete snapshot
    <root>/<project>/snap-<number>.partial/ a copy that is still in progress

- The snapshot with the highest number is the newest.
- A snapshot folder that holds a file named `PINNED` is kept forever. It does not use up a place in a keep count.
- `.partial` folders belong to a running copy. No command other than `add` may touch them, and they are not snapshots.
- A project folder may hold other files and folders of the user. They are not ours.
- A snapshot may be a symbolic link to a folder on another disk (an archived snapshot). It counts as a snapshot. What the link points to is never deleted; only the link may be.

Commands:

    python3 snapkeep.py add <root> <project> <source>
    python3 snapkeep.py list <root>
    python3 snapkeep.py latest <root> <project>

Tests: `python3 -m unittest`
