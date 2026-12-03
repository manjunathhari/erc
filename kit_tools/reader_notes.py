"""Reader R3b: R3 with two prompt lines changed after the R3 short run and noise run (his words 3 Dec 2026 08:26: "I suggest drafting
both for the reviewer-- u can"): (1) the answer to the time the question asks about comes first, any later change after it; (2) an
inference is given, labelled, when cited lines point one way and when the question asks what is likely or asks for a judgement, and
common knowledge about the world may link cited lines (reviewer edits 3 Dec: inference kept for all questions, premise rule bounded).
Earlier: Reader R3 (his words 3 Dec 2026 06:51: "serach tool should add whole session and also browse ; answers should be free text aswell like
hermes; do the inferensces aswell"). Since R2s: one look-up tool with four uses, as Hermes's session_search (search, scroll, read a
whole chat, browse the chats); the answer is free text, as Hermes, with the ids it rests on in square brackets, which code checks; a
labelled inference is allowed when cited lines point one way, as Hermes's "label assumptions explicitly". Earlier: reader R2 (the answer was a tool, and, as Hermes, a wrap-up notice and up to 3 nudges for empty or tool-less replies, his "Follow hermes" 2 Dec 09:55; design draft 2, his choices 2 Dec 2026: decisions R1 to R8 as recommended, with the look-up tool added, as Hermes's
session_search): Claude Sonnet answers each question from the whole notes memory (cached), and may look up the saved conversation
lines with two tools. Code checks only hard facts (ids exist, chat dates fit) and changes nothing; the reader never writes.
  python3 -E -P reader_notes.py <repo> <conversation.json> <store.json> <questions.json> <out.json> [<replay.json>]
<store.json> holds one writer memory: the fields history, events, link_history and people of a writer out.json.
With <replay.json> (a saved reader out.json), no model is called: the saved replies are used in order."""
import json, os, re, sys, collections, datetime, traceback, sqlite3
repo, convf, storef, qf, out = sys.argv[1:6]
replay = json.load(open(sys.argv[6])) if len(sys.argv) > 6 else None
sys.path.insert(0, repo); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
out = os.path.abspath(out)
STORE_DB = os.path.splitext(os.path.abspath(storef))[0] + ".sqlite"
if os.path.realpath(out) in {os.path.realpath(x) for x in [convf, storef, qf] + sys.argv[6:7]}: sys.exit("out.json must not be an input file")
conv, store, qs = json.load(open(convf)), json.load(open(storef)), json.load(open(qf))
os.chdir(repo)
from kit_tools.lme_gpt4o import split_sentences

MODEL, MAX_TOKENS, MAX_LOOKUPS, SHOW, MAX_SHOW, PER_CHAT, LONG_CHAT = "claude-sonnet-5-5", 1000, 6, 5, 10, 2, 40
CAP = float(os.environ.get("READER_CAP_USD", "0.60"))     # this process stops above it ($2 in, $10 out per million; cache write 1.25x, read 0.1x)
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september",
                                       "october", "november", "december"], 1)}


def day(text):
    """A date from a chat date ("10:00 am on 3 February, 2025"), "2025-02-03", "3 February 2025" or "February 2025" (its first day)."""
    t = (text or "").strip().lower()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?", t)
    if m: return datetime.date(int(m[1]), int(m[2]), int(m[3] or 1))
    m = re.search(r"(" + "|".join(MONTHS) + r")\s+(\d{1,2}),?\s+(\d{4})", t)
    if m: return datetime.date(int(m[3]), MONTHS[m[1]], int(m[2]))
    m = re.search(r"(?:(\d{1,2})\s+)?(" + "|".join(MONTHS) + r"),?\s+(\d{4})", t)
    if m: return datetime.date(int(m[3]), MONTHS[m[2]], int(m[1] or 1))
    return None


# ---- the conversation's lines and their search index, from the writer's store (step R2s): <store>.sqlite beside <store>.json,
# opened read-only. With no saved store (tests, older memories) the same store code builds one in memory from <conversation.json>.
import engram_notes as EN
if os.path.exists(STORE_DB): DB = sqlite3.connect(f"file:{STORE_DB}?mode=ro", uri=True); STORE_SOURCE = "saved store"
else:
    _m = EN.Notes()
    for ch in conv["chats"]:
        for t in ch["turns"]: _m.add_turn(t["id"], t["speaker"], split_sentences(t["text"]), ch["date"])
    DB = _m.db; STORE_SOURCE = "built from the conversation file"
