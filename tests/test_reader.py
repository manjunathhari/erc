"""Reader R3b tests (R3 tests, the prompt wording test changed for R3b) (no model): a stand-in anthropic module plays scripted replies through the real reader_notes.py."""
import json, os, sqlite3, subprocess, sys
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "kit_tools")
DATA = os.path.join(ROOT, "tests", "notes_data")

FAKE = '''import json, os, types
D = os.path.dirname(__file__)
class _B:
    def __init__(self, d): self.d = d; self.type = d["type"]; self.text = d.get("text", "")
    def model_dump(self, exclude_none=True): return dict(self.d)
class Anthropic:
    def __init__(self, **k): self.messages = self
    def create(self, **kw):
        q = json.load(open(os.path.join(D, "queue.json"))); t = q.pop(0); json.dump(q, open(os.path.join(D, "queue.json"), "w"))
        forced = None
        if isinstance(t, dict): forced, t = t["stop"], t["content"]          # a scripted stop reason, e.g. max_tokens
        log = json.load(open(os.path.join(D, "log.json"))) if os.path.exists(os.path.join(D, "log.json")) else []
        log.append(dict(tool_choice=kw.get("tool_choice"), cache=kw["system"][0].get("cache_control"), n=len(kw["messages"]),
                        last=kw["messages"][-1])); json.dump(log, open(os.path.join(D, "log.json"), "w"))
        stop = forced or ("tool_use" if any(b["type"] == "tool_use" for b in t) else "end_turn")
        return types.SimpleNamespace(content=[_B(b) for b in t], stop_reason=stop,
                                     usage=types.SimpleNamespace(input_tokens=50, output_tokens=20, cache_creation_input_tokens=0, cache_read_input_tokens=2000))
'''


def T(text): return {"type": "text", "text": text}
def U(i, name, **inp): return {"type": "tool_use", "id": f"tu{i}", "name": name, "input": inp}
def A(text): return [T(text)]                     # R3: the answer is a plain text reply
def S(i, **inp): return [U(i, "search_conversation", **inp)]


STORE = {
    "people": ["Wren", "Wren's sister"],
    "groups": [],
    "history": [
        dict(id="N1", person="Wren", text="Lives in Corby", line="D1:1.1", quote="I live in Corby", said_on="10:00 am on 3 February, 2025", state=dict(state="replaced")),
        dict(id="N2", person="Wren", text="Lives in Ely", line="D2:1.1", quote="moved to Ely", said_on="10:00 am on 2 June, 2025", state=dict(state="open")),
        dict(id="N3", person="Wren's sister", text="Named Tamsin", line="D1:2.1", quote="my sister Tamsin", said_on="10:00 am on 3 February, 2025", state=dict(state="open")),
        dict(id="N4", person="Wren", text="Owns a red van", line="D1:1.2", quote="a red van", said_on="10:00 am on 3 February, 2025", state=dict(state="corrected")),
    ],
    "events": [
        dict(n=1, kind="replaced", note="N1", other="N2", line="D2:1.1", said_on="10:00 am on 2 June, 2025", quote="moved to Ely", why="", decided_by="model"),
        dict(n=2, kind="corrected", note="N4", other=None, line="D2:2.1", said_on="10:00 am on 2 June, 2025", quote="it was blue, not red", why="", decided_by="model"),
        dict(n=3, kind="ended", note="L1", other=None, line="D2:1.1", said_on="10:00 am on 2 June, 2025", quote="moved to Ely", why="", decided_by="code"),
    ],
    "link_history": [
        dict(id="L1", src="Wren", relation="lives in", dst="Corby", line="D1:1.1", quote="I live in Corby", said_on="10:00 am on 3 February, 2025", note="N1", state=dict(state="ended")),
        dict(id="L2", src="Wren", relation="lives in", dst="Ely", line="D2:1.1", quote="moved to Ely", said_on="10:00 am on 2 June, 2025", note="N2", state=dict(state="open")),
    ],
}
CONV = {"speakers": ["Wren", "Odo"], "chats": [
    {"session": 1, "date": "10:00 am on 3 February, 2025", "turns": [
        {"id": "D1:1", "speaker": "Wren", "text": "I live in Corby. I have a red van."},
        {"id": "D1:2", "speaker": "Wren", "text": "My sister Tamsin keeps bees."}]},
    {"session": 2, "date": "10:00 am on 2 June, 2025", "turns": [
        {"id": "D2:1", "speaker": "Wren", "text": "I moved to Ely in May."},
        {"id": "D2:2", "speaker": "Wren", "text": "About the van: it was blue, not red."},
        {"id": "D2:3", "speaker": "Odo", "text": "Tamsin sold honey at the fair."}]}]}


