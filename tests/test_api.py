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

for _ in range(50):
    try:
        get("/")
        break
    except ConnectionRefusedError:
        time.sleep(0.1)
unittest.main(verbosity=2)
