# The calendar and the videos for the Claude app (phone, web): a connector, i.e. an MCP server over HTTP,
# https://modelcontextprotocol.io/specification/2025-11-25. Every tool is one request to training.py or videos.py, so
# the same rules hold: only the calendar of the person signed in, one video list for all.
#
# POST /mcp, one JSON-RPC message, answered with JSON. No sessions and no event stream: GET gets 405,
# in a browser the page with the steps to connect Claude (www/connect.html).
import datetime, json

import training, videos
from common import Reply, reply

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
INSTRUCTIONS = "The training calendar of the person signed in, and the video list that everyone shares. Every exercise is a video of " \
               "the list. Read before you change: read_calendar and read_videos say how entries are written. Someone who asks how to sign Claude in or connect it opens https://{host}/mcp in a browser: " \
               "the page has the steps."

# Goes with what is read, so Claude has it when it writes
VIDEO_BRIEF = """How a new video is written, in English:
- Look first whether the list has the exercise already. Show the entry and add it only after a yes: the list is everyone's.
- title: the exercise's short name. group: one that the list has, unless asked for a new one.
- tags: only the main target muscles, 1 to 3, none for muscles that assist. Use the list's own words for them.
- uses: only the weights or bands the exercise is done with; empty for body weight.
- description, with these headings:
Starting position: how to lie, stand or hold, in a sentence or two.

Movement:

One step per line, 3 to 5 lines; "repeat for the set time", never a number of repeats.

Tips: common mistakes, breathing, when to stop. Ends with the sets in seconds: "Do 2-3 sets of 30-45 seconds per side."

Easier: one lighter version.
Harder: one heavier version."""
CALENDAR_BRIEF = """How training is planned, unless the person asks for something else:
- Read the last weeks and read_videos first: what was done or skipped, the weights and bands, the notes (pain, energy), the videos' tags.
- A session every day, 4 to 5 exercises. Change the muscle groups from day to day; abs can be in every day.
- 2 sets, in seconds, never repeats; more sets only after asking. One side at a time: 2 sets, one per side.
- Weights and bands only where the video's uses has them, starting from the last ones used.
- Show the plan as a table and write it only after a yes. replace keeps exercises that are done.
- Summary, in English: what was done and skipped, how weights and bands changed, what the notes say, which muscles got trained, what comes next."""

def values(kind, description, **more):
    return {"type": kind, "description": description, **more}

DATE = values("string", "YYYY-MM-DD")
ITEM = values("string", "The exercise's id in the calendar")
VIDEO = values("string", "A video's id from read_videos")
BAND = {"type": "string", "enum": ["", *training.BANDS]}
KG = {"type": ["number", "null"]}
SETS = {"sets": values(["integer", "null"], "Number of sets"), "seconds": values(["integer", "null"], "Seconds per set"),
        "legs_kg": KG, "legs_band": BAND, "arms_kg": KG, "arms_band": BAND}
EXERCISE = {"video": VIDEO, **SETS}
ABOUT = {"url": values("string", "http(s) link"), "title": {"type": "string"}, "group": values("string", "The heading it is listed under"),
         "description": {"type": "string"},
         "tags": values("array", "Muscles it trains", items={"type": "string"}),
         "uses": values("array", "What the calendar asks for with it", items={"type": "string", "enum": list(videos.USES)})}

# Name: the API, its action (None: read), what it does, the fields, the required ones
TOOLS = {
    "read_calendar": (training, None, "The days from one date to another with their exercises and notes, and the summary",
                      {"from": DATE, "to": DATE}, ["from", "to"]),
    "add_exercise": (training, "add", "Add an exercise at the end of a day", {"date": DATE, **EXERCISE}, ["date", "video"]),
    "edit_exercise": (training, "edit", "Change an exercise; a new date moves it. Fields left out stay; null empties a number, \"\" a band",
                      {"id": ITEM, "date": DATE, **EXERCISE}, ["id"]),
    "check_exercise": (training, "check", "Mark an exercise as done or not done", {"id": ITEM, "done": {"type": "boolean"}}, ["id", "done"]),
    "delete_exercise": (training, "delete", "Delete an exercise from the calendar", {"id": ITEM}, ["id"]),
    "plan_days": (training, "plan", "Add exercises to several days at once. Planned as the brief in read_calendar says",
                  {"days": values("object", "The exercises per date (YYYY-MM-DD)", additionalProperties={
                      "type": "array", "items": {"type": "object", "properties": EXERCISE, "required": ["video"]}}),
                   "replace": values("boolean", "First remove these days' exercises that aren't done yet")}, ["days"]),
    "write_note": (training, "note", "Replace a day's note; empty text removes it", {"date": DATE, "note": {"type": "string"}}, ["date", "note"]),
    "write_summary": (training, "summary", "Replace the summary at the top of the calendar", {"text": {"type": "string"}}, ["text"]),
    "read_videos": (videos, None, "The video list, in the order it is shown", {}, []),
    "add_video": (videos, "add", "Add a video to the list that everyone shares, first in its group. Written as the brief in read_videos says",
                  {**ABOUT, "last": values("boolean", "Last in its group instead")}, ["url", "title"]),
    "edit_video": (videos, "edit", "Change a video for everyone. Fields left out stay", {"id": VIDEO, **ABOUT}, ["id"]),
    "delete_video": (videos, "delete", "Delete a video from the list, for everyone. Exercises in calendars keep its title", {"id": VIDEO}, ["id"]),
    "move_video": (videos, "move", "Move a video one place within its group, for everyone",
                   {"id": VIDEO, "direction": {"type": "string", "enum": ["up", "down"]}}, ["id", "direction"]),
}
# These lose something that was there; the app can ask before it runs them
DESTRUCTIVE = ("edit_exercise", "delete_exercise", "plan_days", "write_note", "write_summary", "edit_video", "delete_video")