lines, order, turns = {}, [], []                             # turns: (pos, turn id, chat, date, sentence ids), in conversation order
for pos, tid, chat, said_on, speaker, sl in EN.load_turns(DB):
    for lid, text in sl:
        lines[lid] = dict(speaker=speaker, text=text, on=day(said_on), chat=chat); order.append(lid)
    if sl: turns.append((pos, tid, chat, day(said_on), [lid for lid, _ in sl]))
POS = {t[0]: i for i, t in enumerate(turns)}
TURN_LINES = {t[1]: t[4] for t in turns}
if STORE_SOURCE == "saved store":                             # the saved store must belong to this conversation and this memory
    want_turns = [t["id"] for ch in conv["chats"] for t in ch["turns"]]
    if [t[1] for t in turns] != [x for x in want_turns if any(t[1] == x for t in turns)] or len(turns) != len(want_turns):
        sys.exit(f"{STORE_DB} does not hold this conversation's turns")
    if sorted(r[0] for r in DB.execute("SELECT id FROM notes")) != sorted(h["id"] for h in store["history"]):
        sys.exit(f"{STORE_DB} does not hold the same notes as {storef}")
# R2 search index, after Hermes's session_search (persistence/sqlite/conversation/_store/search.py at 54bcf3c): whole turns in SQLite
# FTS5, ranked by bm25, tokens quoted, OR/AND/NOT kept. Deliberate departures from Hermes: plain words are joined by OR (Hermes: AND,
# then OR if nothing is found); the porter tokenizer (a fixed suffix rule, not a word list) splits at hyphens and matches word endings;
# the existing STOP list of function words is kept; up to 2 hits a chat, each with the turn after it only; brackets and quoted phrases
# are not supported; the speaker's name is part of each indexed turn.
notes = {h["id"]: h for h in store["history"]}
links = {l["id"]: l for l in store["link_history"]}
events = store["events"]
asked = day(qs["asked_on"])
if asked is None: sys.exit("questions.json needs a readable asked_on")


def closings(item):
    """Events that closed a note or link by the day asked: (kind, date, event)."""
    return [(e["kind"], day(e["said_on"]), e) for e in events
            if e["note"] == item and e["kind"] in ("replaced", "ended", "corrected") and day(e["said_on"]) <= asked]


def said(item): return day(item["said_on"]) <= asked


def is_open(item): return not closings(item["id"])


def given_names(person):
    return [m[1] for h in notes.values() if h["person"] == person and said(h) and is_open(h)
            for m in [re.match(r"^\s*(?:[Ii]s\s+)?[Nn]amed\s+(.+?)\s*\.?\s*$", h["text"] or "")] if m]


def memory_text():
    out = ["People: " + ", ".join(p + (f" (named {', '.join(given_names(p))})" if given_names(p) else "") for p in store["people"])]
    for g in store.get("groups") or []: out.append("One person under several names: " + ", ".join(g))
    out.append("\nOpen notes (id | person | note | said in the chat of | line | quote):")
    for h in notes.values():
        if said(h) and is_open(h):
            out.append(f'{h["id"]} | {h["person"]} | {h["text"]} | {day(h["said_on"])} | {h["line"]} | "{h["quote"]}"')
    out.append("\nClosed notes (id | person | note | said in the chat of | line | quote || how it closed):")
    for h in notes.values():
        if said(h) and not is_open(h):
            how = "; ".join(f'{k} in the chat of {d}, line {e["line"]}, "{e["quote"]}"' + (f', by {e["other"]}' if e["other"] else "")
                            for k, d, e in closings(h["id"]))
            out.append(f'{h["id"]} | {h["person"]} | {h["text"]} | {day(h["said_on"])} | {h["line"]} | "{h["quote"]}" || {how}')
    out.append("\nLinks (id | from | relation | to | said in the chat of | rides on note | state):")
    for l in links.values():
        if not said(l): continue
        st = "open" if is_open(l) else "; ".join(f"{k} in the chat of {d}" for k, d, _ in closings(l["id"]))
        out.append(f'{l["id"]} | {l["src"]} | {l["relation"]} | {l["dst"]} | {day(l["said_on"])} | {l.get("note") or "-"} | {st}')
    return "\n".join(out)


