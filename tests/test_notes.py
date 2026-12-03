"""Checks for engram_notes (step 13). Run: python3 -m pytest -q test_notes.py (needs no repo)."""
import json, os, sqlite3, subprocess, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "kit_tools")
sys.path.insert(0, ROOT)
import engram_notes as EN


def mem(lines, speakers=("Maya", "Rohan")):
    m = EN.Notes(speakers=speakers)
    for lid, turn, sp, text in lines: m.add_line(lid, turn, sp, text, "10:00 am on 2 March, 2025")
    return m


L = [("D1:1.1", "D1:1", "Rohan", "Where do you live now?"),
     ("D1:2.1", "D1:2", "Maya", "I live in Banashankari."),
     ("D1:2.2", "D1:2", "Maya", "My father retired from the electricity board in 2023."),
     ("D1:3.1", "D1:3", "Rohan", "How is your dad?"),
     ("D1:4.1", "D1:4", "Maya", "Ananya moved to Bengaluru."),
     ("D1:4.2", "D1:4", "Maya", "She teaches science."),
     ("D2:1.1", "D2:1", "Maya", "I moved to Jayanagar last month."),
     ("D2:2.1", "D2:2", "Rohan", "I thought he retired in 2022."),
     ("D2:3.1", "D2:3", "Maya", "Kavita is my manager.")]


def test_add_checks_line_quote_and_person():
    m = mem(L)
    n = m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "live in Banashankari")
    assert m.current() == {"Maya": ["Lives in Banashankari"]}
    with pytest.raises(EN.Refused, match="question"): m.add("D1", "Rohan", "x", "D1:1.1", "Where do you")
    with pytest.raises(EN.Refused, match="not copied"): m.add("D1", "Maya", "Lives in Pune", "D1:2.1", "live in Pune")
    with pytest.raises(EN.Refused, match="not named"): m.add("D1", "Rohan", "Lives in Banashankari", "D1:2.1", "Banashankari")
    with pytest.raises(EN.Refused, match="this chat"): m.add("D1", "Maya", "x", "D2:1.1", "moved to Jayanagar")
    with pytest.raises(EN.Refused, match="already"): m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "Banashankari")


def test_family_words_and_name_lines():
    m = mem(L)
    m.add("D1", "Maya's father", "Retired", "D1:2.2", "My father retired")
    with pytest.raises(EN.Refused, match="not named"): m.add("D1", "Rohan's father", "Retired", "D1:2.2", "My father retired")
    m.add("D1", "Ananya", "Teaches science", "D1:4.2", "teaches science")     # step 14: code finds D1:4.1 itself
    with pytest.raises(EN.Refused, match="not named"): m.add("D1", "Kavita", "Teaches", "D1:4.2", "teaches science", name_line="D1:2.1")


def test_replace_end_correct_keep_history_and_never_delete():
    m = mem(L)
    a = m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "live in Banashankari")
    view = {d["id"] for d in m.open_notes()}
    b = m.replace("D2", view, a, "Lives in Jayanagar", "D2:1.1", "moved to Jayanagar")
    assert m.current() == {"Maya": ["Lives in Jayanagar"]}
    assert m.state(a) == dict(state="replaced", by="D2:1.1", on="10:00 am on 2 March, 2025", new=b)
    with pytest.raises(EN.Refused, match="not open"): m.end("D2", view, a, "D2:1.1", "moved")
    with pytest.raises(EN.Refused, match="not shown"): m.end("D2", view, b, "D2:1.1", "moved")
    view = {d["id"] for d in m.open_notes()}
    m.end("D2", view, b, "D2:1.1", "moved")
    assert m.current() == {}
    assert [h["state"]["state"] for h in m.history()] == ["replaced", "ended"]
    with pytest.raises(sqlite3.DatabaseError): m.db.execute("DELETE FROM notes")
    with pytest.raises(sqlite3.DatabaseError): m.db.execute("UPDATE note_events SET why='x'")