def run(tmp_path, queue, questions, asked="10 June 2025", replay=None):
    for name, obj in (("store.json", STORE), ("conv.json", CONV), ("queue.json", queue),
                      ("qs.json", dict(asked_on=asked, questions=[dict(id=i + 1, q=q) for i, q in enumerate(questions)]))):
        json.dump(obj, open(tmp_path / name, "w"))
    (tmp_path / "anthropic.py").write_text(FAKE)
    import shutil; shutil.copy(os.path.join(KIT, "reader_notes.py"), tmp_path / "reader_notes.py")
    if (tmp_path / "log.json").exists(): os.remove(tmp_path / "log.json")
    args = [sys.executable, "-E", "-P", str(tmp_path / "reader_notes.py"), ROOT, str(tmp_path / "conv.json"), str(tmp_path / "store.json"),
            str(tmp_path / "qs.json"), str(tmp_path / "out.json")] + ([str(replay)] if replay else [])
    r = subprocess.run(args, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    (tmp_path / "stdout.txt").write_text(r.stdout)
    log = json.load(open(tmp_path / "log.json")) if (tmp_path / "log.json").exists() else []
    return json.load(open(tmp_path / "out.json")), log


def test_r3_checks_on_cited_ids(tmp_path):
    queue = [
        A("Ely [N2] [L2]."),                                            # 1 ok
        A("Corby until June [N1], then Ely [D2:1.1]."),                 # 2 closed note cited for history: ok (no as_of in R3)
        S(1, words="honey fair"), A("She sold honey [D2:3.1]."),         # 3 a searched line: ok
        A("Not known."),                                                # 4 nothing cited: ok (R3: free text)
        A("Probably yes, an inference: she keeps bees [N3] [D1:2.1]."), # 5 a labelled inference resting on cited ids: ok
        A("Ely [N9]."),                                                 # 6 no such id: fails
        A("Honey [D2:3.1]."),                                           # 7 a line never shown in this question: fails
    ]
    out, log = run(tmp_path, queue, [f"q{i}" for i in range(1, 8)])
    r = out["results"]
    assert [x["checks"] for x in r] == ["ok"] * 5 + ["failed check"] * 2, r
    assert r[0]["answer"] == {"answer": "Ely [N2] [L2].", "cited": ["N2", "L2"]}
    assert r[3]["answer"]["cited"] == [] and r[2]["lookups"] == 1
    assert r[5]["failures"] == ["N9 does not exist"] and r[6]["failures"] == ["D2:3.1 was never shown"]
    assert all(x["cache"] == {"type": "ephemeral"} for x in log)
    sysp = open(tmp_path / "reader_notes.py").read()
    assert "give_answer" not in sysp and "give your best inference" in sysp and "open with it, not with" in sysp and "say so first" in sysp and "keep looking until a new search finds nothing new" in sysp


def test_r3_future_ids_and_lines_fail(tmp_path):
    out, _ = run(tmp_path, [A("Ely [N2]."), A("Ely [D2:1.1].")], ["a", "b"], asked="1 March 2025")
    assert [x["failures"] for x in out["results"]] == [["N2 was said after the day asked"], ["D2:1.1 was said after the day asked"]]
    assert "Ely" not in out["memory"]


def test_r3_four_uses(tmp_path):
    queue = [S(1), S(2, chat="D2"), S(3, line="D2:2.1", around=1), S(4, words="honey", limit=99), S(5, chat="D9"),
             A("Honey [D2:3.1].")]
    out, _ = run(tmp_path, queue, ["q"])
    r = out["results"][0]
    res = [m["content"][0]["content"] for m in r["messages"] if m["role"] == "user"]
    assert res[0] == "D1 (2025-02-03): 2 turns\nD2 (2025-06-02): 3 turns"            # browse
    assert "D2:1.1" in res[1] and "D2:3.1" in res[1] and "D1:" not in res[1]        # whole chat
    assert "D2:1.1" in res[2] and "D2:3.1" in res[2] and "D1:" not in res[2]        # scroll, same chat only
    assert "D2:3.1" in res[3]                                                       # a limit above 10 is held at 10
    assert res[4].startswith("No such chat")
    assert r["checks"] == "ok" and r["lookups"] == 5


def test_r3_browse_and_chat_hide_the_future(tmp_path):
    queue = [S(1), S(2, chat="D2"), A("Not known.")]
    out, _ = run(tmp_path, queue, ["q"], asked="1 March 2025")
    res = [m["content"][0]["content"] for m in out["results"][0]["messages"] if m["role"] == "user"]
    assert res[0] == "D1 (2025-02-03): 2 turns" and res[1].startswith("No such chat")


def test_r3_long_chat_shows_first_20_and_last_10(tmp_path):
    global CONV
    old = CONV
    CONV = {"speakers": ["Wren", "Odo"], "chats": [{"session": 1, "date": "10:00 am on 3 February, 2025", "turns": [
        {"id": f"D1:{k}", "speaker": "Wren", "text": f"Line number {k}."} for k in range(1, 46)]}]}
    try: out, _ = run(tmp_path, [S(1, chat="D1"), A("Not known.")], ["q"])
    finally: CONV = old
    res = out["results"][0]["messages"][1]["content"][0]["content"]
    assert "D1:20.1 " in res and "D1:21.1 " not in res and "D1:35.1 " not in res and "D1:36.1 " in res and "Long chat: 45 turns" in res


def test_r3_search_limits_kept(tmp_path):
    # R2 limits stay: 2 a chat, a leading NOT refused, bad input answered; a limit asks for more matches
    global CONV
    old = CONV
    chats = [{"session": c, "date": f"10:00 am on {c} March, 2025", "turns": [
        {"id": f"D{c}:1", "speaker": "Wren", "text": "We went by kayak once."}, {"id": f"D{c}:2", "speaker": "Odo", "text": "Nice."}]}
        for c in range(1, 13)]
    CONV = {"speakers": ["Wren", "Odo"], "chats": chats}
    try:
        out, _ = run(tmp_path, [S(1, words="kayak"), S(2, words="kayak", limit=10), S(3, words="NOT kayak"),
                                S(4, words="kayak", limit="ten"), A("Not known.")], ["q"])
    finally: CONV = old
    res = [m["content"][0]["content"] for m in out["results"][0]["messages"] if m["role"] == "user"]
    assert sum(f"D{c}:1.1 " in res[0] for c in range(1, 13)) == 5 and sum(f"D{c}:1.1 " in res[1] for c in range(1, 13)) == 10
    assert res[2].startswith("Bad search") and res[3].startswith("Bad input")


def test_r3_lookup_cap_wrapup_and_empty_nudges(tmp_path):
    looks = [S(i, words="Ely") for i in range(1, 7)]
    many = [S(i, words="Ely") for i in range(10, 22)]
    queue = (looks + [A("Ely [N2].")]            # 1: six look-ups, the wrap-up, then a text answer
             + [[], A("Ely [N2].")]              # 2: empty, nudged, then answers
             + [[], [], [], []]                  # 3: empty four times: three nudges, no answer
             + many)                             # 4: look-ups past the budget: stopped, no answer
    out, log = run(tmp_path, queue, ["a", "b", "c", "d"])
    r = out["results"]
    assert [x["checks"] for x in r] == ["ok", "ok", "failed check", "failed check"], r
    assert r[0]["wrapup"] and r[0]["lookups"] == 6 and r[1]["nudges"] == ["empty"] and r[2]["nudges"] == ["empty"] * 3
    assert r[2]["failures"] == ["no answer given"] and r[3]["failures"] == ["no answer given"]
    assert len(r[3]["replies_seen"]) <= 6 + 3 + 3
    assert json.dumps(r[0]["messages"]).count("No more look-ups for this question") == 1
    assert "Your previous reply was empty" in json.dumps(log[8]["last"])


def test_replay_needs_no_model(tmp_path):
    out, _ = run(tmp_path, [S(1, words="honey"), A("Honey [D2:3.1].")], ["q"])
    json.dump(out, open(tmp_path / "saved.json", "w"))
    out2, log2 = run(tmp_path, [], ["q"], replay=tmp_path / "saved.json")
    assert log2 == [] and out2["results"][0]["answer"] == out["results"][0]["answer"] and out2["usage"]["calls"] == 0


def test_out_path_and_spend_cap(tmp_path):
    out, _ = run(tmp_path, [A("Ely [N2].")], ["a"])
    r = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "reader_notes.py"), ROOT, str(tmp_path / "conv.json"), str(tmp_path / "store.json"),
                        str(tmp_path / "qs.json"), str(tmp_path / "store.json")], capture_output=True, text=True)
    assert r.returncode != 0 and "must not be an input" in r.stderr and json.load(open(tmp_path / "store.json")) == STORE
    os.environ["READER_CAP_USD"] = "0.00001"
    try:
        json.dump([A("Ely [N2]."), A("Ely [N2].")], open(tmp_path / "queue.json", "w"))
        json.dump(dict(asked_on="10 June 2025", questions=[dict(id=1, q="a"), dict(id=2, q="b")]), open(tmp_path / "qs.json", "w"))
        r = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "reader_notes.py"), ROOT, str(tmp_path / "conv.json"), str(tmp_path / "store.json"),
                            str(tmp_path / "qs.json"), str(tmp_path / "o2.json")], capture_output=True, text=True, env=dict(os.environ))
    finally:
        del os.environ["READER_CAP_USD"]
    o2 = json.load(open(tmp_path / "o2.json"))
    assert r.returncode != 0 and "above the cap" in o2["results"][0]["failures"][0] and len(o2["replies"]) == 1


