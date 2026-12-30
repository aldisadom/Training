# Training

Two pages and their JSON APIs, in one container on `127.0.0.1:8060`:

- **Training calendar**, `/training.html` (also `/`): a month of exercises with a done checkbox,
  a note per day and a summary at the top. Each person sees and changes only their own; the first change makes it.
- **Videos**, `/videos.html`: the exercise videos, one list for everyone. Every exercise in a calendar
  is one of them, with sets, seconds per set and the weight (kg) and band for legs and arms that the video's "uses" lists.

Python's own `http.server`, no packages: `server.py` (paths), `videos.py` and `training.py` (one API each), `common.py`.

## Who is signed in

The app has no login of its own. The gateway in front of it (the HomeServer repo) signs people in and passes on the login's claims
as the headers `OIDC_CLAIM_sub`, `OIDC_CLAIM_preferred_username` and `OIDC_CLAIM_azp`, after removing any that the
browser sent. The app believes these headers, so its port must stay on `127.0.0.1`.

## Data

`data/` in the checkout, not in git: `videos.json` and `training/<id>.json`, one per person. Owned by uid 33 (`www-data`), which
the container runs as.

## API

All fields and actions are described at the top of `training.py` and `videos.py`. Scripts send a token (HomeServer's
`scripts/token.sh`, valid for 5 minutes) and name the person in every calendar request
(`<training-host>`: the app's name on the gateway):

```
auth="Authorization: Bearer $(scripts/token.sh)"
curl -s -H "$auth" https://<training-host>/training/people                            # who has a calendar
training="https://<training-host>/training?person=<id>"
curl -s -H "$auth" "$training"                                                        # everything
curl -s -H "$auth" "$training&from=2026-12-01&to=2026-12-31"                          # some days
curl -s -H "$auth" https://<training-host>/videos                                     # videos, for their ids
curl -s -H "$auth" -X POST "$training" -H "X-Requested-With: fetch" -H "Content-Type: application/json" \
  -d '{"action": "plan", "days": {"2026-12-12": [{"video": "<id>", "sets": 3, "seconds": 30, "legs_band": "medium", "arms_kg": 4}]}}'
curl -s -H "$auth" -X POST "$training" -H "X-Requested-With: fetch" -H "Content-Type: application/json" \
  -d '{"action": "summary", "text": "..."}'
```

Summarise and plan, for one person: read their calendar and the videos, write the summary (what was done, what was
skipped, how the weights and bands changed, what the notes say, which muscles (the videos' tags) got
trained), then `plan` the next days (with `"replace": true` to redo days
already planned; exercises already done stay).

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