def describe(name):
    _, action, description, fields, required = TOOLS[name]
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": fields, "required": required, "additionalProperties": False},
            "annotations": {"readOnlyHint": action is None, "destructiveHint": name in DESTRUCTIVE, "openWorldHint": False}}

class Call:
    """A tool's use, as the request that training.py and videos.py expect, from the same person."""
    path = "/mcp"
    def __init__(self, request, method, query={}, body=None):
        self.claim, self.method, self.query, self.body = request.claim, method, query, body

    def change(self, limit):
        return self.body

def ask(api, call):
    try:
        api.handle(call)
    except Reply as r:
        status, answer = r.args
        if not status.startswith("200"):
            raise ValueError(answer["error"])
        return answer

def entries(api, answer):
    return answer["days"] if api is training else {v["id"]: v for v in answer}

def use(request, name, arguments):
    api, action, _, fields, required = TOOLS[name]
    unknown, missing = set(arguments) - set(fields), set(required) - set(arguments)
    if unknown or missing:
        raise ValueError(f"unknown: {', '.join(sorted(unknown)) or 'none'}; missing: {', '.join(sorted(missing)) or 'none'}")
    if action is None:
        answer = ask(api, Call(request, "GET", {k: [v] for k, v in arguments.items()}))
        if api is training:
            return {"brief": CALENDAR_BRIEF, "today": datetime.date.today().isoformat(), **answer}
        return {"brief": VIDEO_BRIEF, "videos": answer}
    # Only what changed: the whole calendar would fill the conversation
    before = entries(api, ask(api, Call(request, "GET")))
    after = entries(api, ask(api, Call(request, "POST", body={**arguments, "action": action})))
    return {"done": True, "changed": {k: after.get(k) for k in sorted({*before, *after}) if before.get(k) != after.get(k)}}

def answer(request, method, params):
    if method == "initialize":
        wanted = params.get("protocolVersion")
        return {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                "serverInfo": {"name": "training", "title": "Training calendar", "version": "1"}, "instructions": INSTRUCTIONS.format(host=request.headers.get("Host", ""))}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [describe(name) for name in TOOLS]}
    if method == "tools/call" and params.get("name") in list(TOOLS):
        arguments = params.get("arguments") or {}
        try:
            if not isinstance(arguments, dict):
                raise ValueError("arguments must be an object")
            result, failed = json.dumps(use(request, params["name"], arguments), ensure_ascii=False), False
        except ValueError as e:         # for Claude to read and correct
            result, failed = str(e), True
        return {"content": [{"type": "text", "text": result}], "isError": failed}

def handle(request):
    if not request.claim("sub"):
        reply("403 Forbidden", {"error": "not signed in"})
    if request.method != "POST":
        reply("405 Method Not Allowed", {"error": "POST only"})
    # Another site's page can't send JSON here without CORS approval
    if request.headers.get_content_type() != "application/json":
        reply("415 Unsupported Media Type", {"error": "Content-Type must be application/json"})
    message = request.body(500000)
    if "id" not in message:             # a notification: nothing to answer
        reply("202 Accepted", None)
    params = message.get("params") or {}
    result = answer(request, message.get("method"), params) if isinstance(params, dict) else None
    known = {"result": result} if result is not None else {"error": {"code": -32601, "message": "unknown method or tool"}}
    reply("200 OK", {"jsonrpc": "2.0", "id": message["id"], **known})
