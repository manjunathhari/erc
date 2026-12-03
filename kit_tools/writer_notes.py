"""Notes path (step 18, his "ok" 23:55: links ride on notes, a thing may be named once in the chat, a dates rule; step 17, his choice 23:20: typed, dated links between people, places, companies and groups; step 16, his choice 22:28: a background review that only adds and flags, as Hermes; step 13, his direction 1 Dec 20:12; step 14, his "ok" 20:54: code finds the name line, a "Named X" note names a relative): one model, Claude Sonnet, keeps plain notes about each person, as Hermes
Agent does; engram_notes keeps every change as a dated event and deletes nothing. Code checks only the line, the quote and the
person (see engram_notes). No first reader, no fixed list of kinds, no vocabulary rules.
  python3 -E -P writer_notes.py <repo> <conversation.json> <out.json> [<replay.json>]
With <replay.json> (a saved out.json), no model is called: the saved replies are used in order."""
import json, os, sys, collections, traceback
repo, convf, out = sys.argv[1:4]
STORE_DB = os.path.splitext(os.path.abspath(out))[0] + ".sqlite"    # step R2s: the store is kept, beside out.json, for the reader
replay = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else None
sys.path.insert(0, repo); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(repo)
conv = json.load(open(convf))
from kit_tools.lme_gpt4o import split_sentences
import engram_notes as EN

MODEL, MAX_TOKENS, VIEW_CAP = "claude-sonnet-5-5", 16000, 250
usage = dict(calls=0, inp=0, out=0, failed=0, stop=collections.Counter())
cl, last_stop, replies = None, [None], []
saved = list((replay or {}).get("replies", {}).get(MODEL, {}).items()) if replay else None


def ask(prompt):   # (in replay, a saved reply is used only for the same prompt)
    global cl
    if saved is not None:
        if not saved: return None
        k, v = saved.pop(0)
        if k != prompt: fail("replay prompt differs")
        return v
    if cl is None:
        import anthropic; cl = anthropic.Anthropic(max_retries=4)
    try: r = cl.messages.create(model=MODEL, max_tokens=MAX_TOKENS, messages=[{"role": "user", "content": prompt}])
    except Exception: usage["failed"] += 1; return None
    usage["calls"] += 1; usage["inp"] += r.usage.input_tokens; usage["out"] += r.usage.output_tokens
    usage["stop"][r.stop_reason] += 1; last_stop[0] = r.stop_reason
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")


RULES = """- A note is one fact, in plain words, written as true now ("Lives in Nagpur", "Owns a blue bicycle", "Retired from the railways in 2019"). A happening that changes what is true becomes the new state, not the happening ("Moved to Nagpur" becomes "Lives in Nagpur").
- Note only what a speaker states as true about a person. Leave out feelings, opinions, wishes, maybes, plans, things not yet confirmed or decided, questions, one-off happenings that change nothing, and what a speaker only thought or assumed ("I thought she lived in Delhi").
- A date in a note keeps its year ("until 14 March 2028"); when a line gives a new end date or year for a noted thing, replace the note.
- Do not note what a person used to have or do, or does not have or do. A retirement is a note: "Retired from the railways in 2019".
- Before you add, read the person's notes. If one is about the same thing (home, rent, job title, manager, workplace, a vehicle, a camera, a hobby or routine), replace it. Do not add a second. If a change makes several notes out of date, replace or end each one.
- When a line shows that something a note rests on has finished, end or replace each note that no longer holds because of it, even when the line does not name that note. A note that does not rest only on that thing stays open.
- When a line puts right a wrong idea and says what is, note what is, if it may be noted under the rules above. Use "correct" only for a note that was never true; when something has stopped being true, replace or end the note.
- "person": the person the fact is about. If they are in "People", use that exact form. A relative the speaker calls by a family word ("my father", "Dad", "your mum") is "<speaker>'s <relation>", with the plain word father, mother, sister, brother, wife, husband, son, daughter, aunt, uncle or cousin ("Asha's father", never "Asha's dad"). Keep that form for every later fact about them, even when later lines use only their name, and add the name once as a note written exactly "Named <name>" ("Named Suresh"). Use a name as the person only for someone who is not the speaker's relative. A thing, pet, team, place or company is not a person: a fact about a speaker's car is about the speaker.
- "line": the one line that states it (not a question). "quote": words copied exactly from that line that show it, as short as possible.
- When a line calls the person only he, she or they, that is fine: a line just before it (in the same turn or the turn before) must name them, by name or family word. If no line nearby names them, the note is refused."""