def test_same_person_groups_notes():
    m = mem(L)
    m.add("D1", "Maya's father", "Retired", "D1:2.2", "My father retired")
    m.add("D1", "Ananya", "Teaches science", "D1:4.2", "teaches science", name_line="D1:4.1")
    with pytest.raises(EN.Refused, match="both"): m.same_person("D1", "Maya's father", "Ananya", "D1:2.2")
    assert set(m.current()) == {"Maya's father", "Ananya"}


def test_harness_replay_with_a_mock(tmp_path):
    repo = os.environ.get("REPO", ROOT)
    conv = os.environ.get("CONV", os.path.join(ROOT, "tests", "notes_data", "conversation_maya.json"))
    replies = [json.dumps({"add": [{"person": "Maya", "note": "Lives in Banashankari", "line": "D1:3.1", "quote": "flat in Banashankari"},
                                   {"person": "Maya", "note": "Rent is 32,000", "line": "D1:5.1", "quote": "The rent is 32,000"},
                                   {"person": "Rohan", "note": "Lives in Indiranagar", "line": "D1:2.1", "quote": "Indiranagar"}]}),
               "thinking... " + json.dumps({"add": [], "end": [{"id": "N9", "line": "D2:2.1", "quote": "commute"}]}),
               json.dumps({"replace": [{"id": "N2", "note": "Rent is 33,000", "line": "D3:2.1", "quote": "the last class"}]}),
               json.dumps({}), json.dumps({"add": []}), json.dumps({"add": []})]
    # step 16: a background review after chats 2, 4 and 6 (flags only); insert its replies in order
    rv = json.dumps({"add": [], "flag": [{"kind": "stale", "id": "N1", "line": "D2:2.1", "why": "test flag"}, {"kind": "stale", "id": "N99", "why": "no such note"}]})
    replies = replies[:2] + [rv] + replies[2:4] + [json.dumps({"flag": []})] + replies[4:6] + [json.dumps({})]
    out = tmp_path / "o.json"
    import shutil   # a stand-in for the anthropic client, next to copies of the code: it hands out the replies in order
    shutil.copy(os.path.join(KIT, "writer_notes.py"), tmp_path / "writer_notes.py")
    shutil.copy(os.path.join(ROOT, "engram_notes.py"), tmp_path / "engram_notes.py")
    json.dump(replies, open(tmp_path / "queue.json", "w"))
    (tmp_path / "anthropic.py").write_text(
        "import json, os, types\nQ = os.path.join(os.path.dirname(__file__), 'queue.json')\n"
        "class Anthropic:\n    def __init__(self, **k): self.messages = self\n"
        "    def create(self, **k):\n        q = json.load(open(Q)); t = q.pop(0); json.dump(q, open(Q, 'w'))\n"
        "        return types.SimpleNamespace(content=[types.SimpleNamespace(type='text', text=t)], stop_reason='end_turn',\n"
        "                                     usage=types.SimpleNamespace(input_tokens=100, output_tokens=10))\n")
    r = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "writer_notes.py"), repo, conv, str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    d = json.load(open(out))
    assert d["record_problems"] == []
    assert d["current"] == {"Maya": ["Lives in Banashankari", "Rent is 33,000"]}
    res = [(x["action"], x["applied"], x["result"]) for x in d["decisions"]]
    assert ("add", False, "a question is never a source") in res      # Rohan's question line
    assert ("end", False, "the note was not shown") in res
    assert any(e["kind"] == "refused" for e in d["events"])
    assert [r["applied"] for r in d["reviews"]] == [True, False] and len(d["open_flags"]) == 1      # a flag changes nothing
    assert d["current"]["Maya"][0] == "Lives in Banashankari"
    r2 = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "writer_notes.py"), repo, conv, str(tmp_path / "o2.json"), str(out)], capture_output=True, text=True)
    assert r2.returncode == 0 and json.load(open(tmp_path / "o2.json"))["current"] == d["current"]   # replay of a saved run gives the same
    bad = json.load(open(out)); k = list(bad["replies"]["claude-sonnet-5-5"]); bad["replies"]["claude-sonnet-5-5"] = {k[0] + " x": "{}"}
    json.dump(bad, open(tmp_path / "bad.json", "w"))
    r3 = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "writer_notes.py"), repo, conv, str(tmp_path / "o3.json"), str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r3.returncode != 0 and "replay prompt differs" in r3.stderr
    # step R2s: the writer keeps the conversation's turns, lines and search index in its store, beside out.json; append-only
    db = sqlite3.connect(tmp_path / "o.sqlite")
    nturns = sum(len(c["turns"]) for c in json.load(open(conv))["chats"])
    assert db.execute("SELECT count(*) FROM turns").fetchone()[0] == nturns
    assert db.execute("SELECT count(*) FROM said_lines").fetchone()[0] >= nturns
    assert db.execute("SELECT count(*) FROM turns_fts WHERE turns_fts MATCH '\"banashankari\"'").fetchone()[0] >= 1
    for sql in ("UPDATE turns SET body='x'", "DELETE FROM turns", "UPDATE said_lines SET text='x'", "DELETE FROM said_lines"):
        try: db.execute(sql); assert False, sql
        except sqlite3.DatabaseError as e: assert "never" in str(e)
    r4 = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "writer_notes.py"), repo, conv, str(out)], capture_output=True, text=True)
    assert r4.returncode != 0 and "never overwritten" in r4.stderr                              # a store is never overwritten


