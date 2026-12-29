# Training calendars for www/training.html, one per person: per day a list of exercises with a done checkbox, and one
# summary text (written by Claude: how the training went, what comes next).
# Every exercise is a video of the video list (/videos, videos.py), by its id. Its title is copied from the
# video, so it stays readable if the video is deleted. For legs and arms: the weight in kg and the band
# ("very light", "light", "medium", "heavy", "very heavy"), each optional, and only those the video's "uses"
# lists (the others are emptied; a video without "uses" takes all four).
#
# Whose calendar: the person signed in, as the gateway's login check says (README). Scripts (the login provider's
# client "claude") name the person in every request instead, GET and POST: ?person=<id>.
# GET /training/people          scripts only: [{"id", "name"}], everyone who has a calendar (the first change makes it)
#
# GET /training                 {"name", "summary": {"text", "updated"}, "days": {"YYYY-MM-DD": {"note", "items"}}}
#   note: the day's note (how the training went, pain, energy)
# GET /training?from=2026-12-01&to=2026-12-31   only those days (both optional, inclusive)
#   item: {"id", "video", "title", "sets", "seconds" (per set; whole numbers or null; "reps" is taken as seconds),
#          "legs_kg", "arms_kg" (number or null),
#          "legs_band", "arms_band" (a band or ""), "done": bool}
# POST, header "X-Requested-With: fetch", JSON body, answers with the whole calendar:
#   {"action": "add", "date", "video", "sets"?, "seconds"?, "legs_kg"?, "legs_band"?, "arms_kg"?, "arms_band"?}
#       new exercise, last in the day
#   {"action": "edit", "id", "video"?, "sets"?, "seconds"?, "legs_kg"?, "legs_band"?, "arms_kg"?,
#    "arms_band"?, "date"?}  change it; a new date moves it there
#   {"action": "check", "id", "done": true|false}
#   {"action": "delete", "id"}
#   {"action": "plan", "days": {"YYYY-MM-DD": [{"video", "sets"?, "seconds"?, ...}, ...]}, "replace"?: true}
#       several days at once; with replace, the days' exercises not done yet are removed first
#   {"action": "note", "date", "note"}                               the day's note ("" removes it)
#   {"action": "summary", "text"}                                    replaces the summary
import datetime, fcntl, json, os, secrets, tempfile, uuid

from common import reply

FOLDER = "/data/training"
VIDEOS = "/data/videos.json"
LIMITS = {"note": 1000, "text": 20000}
# Number fields: whole number or not, highest value
NUMBERS = {"sets": (True, 100), "seconds": (True, 3600), "legs_kg": (False, 500), "arms_kg": (False, 500)}
BANDS = ("very light", "light", "medium", "heavy", "very heavy")
FIELDS = ("sets", "seconds", "legs_kg", "legs_band", "arms_kg", "arms_band")
SIDES = ("legs_kg", "legs_band", "arms_kg", "arms_band")

def fail(message, status="400 Bad Request"):
    reply(status, {"error": message})

def people():
    found = []
    for file in sorted(os.listdir(FOLDER)) if os.path.isdir(FOLDER) else []:
        if file.endswith(".json"):
            with open(os.path.join(FOLDER, file), encoding="utf-8") as f:
                found.append({"id": file.removesuffix(".json"), "name": json.load(f).get("name", "")})
    return found

def calendar(person):
    # Only a user ID in its usual form becomes a file name
    try:
        assert str(uuid.UUID(person)) == person
    except (ValueError, AssertionError):
        fail("person must be an id from /training/people")
    return os.path.join(FOLDER, person + ".json")

def load(path, name):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    data["name"] = name or data.get("name", "")
    data.setdefault("summary", {"text": "", "updated": ""})
    data.setdefault("days", {})
    for entry in data["days"].values():
        entry.setdefault("note", "")
        for item in entry["items"]:
            if "reps" in item:
                item.setdefault("seconds", item.pop("reps"))
        # Notes were once kept per exercise: they move to the day
        for item in entry["items"]:
            old = item.pop("note", "")
            if old:
                entry["note"] = "\n".join(filter(None, [entry["note"], f"{item['title']}: {old}"]))
    return data

def save(path, data):
    # Days without exercises or a note are dropped; temp file + rename: a reader never sees half a file
    data["days"] = {d: data["days"][d] for d in sorted(data["days"]) if data["days"][d]["items"] or data["days"][d]["note"]}
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".training.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)

def text(body, name):
    value = body.get(name, "")
    if not isinstance(value, str):
        fail(f"{name} must be text")
    value = value.strip()
    if len(value) > LIMITS[name]:
        fail(f"{name} longer than {LIMITS[name]} characters")
    return value

