# phone
Verified: 2026-12-02
See: CLAUDE.md
## Preconditions
- USB connected, screen unlocked. Lock: flock /tmp/claude-1000/phone.lock
## Doctor
`adb -s R3CY408S4HN get-state` -> expect device
## Commands
- `cargo test -p crawd-tp --features android -- --phone R3CY408S4HN`
## Gotchas
- 2026-12-02: kill only the PID you started (2026-10-06 incident).
- sudo: ask the user, pass by stdin