def test_the_speaker_on_a_line_about_no_one_else():
    m = mem(L + [("D3:1.1", "D3:1", "Maya", "A two-bedroom flat near the metro."), ("D3:1.2", "D3:1", "Maya", "Kavita approved the trial."),
                 ("D3:1.3", "D3:1", "Maya", "Her rent is 14,500.")])
    m.add("D2", "Kavita", "Is Maya's manager", "D2:3.1", "Kavita is my manager")
    m.add("D3", "Maya", "Lives in a two-bedroom flat", "D3:1.1", "A two-bedroom flat")
    with pytest.raises(EN.Refused, match="not named"): m.add("D3", "Maya", "Approved the trial", "D3:1.2", "approved the trial")
    with pytest.raises(EN.Refused, match="not named"): m.add("D3", "Maya", "Pays 14,500 rent", "D3:1.3", "rent is 14,500")


def test_review_fixes():
    m = mem(L + [("D3:1.1", "D3:1", "Maya", "Banashankari is far."), ("D3:1.2", "D3:1", "Maya", "My dad volunteers on Wednesdays."),
                 ("D3:2.1", "D3:2", "Rohan", "Meera started a 5K group.")])
    with pytest.raises(EN.Refused, match="not named"): m.add("D3", "Ana", "Is far", "D3:1.1", "is far")   # whole words only
    m.add("D1", "Maya's father", "Retired", "D1:2.2", "My father retired")
    m.add("D3", "Maya's dad", "Volunteers on Wednesdays", "D3:1.2", "volunteers on Wednesdays")
    assert set(m.current()) == {"Maya's father"} and len(m.current()["Maya's father"]) == 2   # one form for a relative
    a = m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "live in Banashankari")
    view = {d["id"] for d in m.open_notes()}
    with pytest.raises(EN.Refused, match="not named"): m.replace("D3", view, a, "Trains for a 5K", "D3:2.1", "5K group")   # wrong person
    with pytest.raises(Exception): m.db.execute("INSERT OR REPLACE INTO notes(id, person, text, line, quote, said_on, n) VALUES ('N1','x','x','D1:2.1','x','',1)")
    with pytest.raises(Exception): m.db.execute("DELETE FROM people")


