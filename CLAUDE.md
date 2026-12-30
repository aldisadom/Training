# Training

Exercise videos and a training calendar per person: two pages and their JSON APIs, in one container. One owner, a few
users, runs on the home server behind its gateway. `README.md` has the API, the data and deploying.

## Rules
- The repo is public. Never commit the home server's domain, a real address, a machine name, a person's name or their data. Write
  `<training-host>` and `<server-name>`. A push publishes every commit and its message, not only the last state.
- Python's standard library only, no packages. The pages are plain HTML, CSS and JavaScript in one file each, no build step.
- The app has no login of its own: it believes the `OIDC_CLAIM_` headers. Its port stays on `127.0.0.1`.
- Each person reads and changes only their own calendar, by `OIDC_CLAIM_sub`. Claude and scripts send the person's own token:
  no request names a person. The video list is shared.
- Planning through Claude uses the API: keep its actions, fields and answers, or say what breaks. Older data must still load.
- Data is in `data/`, never in git. A change is one lock, a temp file and a rename, so a reader never sees half a file and
  two devices don't lose each other's change.
- The gateway, the login and the first checkout are in the HomeServer repo. A new path needs nothing there; `/mcp` has its own rule.
- Keep LF line endings (`.gitattributes`).
- Work on a branch, `BIL-<n>-<slug>` (Jira project BIL) or just `<slug>`. `master` takes pull requests only. No git worktrees.
- Update `README.md` in the same change when the change makes it wrong. The API's fields and actions are described at the top of
  `training.py` and `videos.py`.

## Where things go
- `mcp.py`: the Claude app's connector; each tool is one request to `training.py` or `videos.py`, so rules belong there, not here.
- `server.py`: the paths. `common.py`: the request and how to answer. `videos.py`, `training.py`: one API each, with `handle(request)`.
- `www/`: the pages. `tests/test_api.py`: the API as the gateway calls it, run inside the container.

## Writing code
- Keep it simple: the smallest change that does the task. Name other improvements in the reply instead of making them.
- Reuse first: look for a function that already does the job.
- Check input where it comes in and answer 400 with a message that says what is allowed. Check everything before changing anything.
- Every failure in a script or makefile is either fatal or handled where it happens.
- Never simplify away a safety check (whose calendar it is, the `X-Requested-With` header, the lock).
- No dead code. Comments say why, never what the code already says, and carry no history: git has it.

## Before a PR
1. `make test`: builds the image and tests the API in it. It must pass; CI runs the same. A changed action or field gets a test.
2. A changed page: open it (`README.md`, "On a PC") and say what you checked.
3. Changed code: run `/code-review high` with `REVIEW.md`. Fix Important findings, answer the rest, at most 3 rounds.
4. Fill `.github/pull_request_template.md`.