PROMPT = """You keep a memory of the people in a conversation, as short plain notes. A note says what is true about one person now: where they live, where they work, their job or role, who they report to, what they own, what they pay, their regular activities, their family ties, their status (for example retired). Nothing is ever deleted: when something changes, you replace or end the old note, and the old note stays in the history with the line that changed it.

The speakers are {speakers}. The chat below is from {date}.

People already in the memory: {people}

Current notes (id | person | note | from line):
{view}

Current links (id | from | relation | to | from line):
{links}

Places, companies and groups already in the memory (name | kind):
{things}

The chat (line id [speaker] text):
{lines}

Write each person's state as it stands at the end of this chat. You can change only the notes listed above. If something starts and changes within this chat, add only the final state. A future event is not a note until it has happened, even if it is confirmed.

Flags raised by a background review since the last update (note or people | kind). A flag changes nothing by itself. Its evidence is from an earlier chat and cannot be cited. Act on a flagged note only if a line of this chat states the change itself; otherwise leave it:
{flags}

Read the chat and update the notes:
- "add": something now true about a person that no note says yet.
- "replace": a note whose value has changed (a move, a new job, a new title, a new rent). Give the note id and the new note.
- "end": a note that is no longer true and has no new value (sold, stopped, moved out, left, finished). Give the note id.
- "correct": a note that was wrong all along, as a line says. Give the note id and the right note (or no note).
- "same_person": two names in "People" that are one person, when a line shows it.
- A note may carry a "link": the same fact as a tie between the person and another person or a named place, company or group, in its "link" field, with "relation", "to" and "to_kind" ("Wren" "Reports to Imogen" with link "reports to" "Imogen"; "Wren's brother" "Lives in Nagpur" with link "lives in" "Nagpur", and a second note "Lives with Tomas" with link "lives with" "Tomas"; "Wren" "Works at Northwind Traders" with link "works at" "Northwind Traders"). A link is never given without its note. One tie per note. Write the name in the note exactly as in "to". "to" may be a person not yet in "People". Use the same names as for notes: a relative is "<speaker>'s <relation>", never their given name; a known place, company or group keeps its exact name from the list above. "to_kind" is one of: person, place, organisation (a company, employer, school or shop), group (a club, team or committee), thing. No plans, maybes, wishes, past ties, or what someone only thought. When a note is replaced, ended or corrected, its link is closed with it; if the tie still holds, give the link again on the new note.
If a line only says a noted thing again, do nothing. Write every note exactly as you would without links; a link only rides on a note.

Rules:
{rules}

Return one JSON object only:
{{"add": [{{"person": "...", "note": "...", "link": {{"relation": "...", "to": "...", "to_kind": "person|place|organisation|group|thing"}}, "line": "...", "quote": "..."}}],
 "replace": [{{"id": "N..", "note": "...", "link": {{"relation": "...", "to": "...", "to_kind": "..."}}, "line": "...", "quote": "...", "why": "..."}}],
 "end": [{{"id": "N..", "line": "...", "quote": "...", "why": "..."}}],
 "correct": [{{"id": "N..", "note": "...", "link": {{"relation": "...", "to": "...", "to_kind": "..."}}, "line": "...", "quote": "...", "why": "..."}}],
 "same_person": [{{"a": "...", "b": "...", "line": "...", "why": "..."}}]}}"""

if os.path.exists(STORE_DB): sys.exit(f"{STORE_DB} exists: a store is never overwritten")
memory = EN.Notes(path=STORE_DB, speakers=conv["speakers"])
chats = []
for ch in conv["chats"]:
    lines = []
    for t in ch["turns"]:
        lines += memory.add_turn(t["id"], t["speaker"], split_sentences(t["text"]), ch["date"])
    chats.append((ch, lines))

decisions = []


def save(failed=None, extra=None):
    memory.db.commit()                                       # step R2s: the store on disk matches out.json at every save
    body = dict(usage=dict(usage, stop=dict(usage["stop"])), replies={MODEL: dict(replies)}, decisions=decisions, reviews=reviews)
    if failed: body.update(failed=failed, **(extra or {}))
    json.dump(body, open(out, "w"), indent=1, ensure_ascii=False, default=str)


def fail(why, **extra):
    save(failed=why, extra=extra); sys.exit(why)