def test_step14_names_and_found_name_lines():
    m = mem([("D1:1.1", "D1:1", "Rohan", "Have you heard about Ananya?"),
             ("D1:2.1", "D1:2", "Maya", "She got the transfer."),
             ("D1:2.2", "D1:2", "Maya", "She starts at Lakeview in October."),
             ("D1:2.3", "D1:2", "Maya", "My cousin Arjun is staying with me."),
             ("D2:1.1", "D2:1", "Maya", "Arjun moved to a hostel."),
             ("D2:1.2", "D2:1", "Maya", "I like it here."),
             ("D2:1.3", "D2:1", "Maya", "She still visits.")])
    m.add("D1", "Ananya", "Works at Lakeview", "D1:2.2", "starts at Lakeview")                    # name line found by code (Rohan's question)
    with pytest.raises(EN.Refused, match="not named"): m.add("D1", "Maya", "Works at Lakeview", "D1:2.2", "starts at Lakeview")   # not as speaker
    m.add("D1", "Maya's cousin", "Named Arjun", "D1:2.3", "My cousin Arjun")
    m.add("D2", "Maya's cousin", "Lives in a hostel", "D2:1.1", "moved to a hostel")                  # "Arjun" now names the cousin
    assert m.current()["Maya's cousin"] == ["Named Arjun", "Lives in a hostel"]
    with pytest.raises(EN.Refused, match="not named"): m.add("D2", "Maya", "Still visits", "D2:1.3", "still visits")   # "I" line is no name line for "she"


def test_step14_review_wrong_person_cases():
    m = mem([("D1:1.1", "D1:1", "Rohan", "What about your parents?"),
             ("D1:2.1", "D1:2", "Maya", "My mother is well."),
             ("D1:2.2", "D1:2", "Maya", "My father has started volunteering."),
             ("D1:2.3", "D1:2", "Maya", "He retired in 2023."),
             ("D1:2.4", "D1:2", "Maya", "Meera started her 5K group."),
             ("D1:2.5", "D1:2", "Maya", "I now walk alone."),
             ("D1:2.6", "D1:2", "Maya", "My brother lives in Nagpur."),
             ("D2:1.1", "D2:1", "Maya", "She still visits.")])
    m.add("D1", "Maya's mother", "Is well", "D1:2.1", "My mother is well")
    m.add("D1", "Maya's father", "Retired in 2023", "D1:2.3", "retired in 2023")                 # nearest named line is the father
    with pytest.raises(EN.Refused): m.add("D1", "Maya's mother", "Retired in 2023", "D1:2.3", "retired in 2023")   # nearer line names the father
    with pytest.raises(EN.Refused): m.add("D1", "Maya's mother", "Volunteers", "D1:2.2", "started volunteering")
    m.add("D1", "Meera", "Trains for a 5K", "D1:2.4", "5K group")
    with pytest.raises(EN.Refused): m.add("D1", "Meera", "Walks alone", "D1:2.5", "walk alone")      # an "I" line is about its speaker
    with pytest.raises(EN.Refused, match="name"): m.add("D1", "Maya's brother", "Named Kiran", "D1:2.6", "My brother")   # the name is not in the line
    with pytest.raises(EN.Refused): m.add("D2", "Meera", "Still visits", "D2:1.1", "still visits")   # never borrows a name from another chat
    assert EN._NAMED.match("Named after his grandfather") is None


def test_step16_flags_change_nothing():
    m = mem(L)
    a = m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "live in Banashankari")
    m.add("D1", "Maya's father", "Retired", "D1:2.2", "My father retired")
    before = m.current()
    m.flag("stale", "moved later", note_id=a, line="D2:1.1")
    m.flag("same_person", "maybe the same", a="Maya", b="Maya's father")
    assert m.current() == before and m.state(a)["state"] == "open" and len(m.open_flags()) == 2
    with pytest.raises(EN.Refused): m.flag("delete", "x", note_id=a)
    with pytest.raises(EN.Refused): m.flag("stale", "x", note_id="N99")
    with pytest.raises(EN.Refused): m.flag("same_person", "x", a="Maya", b="Nobody")
    view = {d["id"] for d in m.open_notes()}
    m.end("D2", view, a, "D2:1.1", "moved to Jayanagar")
    assert len(m.open_flags()) == 1   # the flag on an ended note is no longer shown; its event stays
    assert sum(e["kind"] == "flagged" for e in m.events()) == 2


