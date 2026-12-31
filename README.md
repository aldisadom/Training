# Training

Two pages, their JSON APIs and a connector for the Claude app, in one container on `127.0.0.1:8060`:

- **Training calendar**, `/training.html` (also `/`): a month of exercises with a done checkbox,
  a note per day and a summary at the top. Each person sees and changes only their own; the first change makes it.
- **Videos**, `/videos.html`: the exercise videos, one list for everyone. Every exercise in a calendar
  is one of them, with sets, seconds per set and the weight (kg) and band for legs and arms that the video's "uses" lists.

Python's own `http.server`, no packages: `server.py` (paths), `videos.py` and `training.py` (one API each), `mcp.py` (the connector),
`common.py`.

## Who is signed in

The app has no login of its own. The gateway in front of it (the HomeServer repo) signs people in and passes on the login's claims
as the headers `OIDC_CLAIM_sub` and `OIDC_CLAIM_preferred_username`, after removing any that the
browser sent. The page at `/mcp` opens without a login, so there the headers can be forged: it must never use them. The app believes these headers, so its port must stay on `127.0.0.1`.

## Data

`data/` in the checkout, not in git: `videos.json` and `training/<id>.json`, one per person. Owned by uid 33 (`www-data`), which
the container runs as.

## API

All fields and actions are described at the top of `training.py` and `videos.py`. Claude and scripts send the token of the person
signed in on that computer (HomeServer's `scripts/token.sh`, valid for 5 minutes), so the calendar is always that person's own
(`<training-host>`: the app's name on the gateway):

```
auth="Authorization: Bearer $(scripts/token.sh)"
training="https://<training-host>/training"
curl -s -H "$auth" "$training"                                                        # everything
curl -s -H "$auth" "$training?from=2026-12-01&to=2026-12-31"                          # some days
curl -s -H "$auth" https://<training-host>/videos                                     # videos, for their ids
curl -s -H "$auth" -X POST "$training" -H "X-Requested-With: fetch" -H "Content-Type: application/json" \
  -d '{"action": "plan", "days": {"2026-12-12": [{"video": "<id>", "sets": 3, "seconds": 30, "legs_band": "medium", "arms_kg": 4}]}}'
curl -s -H "$auth" -X POST "$training" -H "X-Requested-With: fetch" -H "Content-Type: application/json" \
  -d '{"action": "summary", "text": "..."}'
```

Summarise and plan, for the person signed in: read the calendar and the videos, write the summary (what was done, what was
skipped, how the weights and bands changed, what the notes say, which muscles (the videos' tags) got
trained), then `plan` the next days (with `"replace": true` to redo days
already planned; exercises already done stay).

## The Claude app

`/mcp` is a connector (an MCP server) for the Claude app on a phone or the web, also away from home. Claude can read and change the
calendar of the person signed in and the shared video list, with the same rules as the API. The tools are the table `TOOLS` in `mcp.py`; every read comes with a
short brief on how to write a new video or plan training (`VIDEO_BRIEF`, `CALENDAR_BRIEF`): change them there.

Opened in a browser, `/mcp` shows the steps to connect Claude (`www/connect.html`), without a login. For the rest the gateway asks for a sign-in
made for this connector. Try it on a PC:

```
curl -s -H "OIDC_CLAIM_sub: 00000000-0000-4000-8000-000000000001" -H "Content-Type: application/json" http://localhost:8060/mcp \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "read_videos"}}'
```

## Deploying

```
ssh <server-name> "cd /srv/training && sudo make update"
```

It builds and starts the newest commit on `master` and adds it to `deployed.log`. Back to an older one:
`sudo make run VERSION=<commit>`. HomeServer's `host/setup.sh` makes the first checkout.

## On a PC

`sudo make run` (sudo: the data folder belongs to uid 33), then http://localhost:8060/videos.html. The calendar needs the login's headers:

```
curl -s -H "OIDC_CLAIM_sub: 00000000-0000-4000-8000-000000000001" http://localhost:8060/training
```

`make test` builds the image and tests the API in a container of its own; CI runs the same on every pull request.