def parse(reply, keys=frozenset({"add", "link", "replace", "end", "correct", "same_person"})):
    """The last JSON object with at least one known key (a model sometimes writes a draft, then "Correction: ..." and the final
    one; v14 fault); failing that, an empty object ({} means no change). Unknown keys make an object unreadable."""
    found, empty = None, None
    for st in [i for i, c in enumerate(reply or "") if c == "{"]:
        try:
            got, _ = json.JSONDecoder().raw_decode(reply[st:])
        except ValueError: continue
        if isinstance(got, dict) and set(got) <= set(keys):
            if got: found = got
            elif empty is None: empty = got
    return found if found is not None else empty


def s(v): return "" if v is None else str(v)


shown_upto = [0]


def flag_lines(for_review=False):
    """For the review: every open flag (so it does not repeat one). For a chat-close: only flags new since the last chat-close,
    without their reasons (review S3: take nothing from a flag's words)."""
    fl = memory.open_flags() if for_review else [e for e in memory.open_flags() if e["n"] > shown_upto[0]]
    if not for_review and fl: shown_upto[0] = max(e["n"] for e in fl)
    if for_review:
        return "\n".join(f'{e["note"]}{(" and " + e["other"]) if e["other"] else ""} | {e["why"]}' for e in fl) or "(none)"
    return "\n".join(f'{e["note"]}{(" and " + e["other"]) if e["other"] else ""} | {e["why"].split(":")[0]}' for e in fl) or "(none)"


REVIEW_EVERY = 2   # chats; and once at the end (Hermes reviews every 10 turns)
REVIEW_PROMPT = """You are reviewing a memory of the people in a conversation, in the background. You cannot change, end or remove any note. You may only add a fact that was missed, or raise a flag for the person and the next update to look at.

The speakers are {speakers}.

People in the memory: {people}

Open notes (id | person | note | from line):
{view}

Open links, read only (id | from | relation | to | from line); you may flag a link as "stale" or "other" but not add one:
{links}

Flags already raised (do not repeat them):
{flags}

The conversation so far (line id [speaker] text):
{lines}

No longer true (replaced or ended; never add these again):
{closed}

Look for:
- "add": something stated as true about a person, now, that no note says, from a line since the last review ({since}). Only for a person already in "People". If a note on the same thing exists, do not add; raise a "detail" flag instead. Follow these rules exactly:
{rules}
- "flag": a note that a later line shows is no longer true ("stale"), a note that a later line gives a fuller or newer value for ("detail"), two names in "People" that are one person ("same_person"), or anything else wrong with a note ("other"). Give the line that shows it.
If nothing needs doing, return empty lists.

Return one JSON object only:
{{"add": [{{"person": "...", "note": "...", "line": "...", "quote": "..."}}],
 "flag": [{{"kind": "stale|detail|same_person|other", "id": "N..", "a": "...", "b": "...", "line": "...", "why": "..."}}]}}"""

reviews = []


def review(upto_lines, new_lines, label):
    """Step 16: the background review (as Hermes): it may add and flag, never change."""
    shown = memory.open_notes()
    closed = [h for h in memory.history() if h["state"]["state"] != "open"]
    p = REVIEW_PROMPT.format(links="\n".join(f'{d["id"]} | {d["src"]} | {d["relation"]} | {d["dst"]} | {d["line"]}' for d in memory.open_links()) or "(none)", rules=RULES, since=(new_lines[0] + " onwards") if new_lines else "none",
                             closed="\n".join(f'{h["person"]} | {h["text"]}' for h in closed) or "(none)",
                             speakers=" and ".join(conv["speakers"]), people=", ".join(memory.people()) or "(none)",
                             view="\n".join(f'{d["id"]} | {d["person"]} | {d["text"]} | {d["line"]}' for d in shown) or "(none)",
                             flags=flag_lines(for_review=True), lines="\n".join(f"{l} [{memory.lines[l].speaker}] {memory.lines[l].text}" for l in upto_lines))
    reply = ask(p)
    if reply is None: reviews.append(dict(at=label, action="review", applied=False, result="call failed")); return   # review S4: the run goes on
    replies.append((p, reply)); save()
    if last_stop[0] == "max_tokens": reviews.append(dict(at=label, action="review", applied=False, result="cut off")); return
    J = parse(reply, {"add", "flag"})
    if J is None: reviews.append(dict(at=label, action="review", applied=False, result="unreadable")); return
    for x in [x for x in J.get("add", []) if isinstance(x, dict)] if isinstance(J.get("add"), list) else []:
        line = s(x.get("line"))
        try:
            if line not in set(new_lines): raise EN.Refused("a review adds only from lines since the last review")
            got = memory.add(memory.chat_of(line) or "", s(x.get("person")).strip(), s(x.get("note")), line, s(x.get("quote")), decided_by="review")
            reviews.append(dict(at=label, action="add", item=x, applied=True, result=got))
        except EN.Refused as e:
            reviews.append(dict(at=label, action="add", item=x, applied=False, result=str(e))); memory.refused(line, "review add", e)
    for x in [x for x in J.get("flag", []) if isinstance(x, dict)] if isinstance(J.get("flag"), list) else []:
        try:
            got = memory.flag(s(x.get("kind")).strip(), s(x.get("why"))[:200], note_id=s(x.get("id")).strip() or None,
                              a=s(x.get("a")) or None, b=s(x.get("b")) or None, line=s(x.get("line")).strip() or None)
            reviews.append(dict(at=label, action="flag", item=x, applied=True, result=got))
        except EN.Refused as e:
            reviews.append(dict(at=label, action="flag", item=x, applied=False, result=str(e)))
    problems = memory.check_record()
    if problems: fail("record check failed after review", at=label, problems=problems[:20])


