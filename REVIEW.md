# Review rules for Training

Failure here looks like:
- Someone reads or changes another person's calendar, or a request without a login gets an answer from `/training`.
- The home server's domain, a real address, a machine name, or a person's name or data is in a committed file. The repo is public.
- The port listens on more than `127.0.0.1`.
- Data is lost: a change outside the lock, a file written in place, a bad entry in a `plan` that changes some of the days.
- An existing `videos.json` or calendar no longer loads, or loses fields when it's saved.
- An action, field or answer of the API changes and `README.md` or the description at the top of the file doesn't say so.
- Text from a video or a note ends up in a page as HTML.
- A package, a build step or a second container is added without need.
- `make update` or `make run` reports success when a step failed.

Report only what can happen with a few users on one home server. When the fix would add more code than the case is worth,
say so in the finding instead of asking for the fix.

Tag each finding **Important**, **Nit**, or **Pre-existing** (the bug was there before this change). At most 2 Nits. No naming or
formatting comments. Every finding cites `file:line` and a concrete request or situation that fails.

Start with the number of Important findings. If there are none, say "No issues found."