def test_step16_review_cannot_bring_back_a_closed_note_or_make_a_person():
    m = mem(L)
    a = m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "live in Banashankari")
    view = {d["id"] for d in m.open_notes()}
    m.replace("D2", view, a, "Lives in Jayanagar", "D2:1.1", "moved to Jayanagar")
    with pytest.raises(EN.Refused, match="cannot bring it back"):
        m.add("D1", "Maya", "Lives in Banashankari", "D1:2.1", "live in Banashankari", decided_by="review")
    with pytest.raises(EN.Refused, match="known person"):
        m.add("D2", "Kavita", "Is a manager", "D2:3.1", "Kavita is my manager", decided_by="review")
    with pytest.raises(EN.Refused, match="already flagged"):
        m.flag("stale", "x", note_id=m.open_notes()[0]["id"]); m.flag("STALE", "y", note_id=m.open_notes()[0]["id"])


def test_one_parser_takes_the_final_answer():
    import importlib.util, types
    src = open(os.path.join(KIT, "writer_notes.py")).read()
    body = src[src.index("def parse("):src.index("def s(v)")]
    ns = {"json": json}; exec(body, ns)
    assert ns["parse"]('{"add": []} Correction, final: {"add": [{"person": "A"}]}') == {"add": [{"person": "A"}]}
    assert ns["parse"]('nothing to do: {}') == {}
    assert ns["parse"]('{"weird": 1}') is None


def test_step17_links_are_checked_dated_and_never_deleted():
    m = mem([("D1:1.1", "D1:1", "Maya", "Kavita is my manager at Northwind Traders."),
             ("D1:1.2", "D1:1", "Maya", "My brother lives in Nagpur."),
             ("D1:1.3", "D1:1", "Maya", "The weather is good."),
             ("D2:1.1", "D2:1", "Maya", "My brother moved to Pune."),
             ("D2:1.2", "D2:1", "Rohan", "Does Kavita still work there?")])
    a = m.add_link("D1", "Maya", "reports to", "Kavita", "D1:1.1", "Kavita is my manager", dst_kind="person")
    m.add_link("D1", "Maya", "works at", "Northwind Traders", "D1:1.1", "at Northwind Traders", dst_kind="organisation")
    b = m.add_link("D1", "Maya's brother", "lives in", "Nagpur", "D1:1.2", "lives in Nagpur", dst_kind="place")
    with pytest.raises(EN.Refused, match="not named"): m.add_link("D1", "Maya", "works at", "Acme", "D1:1.3", "weather is good", dst_kind="organisation")
    with pytest.raises(EN.Refused, match="already"): m.add_link("D1", "Maya", "reports to", "Kavita", "D1:1.1", "my manager", dst_kind="person")
    with pytest.raises(EN.Refused, match="question"): m.add_link("D2", "Kavita", "works at", "Northwind Traders", "D2:1.2", "Kavita still work", dst_kind="organisation")
    assert m.things() == {"Northwind Traders": "organisation", "Nagpur": "place"} and "Kavita" in m.people()
    view = {d["id"] for d in m.open_links()}
    c = m.replace_link("D2", view, b, "lives in", "Pune", "D2:1.1", "moved to Pune", dst_kind="place")
    assert [l["dst"] for l in m.open_links() if l["src"] == "Maya's brother"] == ["Pune"] and m.state(b)["state"] == "replaced"
    g = m.graph()
    assert {"src": "Maya's brother", "relation": "brother of", "dst": "Maya"}.items() <= next(e for e in g["edges"] if e["id"] is None).items()
    with pytest.raises(Exception): m.db.execute("DELETE FROM links")
    with pytest.raises(Exception): m.db.execute("UPDATE things SET kind='x'")
    assert len(m.link_history()) == 4 and m.check_record() == []