def test_r2s_reader_uses_the_saved_store(tmp_path):
    # with <store>.sqlite beside <store>.json the reader searches the writer's store, read-only; the result is the same as the store
    # it builds from the conversation file when there is none
    sys.path.insert(0, ROOT)
    import engram_notes as EN
    from kit_tools.lme_gpt4o import split_sentences
    queue = [S(1, words="honey fair"), A("Sold honey [D2:3.1].")]
    a, _ = run(tmp_path, queue, ["q"])
    db = EN.Notes(path=str(tmp_path / "store.sqlite"))
    for ch in CONV["chats"]:
        for t in ch["turns"]: db.add_turn(t["id"], t["speaker"], split_sentences(t["text"]), ch["date"])
    db.db.close()
    import shutil
    r = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "reader_notes.py"), ROOT, str(tmp_path / "conv.json"), str(tmp_path / "store.json"),
                        str(tmp_path / "qs.json"), str(tmp_path / "o9.json")], capture_output=True, text=True)
    assert r.returncode != 0 and "same notes" in r.stderr                       # its notes differ from store.json: refused
    db = sqlite3.connect(tmp_path / "store.sqlite")
    for i, h in enumerate(STORE["history"], 1):
        db.execute("INSERT INTO notes(id, person, text, line, quote, said_on, n) VALUES (?,?,?,?,?,?,?)",
                   (h["id"], h["person"], h["text"], h["line"], h["quote"], h["said_on"], i))
    db.commit(); db.close()
    b, _ = run(tmp_path, queue, ["q"])
    assert a["store"] == "built from the conversation file" and b["store"] == "saved store"
    assert a["results"][0]["messages"][1] == b["results"][0]["messages"][1] and b["results"][0]["checks"] == "ok"
    ro = sqlite3.connect(f"file:{tmp_path / 'store.sqlite'}?mode=ro", uri=True)
    try: ro.execute("INSERT INTO turns(id, chat, said_on, speaker, body) VALUES ('x','x','x','x','x')"); assert False
    except sqlite3.OperationalError as e: assert "readonly" in str(e)
    other = dict(CONV, chats=CONV["chats"][:1])                                      # a store for another conversation: refused
    json.dump(other, open(tmp_path / "other.json", "w"))
    r = subprocess.run([sys.executable, "-E", "-P", str(tmp_path / "reader_notes.py"), ROOT, str(tmp_path / "other.json"), str(tmp_path / "store.json"),
                        str(tmp_path / "qs.json"), str(tmp_path / "o8.json")], capture_output=True, text=True)
    assert r.returncode != 0 and "this conversation's turns" in r.stderr