def ride_link(x, view, chat, do):
    """Step 18: a note's link, added with the note's own line and quote after the note itself is saved, and paired with it
    (the note's person is the link's "from"; its "to" must be in the note). A link of the wrong shape is refused, not dropped."""
    if "link" not in x or x.get("link") in (None, {}, ""): return
    lk = x.get("link")
    note_id = decisions[-1]["result"]
    if not isinstance(lk, dict) or not s(lk.get("relation")).strip() or not s(lk.get("to")).strip():
        do("link", dict(link=lk, note=note_id, line=x.get("line")), lambda: (_ for _ in ()).throw(EN.Refused("a link needs a relation and its other end"))); return
    row = memory.db.execute("SELECT person FROM notes WHERE id=?", (note_id,)).fetchone()
    if not row: return
    item = dict(lk, note=note_id, line=x.get("line"))
    do("link", item, lambda: memory.add_link(chat, row[0], s(lk.get("relation")), s(lk.get("to")).strip(), s(x.get("line")), s(x.get("quote")),
                                             src_kind="person", dst_kind=s(lk.get("to_kind")), why=s(x.get("why")), note=note_id))


def one_chat(ch, lines):
    chat = lines[0].split(":")[0]
    here = {memory.lines[l].speaker for l in lines}
    shown = memory.open_notes()                                 # all open notes: the memory is small; capped below
    if len(shown) > VIEW_CAP: fail(f"view too large in chat {ch['session']} ({len(shown)})")
    shown_links = memory.open_links()
    view = {d["id"] for d in shown} | {d["id"] for d in shown_links}
    p = PROMPT.format(things="\n".join(f"{n} | {k}" for n, k in memory.things().items()) or "(none)", links="\n".join(f'{d["id"]} | {d["src"]} | {d["relation"]} | {d["dst"]} | {d["line"]}' for d in shown_links) or "(none)", rules=RULES, speakers=" and ".join(conv["speakers"]), date=ch["date"], people=", ".join(memory.people()) or "(none)", flags=flag_lines(),
                      view="\n".join(f'{d["id"]} | {d["person"]} | {d["text"]} | {d["line"]}' for d in shown) or "(none)",
                      lines="\n".join(f"{l} [{memory.lines[l].speaker}] {memory.lines[l].text}" for l in lines))
    reply = ask(p)
    if reply is None: fail("model call failed", chat=ch["session"])
    replies.append((p, reply)); save()
    if last_stop[0] == "max_tokens": fail(f"reply for chat {ch['session']} cut off")
    J = parse(reply)
    if J is None: fail(f"reply for chat {ch['session']} unreadable", sample=reply[-1500:])
    lst = lambda k: [x for x in J.get(k, []) if isinstance(x, dict)] if isinstance(J.get(k), list) else []
    def do(action, item, fn):
        try:
            got = fn(); decisions.append(dict(chat=ch["session"], action=action, item=item, applied=True, result=s(got)))
        except EN.Refused as e:
            decisions.append(dict(chat=ch["session"], action=action, item=item, applied=False, result=str(e)))
            memory.refused(s(item.get("line")), action, e)
    adds = lst("add")
    named = [x for x in adds if EN._NAMED.match(s(x.get("note")))]      # a relative's name first, so it counts for every other action
    for x in named:
        do("add", x, lambda: memory.add(chat, s(x.get("person")).strip(), s(x.get("note")), s(x.get("line")), s(x.get("quote")),
                                        name_line=s(x.get("name_line")).strip() or None))
        if x.get("link") not in (None, {}, ""):
            do("link", dict(link=x.get("link"), line=x.get("line")), lambda: (_ for _ in ()).throw(EN.Refused("a name note carries no link")))
    for x in lst("same_person"):
        do("same_person", x, lambda: memory.same_person(chat, s(x.get("a")), s(x.get("b")), s(x.get("line")), why=s(x.get("why"))))
    for x in lst("correct"):
        if s(x.get("id")).strip().startswith("L"):
            do("correct", x, lambda: (_ for _ in ()).throw(EN.Refused("a link is replaced or ended, not corrected"))); continue
        before = len(decisions)
        do("correct", x, lambda: memory.correct(chat, view, s(x.get("id")).strip(), s(x.get("note")), s(x.get("line")), s(x.get("quote")),
                                                name_line=s(x.get("name_line")).strip() or None, why=s(x.get("why"))))
        if decisions[before]["applied"] and decisions[before]["result"] not in ("", "None"): ride_link(x, view, chat, do)
        elif decisions[before]["applied"] and x.get("link") not in (None, {}, ""):
            do("link", dict(link=x.get("link"), line=x.get("line")), lambda: (_ for _ in ()).throw(EN.Refused("a correct with no new note carries no link")))
    for x in lst("replace"):
        if s(x.get("id")).strip().startswith("L"):
            do("replace", x, lambda: (_ for _ in ()).throw(EN.Refused("a link changes with its note: replace the note and give the link again"))); continue
        before = len(decisions)
        do("replace", x, lambda: memory.replace(chat, view, s(x.get("id")).strip(), s(x.get("note")), s(x.get("line")), s(x.get("quote")),
                                                name_line=s(x.get("name_line")).strip() or None, why=s(x.get("why"))))
        if decisions[before]["applied"]: ride_link(x, view, chat, do)
    for x in lst("end"):
        if s(x.get("id")).strip().startswith("L"):
            do("end", x, lambda: (_ for _ in ()).throw(EN.Refused("a link ends with its note"))); continue
        do("end", x, lambda: memory.end(chat, view, s(x.get("id")).strip(), s(x.get("line")), s(x.get("quote")), why=s(x.get("why"))))
    for x in [x for x in adds if not EN._NAMED.match(s(x.get("note")))]:
        before = len(decisions)
        do("add", x, lambda: memory.add(chat, s(x.get("person")).strip(), s(x.get("note")), s(x.get("line")), s(x.get("quote")),
                                        name_line=s(x.get("name_line")).strip() or None))
        if decisions[before]["applied"]: ride_link(x, view, chat, do)
    for x in lst("link"):                        # step 18: a link is never given without its note
        do("link", x, lambda: (_ for _ in ()).throw(EN.Refused("a link is given only with its note")))
    for x in lst("same_person"):                 # a name new in this reply is known only after the adds: try once more
        if any(d["item"] is x and not d["applied"] and d["result"] == "both must be known people" for d in decisions):
            do("same_person (again)", x, lambda: memory.same_person(chat, s(x.get("a")), s(x.get("b")), s(x.get("line")), why=s(x.get("why"))))
    problems = memory.check_record()
    if problems: fail("record check failed", chat=ch["session"], problems=problems[:20])