def field(body, name):
    if name == "seconds" and "seconds" not in body and "reps" in body:
        name, body = "seconds", {"seconds": body["reps"]}     # sets were once counted in reps
    # One exercise field: NUMBERS are a number (or null), a band one of BANDS (or ""), the rest text
    if name in NUMBERS:
        whole, high = NUMBERS[name]
        value = body.get(name)
        if value is None or value == "":
            return None
        if isinstance(value, str):
            try:
                value = float(value.strip().replace(",", "."))
            except ValueError:
                value = None
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= high
                or whole and value != int(value)):
            fail(f"{name} must be a {'whole ' if whole else ''}number above 0 and at most {high}")
        value = round(value, 2)
        return int(value) if value == int(value) else value
    if name.endswith("_band"):
        value = body.get(name) or ""
        if value not in ("", *BANDS):
            fail(f"{name} must be one of: {', '.join(BANDS)}")
        return value
    return text(body, name)

def date(value):
    try:
        if isinstance(value, str) and len(value) == 10:
            return datetime.date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    fail("date must be YYYY-MM-DD")

def videos():
    try:
        with open(VIDEOS, encoding="utf-8") as f:
            return {v["id"]: v for v in json.load(f)}
    except (FileNotFoundError, ValueError):
        return {}

def video(body, known):
    # The video and its title
    vid = body.get("video")
    if not isinstance(vid, str) or not vid:
        fail("video missing: every exercise is a video of the video list")
    if vid not in known:
        fail(f"no video with id {vid}", "404 Not Found")
    return {"video": vid, "title": known[vid].get("title") or known[vid]["url"]}

def fit(item, known):
    # Empty the legs/arms fields the video doesn't use
    uses = known.get(item["video"], {}).get("uses")
    if uses is not None:
        for name in SIDES:
            if name not in uses:
                item[name] = None if name.endswith("_kg") else ""
    return item

def exercise(body, known):
    return fit({**video(body, known), **{name: field(body, name) for name in FIELDS}}, known)

def day(data, d):
    return data["days"].setdefault(d, {"note": "", "items": []})

def find(data, item_id):
    for d, entry in data["days"].items():
        for i, item in enumerate(entry["items"]):
            if item["id"] == item_id:
                return d, i
    fail("no exercise with this id", "404 Not Found")

def handle(request):
    query = request.query
    # azp: the client the login was made for. A user name wouldn't do, a person could be called "claude"
    script = request.claim("azp") == "claude"
    listing = request.path == "/training/people"
    if script:
        if listing:
            reply("200 OK", people())
        if "person" not in query:
            fail("person missing: ?person=<id>, ids at /training/people")
        name, path = "", calendar(query["person"][0])
        # A wrong id must not start an empty calendar
        if not os.path.exists(path):
            fail("no calendar for this person", "404 Not Found")
    else:
        if listing or "person" in query:
            fail("only your own calendar", "403 Forbidden")
        if not request.claim("sub"):
            fail("not signed in", "403 Forbidden")
        name, path = request.claim("preferred_username"), calendar(request.claim("sub"))

    if request.method != "POST":
        data = load(path, name)
        start = date(query["from"][0]) if "from" in query else "0000"
        end = date(query["to"][0]) if "to" in query else "9999"
        data["days"] = {d: v for d, v in data["days"].items() if start <= d <= end}
        reply("200 OK", data)

    body = request.change(500000)
    os.makedirs(FOLDER, exist_ok=True)
    # One change at a time: two devices saving together don't lose each other's change
    with open(path + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(path, name)
        action = body.get("action")
        if action == "add":
            day(data, date(body.get("date")))["items"].append(
                {"id": secrets.token_hex(8), **exercise(body, videos()), "done": False})
        elif action in ("edit", "check", "delete"):
            d, i = find(data, body.get("id"))
            items = data["days"][d]["items"]
            if action == "edit":
                item, known = items[i], videos()
                if "video" in body:
                    item.update(video(body, known))
                item.update({name: field(body, name) for name in FIELDS if name in body})
                fit(item, known)
                if body.get("date") and date(body["date"]) != d:
                    day(data, date(body["date"]))["items"].append(items.pop(i))
            elif action == "check":
                if not isinstance(body.get("done"), bool):
                    fail("done must be true or false")
                items[i]["done"] = body["done"]
            else:
                del items[i]
        elif action == "plan":
            days = body.get("days")
            if not isinstance(days, dict) or not all(isinstance(v, list) for v in days.values()):
                fail('days must be {"YYYY-MM-DD": [exercises]}')
            known = videos()
            # Check everything first, so a bad entry changes nothing
            planned = {date(d): [exercise(e if isinstance(e, dict) else {}, known) for e in items]
                       for d, items in days.items()}
            for d, items in planned.items():
                entry = day(data, d)
                if body.get("replace") is True:
                    entry["items"] = [item for item in entry["items"] if item["done"]]
                entry["items"] += [{"id": secrets.token_hex(8), **e, "done": False} for e in items]
        elif action == "note":
            day(data, date(body.get("date")))["note"] = text(body, "note")
        elif action == "summary":
            data["summary"] = {"text": text(body, "text"), "updated": datetime.date.today().isoformat()}
        else:
            fail("action must be add, edit, check, delete, plan, note or summary")
        save(path, data)
    reply("200 OK", load(path, name))