# ---- added by the independent review of R3 (3 Dec 2026)
def results_of(out, k=0):
    return [m["content"][0]["content"] for m in out["results"][k]["messages"] if m["role"] == "user" and isinstance(m["content"], list)
            and m["content"] and m["content"][0].get("type") == "tool_result"]


def test_review_search_and_line_hide_the_future(tmp_path):
    queue = [S(1, words="honey fair"), S(2, line="D2:1.1"), S(3, line="D1:2.1", around=99), A("Not known.")]
    out, _ = run(tmp_path, queue, ["q"], asked="1 March 2025")
    res = results_of(out)
    assert res[0] == "No lines found." and res[1] == "No such line."
    assert "D1:1.1" in res[2] and "D1:2.1" in res[2] and "D2:" not in res[2]          # around held at 10, one chat, nothing later


def test_review_which_use_wins_and_bounds(tmp_path):
    queue = [S(1, words="honey", chat="D1"), S(2, line="D2:2.1", chat="D1"), S(3, line="D2:2.1", around=-3),
             S(4, words="what did she do", chat="D1"), S(5, words="  ", chat="D1"), A("Not known.")]
    out, _ = run(tmp_path, queue, ["q"])
    res = results_of(out)
    assert "D2:3.1" in res[0] and "D1:" not in res[0]                                 # words first: chat ignored
    assert "D2:2.1" in res[1] and "D1:" not in res[1]                                 # line before chat
    assert res[2].count("\n") == 0 and res[2].startswith("D2:2.1 ")                   # around below 0 held at 0
    assert res[3] == "No words to look for."                                          # only function words: no fallback to chat
    assert res[4].startswith("D1:1.1 ")                                               # blank words: the chat is read