SYSTEM = """You answer questions about the people in a conversation, from a memory of notes kept about them. Nothing in the memory is ever deleted: when something changed, the old note was closed and kept, with the line that closed it.

How to read the memory:
- An open note is true now. A closed note was true until it was replaced or ended; the line and quote that closed it often give the real date or the new value. A corrected note was never true: use it only to say that it was wrong.
- Each note shows the date of the chat it was said in. That is not always the date the event happened: the quote may give the real date ("started there last spring").
- A relative is written as "<speaker>'s <relation>", and their given name is listed under People.
- A link is the same fact as its note, as a tie between a person and another person or a named place, company or group.

You may look up the saved conversation with one tool, search_conversation, at most {lookups} times for one question. It has four uses:
- words: find the turns that best match some words, each with the reply after it, in conversation order (5 by default; ask for up to 10 with limit). Words may be joined with OR, AND or NOT; plain words find turns with any of them. If a search finds nothing useful, try other words for the same thing.
- line: show the lines around one line, in the same chat.
- chat: read a whole chat, for example D4.
- nothing: list the chats, with their dates and sizes.
Look up when the notes do not answer the question, or to find a date or a detail the notes leave out. Look up too when a "now" answer rests on a note that may be behind, for example one that rests on something that may have finished. For a list or a count, keep looking until a new search finds nothing new. Lines said after the day the question is asked cannot be seen.

Answer for the time the question asks about. When it asks about something that happened, was said or was planned, give that first, with its date if known; then, only if it matters, say briefly what changed later. When it asks how things are, answer as of the day the question is asked. If a note or line shows that something was planned, offered or still to be decided, and nothing shows it happened by the day asked, give the plan first, then say that nothing shows it happened and what is still pending. Look it up first when the notes may have left out what came of it. Do not give a plan as done.

Answer in plain text, briefly, the answer first. If the question rests on something wrong, such as the wrong person, say so first and cite the lines that show it. Otherwise, when you give an answer, open with it, not with "Not known" or with what is true now. After each fact, put in square brackets the notes, links or lines it rests on, for example [N12], [L3] or [D2:4.1]. A closed note shows what was true before, not what is true now. Saying "no" needs support too: a note or line that says it is not so.
When the notes and lines do not say it outright but point one way, give your best inference. Do so too when the question asks what is likely, or what might or could be, or asks you to judge or compare. When you do, say plainly that it is an inference ("Probably ..., because ...") and cite the lines it rests on. Common knowledge about the world, not about these people, may link the cited lines; say so when you use it. Never use an inference to make a wrong premise right: if lines show it was another person or something else, say so instead. Do not answer from what is usual alone, with nothing cited. If nothing in the memory or the conversation bears on the question, answer "Not known."

The memory:
{memory}"""

TOOLS = [dict(name="search_conversation", description="Look up the saved conversation, in one of four uses chosen by what you give: words (find turns), line (the lines around one line), chat (read a whole chat) or nothing (list the chats). Search results are whole turns with the reply after, at most 2 from one chat, one line per row: line id [speaker] (chat date) text.",
              input_schema=dict(type="object", properties=dict(
                  words=dict(type="string", description="a few words; you may join them with OR, AND or NOT (NOT only after another word)"),
                  limit=dict(type="integer", description="with words: how many matches, 1 to 10; 5 if not given"),
                  line=dict(type="string", description="a line id, for example D2:4.1, to see the lines around it"),
                  around=dict(type="integer", description="with line: how many lines each side, 0 to 10; 3 if not given"),
                  chat=dict(type="string", description="a chat id, for example D4, to read the whole chat")), required=[]))]