def test_step17_review_fixes_for_links():
    m = mem([("D1:1.1", "D1:1", "Maya", "I work at Northstar Foods."),
             ("D1:1.2", "D1:1", "Maya", "My brother Ravi works for RouteBridge."),
             ("D1:1.3", "D1:1", "Maya", "I joined Cedar Lane Community Garden."),
             ("D2:1.1", "D2:1", "Rohan", "How is the garden?"),
             ("D2:2.1", "D2:2", "Maya", "The garden is thriving and I still coordinate volunteers there."),
             ("D2:2.2", "D2:2", "Maya", "Ravi now lives in Wakad.")])
    with pytest.raises(EN.Refused, match="unknown kind"): m.add_link("D1", "Maya", "works at", "Northstar Foods", "D1:1.1", "Northstar Foods", dst_kind="company")
    with pytest.raises(EN.Refused, match="unknown kind"): m.add_link("D1", "Maya", "works at", "Northstar Foods", "D1:1.1", "Northstar Foods")
    m.add_link("D1", "Maya", "works at", "Northstar Foods", "D1:1.1", "Northstar Foods", dst_kind="organisation")
    with pytest.raises(EN.Refused, match="not named"): m.add_link("D1", "Maya", "works at", "Northstar Widgets", "D1:1.1", "Northstar Foods", dst_kind="organisation")
    m.add("D1", "Maya's brother", "Named Ravi", "D1:1.2", "My brother Ravi")
    m.add_link("D1", "Ravi", "works at", "RouteBridge", "D1:1.2", "works for RouteBridge", dst_kind="organisation")
    assert "Ravi" not in m.people() and m.open_links()[-1]["src"] == "Maya's brother"            # the given name is the relative
    m.add_link("D1", "Maya", "member of", "Cedar Lane Community Garden", "D1:1.3", "Cedar Lane Community Garden", dst_kind="group")
    m.add_link("D2", "Maya", "coordinates volunteers at", "cedar lane community garden", "D2:2.1", "coordinate volunteers", dst_kind="group")
    assert list(m.things()) == ["Northstar Foods", "RouteBridge", "Cedar Lane Community Garden"]   # "the garden" is the known one
    with pytest.raises(EN.Refused, match="no such note"): m.replace("D2", {"L1"}, "L1", "x", "D2:2.1", "garden")
    m.add_link("D2", "Ravi", "lives in", "Wakad", "D2:2.2", "lives in Wakad", dst_kind="place")
    m.flag("stale", "maybe", note_id="L1")
    with pytest.raises(EN.Refused): m.flag("detail", "x", note_id="L2")