def test_review_shown_lines_from_a_long_chat(tmp_path):
    global CONV
    old = CONV
    CONV = {"speakers": ["Wren", "Odo"], "chats": [{"session": 1, "date": "10:00 am on 3 February, 2025", "turns": [
        {"id": f"D1:{k}", "speaker": "Wren", "text": f"Line number {k}."} for k in range(1, 46)]}]}
    try: out, _ = run(tmp_path, [S(1, chat="D1"), A("It [D1:25.1]."), S(2, chat="D1"), A("It [D1:5.1] [D1:40]."), A("It [D1:25].")],
                      ["a", "b", "c"])
    finally: CONV = old
    r = out["results"]
    assert r[0]["failures"] == ["D1:25.1 was never shown"]                            # the cut middle of a long chat
    assert r[1]["checks"] == "ok"                                                     # shown lines, and a whole turn shown
    assert r[2]["failures"] == ["D1:25 was never shown"]                              # shown is per question


def test_review_text_beside_a_tool_call_is_not_the_answer(tmp_path):
    queue = [[T("I think Ely. Let me check."), U(1, "search_conversation", words="Ely")], A("Ely [D2:1.1].")]
    out, _ = run(tmp_path, queue, ["q"])
    r = out["results"][0]
    assert r["answer"]["answer"] == "Ely [D2:1.1]." and r["lookups"] == 1 and r["checks"] == "ok"