# As Hermes (agent/conversation_loop.py, session_rules/turns.py at 54bcf3c): a wrap-up notice when the look-up budget is spent, and a
# nudge, up to 3 times a question, when a reply is empty. R3: as Hermes, a text reply is the answer; a given answer is never asked again.
WRAPUP = "[Notice] No more look-ups for this question. Give your answer now, in plain text, from what you already have."
EMPTY_NUDGE = "[Notice] Your previous reply was empty. Use the look-up results above and give your answer in plain text."
CITED = re.compile(r"\b(?:N\d+|L\d+|D\d+:\d+(?:\.\d+)?)\b")
MAX_NUDGES = 3
STOP = set("a an the of to in on at for and or is was are were be been do does did has have had i you he she it they we my your his her their "
           "what who when where which how not with from by as that this there".split())


def visible(lid): return lid in lines and lines[lid]["on"] <= asked


def fmt(lid): l = lines[lid]; return f'{lid} [{l["speaker"]}] ({l["on"]}) {l["text"]}'


def fts_query(text):
    """The model's words as an FTS5 query, as Hermes: every word quoted (so marks in it are plain text), OR, AND and NOT kept;
    plain words are joined by OR, so bm25 ranks turns with more and rarer words first."""
    toks = re.findall(r"[\w']+", text)
    ops = {"OR", "AND", "NOT"}
    words_ = [t for t in toks if t in ops or t.lower() not in STOP]
    out, prev_word = [], False
    for t in words_:
        if t in ops:
            if t == "NOT" and not prev_word: return None        # a NOT with no word before it would silently change meaning
            if out and prev_word: out.append(t); prev_word = False
            continue
        if prev_word: out.append("OR")
        out.append('"' + t.replace('"', '') + '"'); prev_word = True
    while out and out[-1] in ops: out.pop()
    return " ".join(out)


def _int(v, lo, hi, default):
    if v is None or v == "": return default
    return max(lo, min(hi, int(v)))


def chats_seen():
    """The chats said by the day asked, in order: chat -> [date, turn indexes]."""
    out = {}
    for i, t in enumerate(turns):
        if t[3] <= asked: out.setdefault(t[2], [t[3], []])[1].append(i)
    return out


def look_up(name, args, shown):
    """As Hermes's session_search: the use is chosen by what is given (words, then line, then chat, else browse)."""
    if name != "search_conversation": return "No such tool."
    words_, line_, chat_ = (str(args.get(k) or "").strip() for k in ("words", "line", "chat"))
    try:
        limit = _int(args.get("limit"), 1, MAX_SHOW, SHOW); around = _int(args.get("around"), 0, 10, 3)
    except (TypeError, ValueError): return "Bad input: limit and around must be numbers."
    if words_:
        q = fts_query(words_)
        if q is None: return "Bad search: NOT must come after another word."
        if not q: return "No words to look for."
        try: rows = [POS[p] for p in EN.search_turns(DB, q) if p in POS]
        except sqlite3.Error: return "Bad search: use words, joined by OR, AND or NOT if needed."
        hits, per, more = [], collections.Counter(), []
        for i in rows:
            _, tid, chat, on, sids = turns[i]
            if on > asked: continue
            if per[chat] >= PER_CHAT:
                if chat not in more: more.append(chat)
                continue
            if len(hits) >= limit:
                if chat not in more: more.append(chat)
                continue
            per[chat] += 1; hits.append(i)
        want = set()
        for i in hits:
            want.add(i)
            if i + 1 < len(turns) and turns[i + 1][2] == turns[i][2]: want.add(i + 1)
        groups, got = [], set()                                  # next to each other: one block, in conversation order
        for i in sorted(want):
            if groups and groups[-1][-1] == i - 1 and turns[i][2] == turns[i - 1][2]: groups[-1].append(i)
            else: groups.append([i])
        blocks = []
        for g in groups:
            ids_ = [x for j in g for x in turns[j][4] if visible(x)]
            got.update(ids_); blocks.append("\n".join(fmt(x) for x in ids_))
        shown.update(got)
        text = "\n---\n".join(blocks) or "No lines found."
        if more and blocks: text += "\n(More matches in " + ", ".join(more) + "; read the chat, ask for a higher limit, or use other words.)"
        return text
    if line_:
        if not visible(line_): return "No such line."
        k = order.index(line_)
        got = [x for x in order[max(0, k - around):k + around + 1] if lines[x]["chat"] == lines[line_]["chat"] and visible(x)]
        shown.update(got)
        return "\n".join(fmt(x) for x in got) or "No lines found."
    seen = chats_seen()
    if chat_:
        if chat_ not in seen: return "No such chat."
        idx, note = seen[chat_][1], ""
        if len(idx) > LONG_CHAT:                                 # as Hermes's read use for a long session: the first 20 and the last 10
            note = f"\n(Long chat: {len(idx)} turns; the first 20 and the last 10 are shown. Use line or words for the middle.)"
            idx = idx[:20] + idx[-10:]
        got = [x for i in idx for x in turns[i][4] if visible(x)]
        shown.update(got)
        return ("\n".join(fmt(x) for x in got) or "No lines found.") + note
    return "\n".join(f"{c} ({d}): {len(ix)} turns" for c, (d, ix) in seen.items()) or "No chats."


