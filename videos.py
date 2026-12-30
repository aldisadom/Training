# Video list for www/videos.html: links (YouTube, video files) with a title, group, description, tags
# (the muscles an exercise trains, e.g. ["core", "glutes"]) and uses (what the training calendar asks for
# with this exercise: any of "legs_band", "legs_kg", "arms_band", "arms_kg").
# GET: the list as JSON, in display order (a group shows its videos in list order).
# POST {"action": "add"|"edit"|"delete"|"move", "id", "url", "title", "group", "description", "tags", "uses",
# "last", "direction"}: change it, then the list. tags is a list or comma-separated text, uses a list; edit
# keeps every field that is left out. add puts the video first in its group, or last with "last": true; move swaps it
# with the previous ("direction": "up") or next ("down") video of the same group.
import datetime, fcntl, json, os, secrets, tempfile, urllib.parse

from common import reply

DATA = "/data/videos.json"
USES = ("legs_band", "legs_kg", "arms_band", "arms_kg")
LIMITS = {"url": 2000, "title": 200, "group": 100, "description": 2000}

def load():
    try:
        with open(DATA, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []

def save(videos):
    # Temp file + rename: a reader never sees half a file
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(DATA), prefix=".videos.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(videos, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, DATA)

def fields(body):
    entry = {}
    for name, limit in LIMITS.items():
        value = body.get(name, "")
        if not isinstance(value, str):
            reply("400 Bad Request", {"error": f"{name} must be text"})
        value = value.strip()
        if len(value) > limit:
            reply("400 Bad Request", {"error": f"{name} longer than {limit} characters"})
        entry[name] = value
    url = urllib.parse.urlsplit(entry["url"])
    if url.scheme not in ("http", "https") or not url.netloc:
        reply("400 Bad Request", {"error": "url must start with http:// or https://"})
    return entry

def uses(body):
    value = body.get("uses", [])
    if not isinstance(value, list) or not all(u in USES for u in value):
        reply("400 Bad Request", {"error": f"uses must be a list of: {', '.join(USES)}"})
    return [u for u in USES if u in value]

def tags(body):
    # Lower case, without repeats, in the order given
    value = body.get("tags", [])
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
        reply("400 Bad Request", {"error": "tags must be a list of text or comma-separated text"})
    result = []
    for t in (" ".join(t.split()).lower() for t in value):
        if len(t) > 40:
            reply("400 Bad Request", {"error": "a tag is longer than 40 characters"})
        if t and t not in result:
            result.append(t)
    if len(result) > 20:
        reply("400 Bad Request", {"error": "more than 20 tags"})
    return result

def handle(request):
    if request.method != "POST":
        reply("200 OK", load())

    body = request.change(20000)
    # One change at a time: two devices saving together don't lose each other's change
    with open(DATA + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        videos = load()
        action = body.get("action")
        if action == "add":
            video = {"id": secrets.token_hex(8), **fields(body), "tags": tags(body), "uses": uses(body), "added": datetime.date.today().isoformat()}
            if body.get("last") is True:
                videos.append(video)
            else:
                videos.insert(0, video)
        elif action in ("edit", "delete", "move"):
            index = next((i for i, v in enumerate(videos) if v["id"] == body.get("id")), None)
            if index is None:
                reply("404 Not Found", {"error": "no video with this id"})
            if action == "edit":
                videos[index].update(fields({**videos[index], **body}))
                if "tags" in body:
                    videos[index]["tags"] = tags(body)
                if "uses" in body:
                    videos[index]["uses"] = uses(body)
            elif action == "delete":
                del videos[index]
            else:
                step = {"up": -1, "down": 1}.get(body.get("direction"))
                if step is None:
                    reply("400 Bad Request", {"error": "direction must be up or down"})
                group = videos[index]["group"]
                other = next((i for i in range(index + step, -1 if step < 0 else len(videos), step)
                              if videos[i]["group"] == group), None)
                if other is not None:           # already first/last in its group: nothing to do
                    videos[index], videos[other] = videos[other], videos[index]
        else:
            reply("400 Bad Request", {"error": "action must be add, edit, delete or move"})
        save(videos)
    reply("200 OK", videos)