def test_step18_a_thing_named_once_in_the_chat_and_links_ride_on_notes(tmp_path):
    m = mem([("D1:1.1", "D1:1", "Maya", "I am now on the garden committee."),
             ("D1:1.2", "D1:1", "Maya", "It is Cedar Lane Community Garden."),
             ("D2:1.1", "D2:1", "Maya", "The committee meets often.")])
    m.add_link("D1", "Maya", "is on the committee of", "Cedar Lane Community Garden", "D1:1.1", "on the garden committee", dst_kind="group")
    with pytest.raises(EN.Refused): m.add_link("D2", "Maya", "chairs", "Hill Road Club", "D2:1.1", "committee meets", dst_kind="group")
    # the harness: a link given alone is refused; a link on a note is added with the note's line and quote
    repo = os.environ.get("REPO", ROOT); conv = os.path.join(ROOT, "tests", "notes_data", "conversation_leah.json")
    import shutil
    shutil.copy(os.path.join(KIT, "writer_notes.py"), tmp_path / "writer_notes.py"); shutil.copy(os.path.join(ROOT, "engram_notes.py"), tmp_path / "engram_notes.py")
    r1 = json.dumps({"add": [{"person": "Leah", "note": "Reports to Sanjay", "link": {"relation": "reports to", "to": "Sanjay", "to_kind": "person"},
                              "line": "D1:21.3", "quote": "my manager Sanjay"}],
                     "link": [{"from": "Leah", "relation": "works at", "to": "Northstar Foods", "to_kind": "organisation", "line": "D1:21.1", "quote": "Northstar Foods"}]})
    json.dump([r1] + [json.dumps({})] * 12, open(tmp_path / "queue.json", "w"))
    (tmp_path / "anthropic.py").write_text(
        "import json, os, types\nQ = os.path.join(os.path.dirname(__file__), 'queue.json')\n"
        "class Anthropic:\n    def __init__(self, **k): self.messages = self\n"
        "    def create(self, **k):\n        q = json.load(open(Q)); t = q.pop(0); json.dump(q, open(Q, 'w'))\n"
        "        return types.SimpleNamespace(content=[types.SimpleNamespace(type='text', text=t)], stop_reason='end_turn',\n"
        "                                     usage=types.SimpleNamespace(input_tokens=100, output_tokens=10))\n")
    r = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "writer_notes.py"), repo, conv, str(tmp_path / "o.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    d = json.load(open(tmp_path / "o.json"))
    assert d["current"]["Leah"] == ["Reports to Sanjay"]
    assert [(l["src"], l["relation"], l["dst"], l["line"]) for l in d["links"]] == [("Leah", "reports to", "Sanjay", "D1:21.3")]
    assert any(x["action"] == "link" and not x["applied"] and "only with its note" in x["result"] for x in d["decisions"])


def test_step18_review_fixes():
    m = mem([("D1:1.1", "D1:1", "Maya", "I work at Brook Mills."),
             ("D1:1.2", "D1:1", "Maya", "Weekends I help at the Fen Road Allotment."),
             ("D1:2.1", "D1:2", "Maya", "My boss is Priya Shah."),
             ("D1:3.1", "D1:3", "Maya", "Priya Shah is kind."),
             ("D2:1.1", "D2:1", "Maya", "I moved to Hallow Street."),
             ("D2:1.2", "D2:1", "Maya", "I left Brook Mills and joined Larch Works.")])
    # a thing named elsewhere in the chat but with none of its words in the cited line or its window is refused
    with pytest.raises(EN.Refused): m.add_link("D1", "Maya", "works at", "Fen Road Allotment", "D1:3.1", "Priya Shah", dst_kind="place")
    # a link rides on its note: its other end must be in the note, and it starts at the note's person
    n1 = m.add("D1", "Maya", "Works at Brook Mills", "D1:1.1", "Brook Mills")
    with pytest.raises(EN.Refused): m.add_link("D1", "Maya", "works at", "Larch Works", "D1:1.1", "Brook Mills", dst_kind="organisation", note=n1)
    l1 = m.add_link("D1", "Maya", "works at", "Brook Mills", "D1:1.1", "Brook Mills", dst_kind="organisation", note=n1)
    assert m.paired_link(n1) == l1
    # replacing the note closes its link (by code, dated); a new link pairs with the new note
    view = {d["id"] for d in m.open_notes()} | {d["id"] for d in m.open_links()}
    n2 = m.replace("D2", view, n1, "Works at Larch Works", "D2:1.2", "joined Larch Works")
    assert m.state(l1)["state"] == "ended" and m.paired_link(n1) is None
    l2 = m.add_link("D2", "Maya", "works at", "Larch Works", "D2:1.2", "joined Larch Works", dst_kind="organisation", note=n2)
    assert [l["id"] for l in m.open_links()] == [l2] and m.paired_link(n2) == l2
    assert [h["state"]["state"] for h in m.link_history()] == ["ended", "open"]
    # a link cannot be ended on its own
    with pytest.raises(EN.Refused): m.end("D2", view | {l2}, l2, "D2:1.2", "left Brook Mills")
    assert not m.check_record()


def test_step18_a_new_link_says_which_link_it_follows():
    m = mem([("D1:1.1", "D1:1", "Maya", "I work at Brook Mills."), ("D2:1.1", "D2:1", "Maya", "I left Brook Mills and joined Larch Works.")])
    n1 = m.add("D1", "Maya", "Works at Brook Mills", "D1:1.1", "Brook Mills")
    l1 = m.add_link("D1", "Maya", "works at", "Brook Mills", "D1:1.1", "Brook Mills", dst_kind="organisation", note=n1)
    view = {d["id"] for d in m.open_notes()} | {d["id"] for d in m.open_links()}
    n2 = m.replace("D2", view, n1, "Works at Larch Works", "D2:1.1", "joined Larch Works")
    l2 = m.add_link("D2", "Maya", "works at", "Larch Works", "D2:1.1", "joined Larch Works", dst_kind="organisation", note=n2)
    assert any(e["note"] == l2 and e["kind"] == "added" and f"follows {l1}" in e["why"] for e in m.events())