usage = dict(calls=0, inp=0, out=0, cache_write=0, cache_read=0, failed=0, stop=collections.Counter())
cl, REPLIES, LAST_STOP = None, [], [None]
saved = list((replay or {}).get("replies", [])) if replay else None


def call(system, messages):
    """One model call; in replay, the saved reply for the same messages."""
    global cl
    if saved is not None:
        if not saved: return None
        r = saved.pop(0); LAST_STOP[0] = r.get("stop")
        if r["messages"] != json.loads(json.dumps(messages)): raise SystemExit("replay messages differ")
        return r["content"]
    if cl is None:
        import anthropic; cl = anthropic.Anthropic(max_retries=4)
    kw = dict(model=MODEL, max_tokens=MAX_TOKENS, system=[dict(type="text", text=system, cache_control=dict(type="ephemeral"))],
              tools=TOOLS, messages=messages)
    try: r = cl.messages.create(**kw)
    except Exception as e: usage["failed"] += 1; print("call failed:", type(e).__name__, str(e)[:200], flush=True); return None
    content = [b.model_dump(exclude_none=True) for b in r.content]
    REPLIES.append(dict(messages=json.loads(json.dumps(messages)), content=content, stop=r.stop_reason))
    u = r.usage
    usage["calls"] += 1; usage["inp"] += u.input_tokens; usage["out"] += u.output_tokens
    usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0; usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
    usage["stop"][r.stop_reason] += 1; LAST_STOP[0] = r.stop_reason
    if spend() > CAP: raise Capped(f"spend {spend():.4f} is above the cap {CAP}")
    return content


class Capped(Exception): pass


def spend():
    return (usage["inp"] * 2 + usage["cache_write"] * 2.5 + usage["cache_read"] * 0.2 + usage["out"] * 10) / 1e6


def check(a, shown):
    """Hard checks only, on the ids cited in the answer; each failure is a short reason. R3: the answer is free text, so there is no
    as_of or known to check; whether a fact held on a day, and whether an inference is fair, are the model's call."""
    bad = []
    for x in a["cited"]:
        if x not in lines and x in TURN_LINES:
            if not any(visible(y) for y in TURN_LINES[x]): bad.append(f"{x} was said after the day asked")
            elif not any(y in shown for y in TURN_LINES[x]): bad.append(f"{x} was never shown")
            continue
        if x not in notes and x not in links and x not in lines: bad.append(f"{x} does not exist"); continue
        if x in notes or x in links:
            if day((notes.get(x) or links.get(x))["said_on"]) > asked: bad.append(f"{x} was said after the day asked")
        elif not visible(x): bad.append(f"{x} was said after the day asked")
        elif x not in shown: bad.append(f"{x} was never shown")
    return bad


results, memory = [], memory_text()
system = SYSTEM.format(lookups=MAX_LOOKUPS, memory=memory)
import hashlib
SYS_SHA = hashlib.sha256(system.encode()).hexdigest()
if replay and (replay.get("system_sha") != SYS_SHA or replay.get("model") != MODEL): sys.exit("replay: the system prompt or model differs")


def dump():
    json.dump(dict(usage=dict(usage, stop=dict(usage["stop"])), spend_usd=round(spend(), 4), model=MODEL, system_sha=SYS_SHA, store=STORE_SOURCE, memory=memory,
                   results=results, replies=REPLIES if saved is None else (replay or {}).get("replies", [])),
              open(out, "w"), indent=1, ensure_ascii=False, default=str)