seen, last_review = [], [0]
for i, (ch, lines) in enumerate(chats, 1):
    try:
        one_chat(ch, lines); seen += lines
        if i % REVIEW_EVERY == 0 or i == len(chats): review(list(seen), seen[last_review[0]:], f"after chat {ch['session']}"); last_review[0] = len(seen)
    except SystemExit: raise
    except Exception as e: fail(f"crash in chat {ch['session']}: {type(e).__name__}: {str(e)[:300]}", trace=traceback.format_exc()[-3000:])

body = dict(usage=dict(usage, stop=dict(usage["stop"])), replies={MODEL: dict(replies)}, decisions=decisions, reviews=reviews,
            open_flags=memory.open_flags(), links=memory.open_links(), link_history=memory.link_history(), graph=memory.graph(),
            current=memory.current(), history=memory.history(), events=memory.events(), people=memory.people(),
            groups=sorted({tuple(sorted(g)) for g in memory.groups().values() if len(g) > 1}),
            record_problems=memory.check_record(), lines={k: dict(speaker=v.speaker, text=v.text) for k, v in memory.lines.items()})
json.dump(body, open(out, "w"), indent=1, ensure_ascii=False, default=str)
ok = sum(d["applied"] for d in decisions)
print(os.path.basename(out), "applied", ok, "refused", len(decisions) - ok, "open notes", sum(map(len, body["current"].values())),
      "calls", usage["calls"], usage["inp"], usage["out"])