def test_review_cited_id_forms(tmp_path):
    queue = [A("Ely, see N2 and [L2, D2:1.1]; chat D1 was in February."), A("Ely [D2:1]."), A("Honey [D2:3]."), A("[D9:1] [D2:3.7]")]
    out, _ = run(tmp_path, queue, ["a", "b", "c", "d"])
    r = out["results"]
    assert r[0]["answer"]["cited"] == ["N2", "L2", "D2:1.1"] and r[0]["checks"] == "ok"   # ids without brackets count; "D1" is not an id
    assert r[1]["checks"] == "ok"                                                        # a turn id, its line shown by a note
    assert r[2]["failures"] == ["D2:3 was never shown"]
    assert r[3]["failures"] == ["D9:1 does not exist", "D2:3.7 does not exist"]


def test_review_search_says_when_the_limit_cut_matches(tmp_path):
    global CONV
    old = CONV
    CONV = {"speakers": ["Wren", "Odo"], "chats": [{"session": c, "date": f"10:00 am on {c} March, 2025", "turns": [
        {"id": f"D{c}:1", "speaker": "Wren", "text": "We went by kayak once."}, {"id": f"D{c}:2", "speaker": "Odo", "text": "Nice."}]}
        for c in range(1, 13)]}
    try: out, _ = run(tmp_path, [S(1, words="kayak"), S(2, words="kayak", limit=10), S(3, words="kayak", limit=12), A("Not known.")], ["q"])
    finally: CONV = old
    res = results_of(out)
    more = [x.split("(More matches in ")[1].split(";")[0].split(", ") if "(More matches in " in x else [] for x in res]
    assert len(more[0]) == 7 and len(more[1]) == 2 and len(more[2]) == 2               # 12 above the cap of 10: still told


def test_review_answer_cut_at_the_token_limit(tmp_path):
    out, _ = run(tmp_path, [{"stop": "max_tokens", "content": [T("Ely [N2], and before that")]}, A("Ely [N2].")], ["a", "b"])
    r = out["results"]
    assert r[0]["failures"] == ["answer cut off at the token limit"] and r[1]["checks"] == "ok"


def test_review_prompt_keeps_not_known_and_labelled_inference():
    src = open(os.path.join(KIT, "reader_notes.py")).read()
    assert 'If nothing in the memory or the conversation bears on the question, answer "Not known."' in src
    assert "say plainly that it is an inference" in src and "Do not answer from what is usual alone" in src
    assert "Saying \"no\" needs support too" in src


def test_r3b_prompt_premise_before_inference_and_bounds():
    """R3b review: the premise rule comes before the inference rule, inference is not limited to "likely" questions,
    common knowledge is about the world only, an inference may not fix a wrong premise, and a plan is given before "nothing shows"."""
    src = open(os.path.join(KIT, "reader_notes.py")).read()
    start = src.index('SYSTEM = """'); p = src[start:src.index('{memory}"""', start)]
    i_prem, i_inf = p.index("If the question rests on something wrong"), p.index("give your best inference")
    assert i_prem < i_inf
    assert "When the notes and lines do not say it outright but point one way, give your best inference" in p
    assert "Common knowledge about the world, not about these people" in p and "say so when you use it" in p
    assert "Never use an inference to make a wrong premise right" in p
    assert "say so first and cite the lines that show it" in p and "something never said" not in p
    assert "give the plan first, then say that nothing shows it happened" in p and "Do not give a plan as done" in p
    assert "explain" not in p.split("give your best inference")[1].split("The memory")[0]
    assert 'bears on the question, answer "Not known."' in p and "with nothing cited" in p