shown_by_notes = ({h["line"] for h in notes.values() if said(h)} | {l["line"] for l in links.values() if said(l)}
                  | {e["line"] for h in list(notes) + list(links) for _, _, e in closings(h)})
for q in qs["questions"]:
    messages, wrapped = [], False
    try:
        messages, shown, used, a, nudges, stops = [dict(role="user", content=f'Asked on {asked:%d %B %Y}. Question: {q["q"]}')], set(shown_by_notes), 0, None, [], []

        def tell(text):
            """A notice from code, as Hermes. After a look-up round it goes inside the last tool result (Hermes puts its hints in
            the tool message); after a text reply it is a new user message."""
            last = messages[-1]
            if last["role"] == "user" and isinstance(last["content"], list) and last["content"] and last["content"][-1].get("type") == "tool_result":
                last["content"][-1]["content"] = str(last["content"][-1]["content"]) + "\n\n" + text
            elif last["role"] == "user":
                c = last["content"]
                last["content"] = (c if isinstance(c, list) else [dict(type="text", text=c)]) + [dict(type="text", text=text)]
            else:
                messages.append(dict(role="user", content=[dict(type="text", text=text)]))
        for _ in range(MAX_LOOKUPS + MAX_NUDGES + 3):          # a hard limit on calls for one question, as Hermes's max_iterations
            try: content = call(system, messages)
            except Capped as e:
                results.append(dict(id=q["id"], q=q["q"], answer=None, wrapup=wrapped, checks="failed check", failures=[str(e)], messages=messages[1:])); dump(); sys.exit(str(e))
            if content is None:
                results.append(dict(id=q["id"], q=q["q"], answer=None, wrapup=wrapped, checks="failed check", failures=["model call failed"], messages=messages[1:]))
                dump(); sys.exit(f"model call failed on question {q['id']}")
            stops.append(dict(stop=LAST_STOP[0], blocks=[b.get("type") for b in content]))
            uses = [b for b in content if b.get("type") == "tool_use"]
            if not uses:
                text = "".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
                if text:                                        # as Hermes: a text reply is the answer
                    messages.append(dict(role="assistant", content=content))
                    a = dict(answer=text, cited=list(dict.fromkeys(CITED.findall(text)))); break
                if len(nudges) >= MAX_NUDGES: break
                nudges.append("empty"); tell(EMPTY_NUDGE); continue
            messages.append(dict(role="assistant", content=content))
            res, over = [], False
            for b in uses:
                used += 1
                if used <= MAX_LOOKUPS: res.append(dict(type="tool_result", tool_use_id=b["id"], content=look_up(b["name"], b.get("input") or {}, shown)))
                else: res.append(dict(type="tool_result", tool_use_id=b["id"], content="No more look-ups.")); over = True
            messages.append(dict(role="user", content=res))
            if over:
                if len(nudges) >= MAX_NUDGES: break
                nudges.append("look-up over budget")
            if used >= MAX_LOOKUPS and not wrapped: tell(WRAPUP); wrapped = True
        bad = ["no answer given"] if a is None else check(a, shown)
        if a is not None and stops and stops[-1]["stop"] == "max_tokens": bad.append("answer cut off at the token limit")
        results.append(dict(id=q["id"], q=q["q"], answer=a, lookups=used, nudges=nudges, wrapup=wrapped, replies_seen=stops, checks="ok" if not bad else "failed check",
                            failures=bad, messages=messages[1:]))
    except SystemExit: raise
    except Exception as e:
        results.append(dict(id=q["id"], q=q["q"], answer=None, wrapup=wrapped, checks="failed check", failures=[f"crash: {type(e).__name__}: {e}"],
                            messages=messages[1:], trace=traceback.format_exc()[-1500:]))
    dump()
print(os.path.basename(out), "answered", sum(r["answer"] is not None for r in results), "failed checks", sum(r["checks"] != "ok" for r in results),
      "wrap-ups", sum(bool(r.get("wrapup")) for r in results),
      json.dumps(dict(usage, stop=dict(usage["stop"]))))
