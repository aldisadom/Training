# The API as the gateway calls it. `make test` runs this inside a container with empty data.
import http.client, json, time, unittest

ANNA, BEN = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002"

def person(sub):
    return {"OIDC_CLAIM_sub": sub, "OIDC_CLAIM_preferred_username": "Žana".encode()}

def call(method, path, headers={}, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", 8060, timeout=10)
    connection.request(method, path, None if body is None else json.dumps(body), headers)
    response = connection.getresponse()
    text = response.read()
    return response, json.loads(text) if response.getheader("Content-Type") == "application/json" else text

def get(path, headers={}):
    response, body = call("GET", path, headers)
    return response.status, body

def post(path, headers, body):
    response, answer = call("POST", path, {**headers, "X-Requested-With": "fetch"}, body)
    return response.status, answer

def new_video(**fields):
    status, videos = post("/videos", {}, {"action": "add", "url": "https://example.org/v", "title": "Plank", "group": "core", **fields})
    assert status == 200, videos
    return videos[0]["id"]

class Pages(unittest.TestCase):
    def test_pages(self):
        for path in ("/training.html", "/videos.html"):
            self.assertEqual(get(path)[0], 200)
        self.assertEqual(call("GET", "/")[0].getheader("Location"), "/training.html")

    def test_connect_page(self):
        # Without a login, so it holds nobody's data
        status, page = get("/mcp", {"Accept": "text/html,*/*"})
        self.assertEqual((status, b"claude-app" in page), (200, True))
        self.assertEqual(call("POST", "/mcp", {"Accept": "text/html", "Content-Type": "application/json"}, {"id": 1, "method": "ping"})[0].status, 403)

    def test_nothing_else_is_served(self):
        for path in ("/server.py", "/../server.py", "/data/videos.json", "/www/"):
            self.assertEqual(get(path)[0], 404, path)

class Videos(unittest.TestCase):
    def test_add_edit_delete(self):
        video = new_video(tags="Core, abs,core", uses=["legs_kg"])
        first = get("/videos")[1][0]
        self.assertEqual((first["id"], first["tags"], first["uses"]), (video, ["core", "abs"], ["legs_kg"]))
        edited = post("/videos", {}, {"action": "edit", "id": video, "url": "https://example.org/w", "title": "Side plank"})[1][0]
        self.assertEqual((edited["title"], edited["tags"]), ("Side plank", ["core", "abs"]))
        self.assertEqual((edited["group"], edited["uses"]), ("core", ["legs_kg"]))                # left out: kept
        self.assertNotIn(video, [v["id"] for v in post("/videos", {}, {"action": "delete", "id": video})[1]])

    def test_refused(self):
        self.assertEqual(call("POST", "/videos", {}, {"action": "add"})[0].status, 403)      # without X-Requested-With
        self.assertEqual(post("/videos", {}, {"action": "add", "url": "javascript:alert(1)"})[0], 400)
        self.assertEqual(post("/videos", {}, {"action": "delete", "id": "none"})[0], 404)
        self.assertEqual(post("/videos", {}, [1])[0], 400)

class Training(unittest.TestCase):
    def test_own_calendar_only(self):
        self.assertEqual(get("/training")[0], 403)
        self.assertEqual(get("/training", {"OIDC_CLAIM_sub": "../videos"})[0], 400)
        post("/training", person(ANNA), {"action": "note", "date": "2026-01-01", "note": "ąčę"})
        status, mine = get("/training", person(ANNA))
        self.assertEqual((status, mine["name"], mine["days"]["2026-01-01"]["note"]), (200, "Žana", "ąčę"))
        self.assertNotIn("2026-01-01", get("/training", person(BEN))[1]["days"])

    def test_claude_has_no_other_calendar(self):
        # The client "claude" is no way around, and a request that names a person changes nobody's calendar
        post("/training", person(ANNA), {"action": "note", "date": "2026-04-01", "note": "mine"})
        ben = {**person(BEN), "OIDC_CLAIM_azp": "claude"}
        self.assertEqual(get("/training?person=" + ANNA, ben)[0], 403)
        self.assertEqual(post("/training?person=" + ANNA, ben, {"action": "note", "date": "2026-04-01", "note": "changed"})[0], 403)
        self.assertNotIn("2026-04-01", get("/training", ben)[1]["days"])
        self.assertEqual(get("/training", person(ANNA))[1]["days"]["2026-04-01"]["note"], "mine")
        self.assertEqual(get("/training", {"OIDC_CLAIM_azp": "claude"})[0], 403)
        self.assertEqual(get("/training/people", ben)[0], 404)

    def test_exercise(self):
        me, video = person(BEN), new_video(uses=["legs_kg"])
        days = post("/training", me, {"action": "add", "date": "2026-02-01", "video": video, "sets": 3, "seconds": "20",
                                      "legs_kg": "4,5", "arms_kg": 3})[1]["days"]
        item = days["2026-02-01"]["items"][0]
        # Only the weights and bands that the video uses are kept
        self.assertEqual((item["title"], item["seconds"], item["legs_kg"], item["arms_kg"], item["done"]), ("Plank", 20, 4.5, None, False))
        self.assertEqual(post("/training", me, {"action": "edit", "id": item["id"], "sets": 0})[0], 400)
        self.assertEqual(post("/training", person(ANNA), {"action": "check", "id": item["id"], "done": True})[0], 404)
        days = post("/training", me, {"action": "edit", "id": item["id"], "date": "2026-02-02"})[1]["days"]
        self.assertNotIn("2026-02-01", days)
        self.assertTrue(post("/training", me, {"action": "check", "id": item["id"], "done": True})[1]["days"]["2026-02-02"]["items"][0]["done"])
        # A new plan for the day keeps what is done
        plan = {"action": "plan", "replace": True, "days": {"2026-02-02": [{"video": video}]}}
        for _ in range(2):
            items = post("/training", me, plan)[1]["days"]["2026-02-02"]["items"]
        self.assertEqual([i["done"] for i in items], [True, False])

    def test_days_plan_and_summary(self):
        me = person(ANNA)
        post("/training", me, {"action": "note", "date": "2026-03-01", "note": "ok"})
        self.assertEqual(list(get("/training?from=2026-03-01&to=2026-03-31", me)[1]["days"]), ["2026-03-01"])
        # A bad entry changes nothing
        before = get("/training", me)[1]
        plan = {"action": "plan", "days": {"2026-03-02": [{"video": new_video()}], "2026-03-03": [{"video": "none"}]}}
        self.assertEqual(post("/training", me, plan)[0], 404)
        self.assertEqual(get("/training", me)[1], before)
        self.assertEqual(post("/training", me, {"action": "summary", "text": "Good week"})[1]["summary"]["text"], "Good week")

class Mcp(unittest.TestCase):
    def rpc(self, who, method, **params):
        response, body = call("POST", "/mcp", {**person(who), "Content-Type": "application/json"}, {"jsonrpc": "2.0", "id": 7, "method": method, "params": params})
        self.assertEqual((response.status, body["id"]), (200, 7))
        return body

    def tool(self, who, name, **arguments):
        result = self.rpc(who, "tools/call", name=name, arguments=arguments)["result"]
        text = result["content"][0]["text"]
        return text if result["isError"] else json.loads(text)

    def test_protocol(self):
        start = self.rpc(ANNA, "initialize", protocolVersion="2025-06-18")["result"]
        self.assertEqual((start["protocolVersion"], start["capabilities"]), ("2025-06-18", {"tools": {}}))
        self.assertEqual(self.rpc(ANNA, "initialize", protocolVersion="2099-01-01")["result"]["protocolVersion"], "2025-11-25")
        self.assertIn("https://127.0.0.1:8060/mcp", start["instructions"])
        self.assertEqual(self.rpc(ANNA, "ping")["result"], {})
        self.assertEqual(self.rpc(ANNA, "nothing")["error"]["code"], -32601)
        self.assertEqual(self.rpc(ANNA, "tools/call", name="nothing")["error"]["code"], -32601)
        self.assertEqual(self.rpc(ANNA, "tools/call", name=["x"])["error"]["code"], -32601)
        headers = {**person(ANNA), "Content-Type": "application/json"}
        response, body = call("POST", "/mcp", headers, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual((response.status, body), (202, b""))

    def test_refused(self):
        message = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        self.assertEqual(call("POST", "/mcp", {"Content-Type": "application/json"}, message)[0].status, 403)     # nobody signed in
        self.assertEqual(call("POST", "/mcp", person(ANNA), message)[0].status, 415)
        self.assertEqual(call("GET", "/mcp", person(ANNA))[0].status, 405)
        self.assertEqual(call("POST", "/mcp", {**person(ANNA), "Content-Type": "application/json"}, [message])[0].status, 400)

    def test_calendar(self):
        video = new_video(uses=["legs_kg"])
        day = self.tool(ANNA, "plan_days", days={"2026-06-01": [{"video": video, "sets": 2, "legs_kg": 4}]})["changed"]["2026-06-01"]
        item = day["items"][0]["id"]
        self.assertEqual(self.tool(ANNA, "check_exercise", id=item, done=True)["changed"]["2026-06-01"]["items"][0]["done"], True)
        self.assertEqual(list(self.tool(ANNA, "edit_exercise", id=item, date="2026-06-02")["changed"]), ["2026-06-01", "2026-06-02"])
        # From a weight to none; the published schema allows it
        self.assertIsNone(self.tool(ANNA, "edit_exercise", id=item, legs_kg=None)["changed"]["2026-06-02"]["items"][0]["legs_kg"])
        schemas = {t["name"]: t["inputSchema"]["properties"] for t in self.rpc(ANNA, "tools/list")["result"]["tools"]}
        self.assertIn("null", schemas["edit_exercise"]["legs_kg"]["type"])
        self.tool(ANNA, "write_note", date="2026-06-02", note="gerai ė")
        read = self.tool(ANNA, "read_calendar", **{"from": "2026-06-01", "to": "2026-06-30"})
        self.assertEqual((list(read["days"]), read["days"]["2026-06-02"]["note"]), (["2026-06-02"], "gerai ė"))
        self.assertIn("4 to 5 exercises", read["brief"])
        # Another person sees and changes nothing of it
        self.assertEqual(self.tool(BEN, "read_calendar", **{"from": "2026-06-01", "to": "2026-06-30"})["days"], {})
        self.assertEqual(self.tool(BEN, "delete_exercise", id=item), "no exercise with this id")
        self.assertIn("unknown: person", self.tool(BEN, "write_note", date="2026-06-02", note="x", person=ANNA))
        self.assertIn("missing: to", self.tool(ANNA, "read_calendar", **{"from": "2026-06-01"}))
        self.assertIn("YYYY-MM-DD", self.tool(ANNA, "add_exercise", date="tomorrow", video=video))
        self.tool(ANNA, "delete_exercise", id=item)

    def test_videos(self):
        video, = self.tool(ANNA, "add_video", url="https://example.org/m", title="Lunge", group="legs", tags=["quads"])["changed"]
        edited = self.tool(ANNA, "edit_video", id=video, title="Side lunge")["changed"][video]
        self.assertEqual((edited["title"], edited["group"], edited["tags"]), ("Side lunge", "legs", ["quads"]))
        self.assertIn("http", self.tool(ANNA, "edit_video", id=video, url="javascript:alert(1)"))
        read = self.tool(BEN, "read_videos")
        self.assertEqual(read["videos"][0]["title"], "Side lunge")
        self.assertIn("Starting position:", read["brief"])
        self.assertEqual(self.tool(ANNA, "delete_video", id=video)["changed"], {video: None})

for _ in range(50):
    try:
        get("/")
        break
    except ConnectionRefusedError:
        time.sleep(0.1)
unittest.main(verbosity=2)
