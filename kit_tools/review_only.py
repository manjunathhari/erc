"""Step 16 test: run only the background review once, over a whole conversation, on a memory rebuilt from a saved run.
  python3 -E -P review_only.py <repo> <conversation.json> <saved notes_*.json> <out.json>
The memory is rebuilt from the saved run's notes and events (no model call). Then one review call is made with the step 16
prompt, allowed to add from any line (one review at the end, standing in for the reviews after every two chats). Nothing in the
saved run is changed."""
import json, os, re, sys, collections
repo, convf, savedf, out = sys.argv[1:5]
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, repo); sys.path.insert(0, here); os.chdir(repo)
from kit_tools.lme_gpt4o import split_sentences
import engram_notes as EN

src = open(os.path.join(here, "writer_notes.py")).read()
ns = {}
for name in ("RULES", "REVIEW_PROMPT"):
    m = re.search(rf'^{name} = """(.*?)"""', src, re.S | re.M)
    ns[name] = m[1]
conv, saved = json.load(open(convf)), json.load(open(savedf))
memory = EN.Notes(speakers=conv["speakers"])
for ch in conv["chats"]:
    for t in ch["turns"]:
        for k, s in enumerate(split_sentences(t["text"]), 1):
            memory.add_line(f"{t['id']}.{k}", t["id"], t["speaker"], s, ch["date"])
for p in saved["people"]: memory.db.execute("INSERT INTO people(name, first_line) VALUES (?, NULL)", (p,))
for n, h in enumerate(saved["history"], 1):
    memory.db.execute("INSERT INTO notes(id, person, text, line, quote, said_on, n) VALUES (?,?,?,?,?,?,?)",
                      (h["id"], h["person"], h["text"], h["line"], h["quote"], h["said_on"], int(h["id"][1:])))
for e in saved["events"]:
    if e["kind"] in ("flagged",): continue
    memory.db.execute("INSERT INTO note_events(kind, note, other, line, said_on, quote, why, decided_by, recorded_at) VALUES (?,?,?,?,?,?,?,?,?)",
                      (e["kind"], e["note"], e["other"], e["line"], e["said_on"], e["quote"] or "", e["why"] or "", e["decided_by"], "rebuilt"))
memory.db.commit()
assert memory.current() == saved["current"], "rebuilt memory differs from the saved run"

allowed = list(memory.order)
closed = [h for h in memory.history() if h["state"]["state"] != "open"]
p = ns["REVIEW_PROMPT"].format(links="\n".join(f'{d["id"]} | {d["src"]} | {d["relation"]} | {d["dst"]} | {d["line"]}' for d in memory.open_links()) or "(none)", rules=ns["RULES"], since=allowed[0] + " onwards",
        closed="\n".join(f'{h["person"]} | {h["text"]}' for h in closed) or "(none)",
        speakers=" and ".join(conv["speakers"]), people=", ".join(memory.people()) or "(none)",
        view="\n".join(f'{d["id"]} | {d["person"]} | {d["text"]} | {d["line"]}' for d in memory.open_notes()) or "(none)",
        flags="(none)", lines="\n".join(f"{l} [{memory.lines[l].speaker}] {memory.lines[l].text}" for l in allowed))
import anthropic
r = anthropic.Anthropic(max_retries=4).messages.create(model="claude-sonnet-5-5", max_tokens=16000, messages=[{"role": "user", "content": p}])
reply = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
usage = dict(inp=r.usage.input_tokens, out=r.usage.output_tokens, stop=r.stop_reason)
found = None
for st in [i for i, c in enumerate(reply) if c == "{"]:
    try: got, _ = json.JSONDecoder().raw_decode(reply[st:])
    except ValueError: continue
    if isinstance(got, dict) and set(got) <= {"add", "flag"} and got: found = got
J, results = found or {}, []
for x in J.get("add", []) if isinstance(J.get("add"), list) else []:
    try:
        nid = memory.add(memory.chat_of(str(x.get("line"))) or "", str(x.get("person", "")).strip(), str(x.get("note", "")), str(x.get("line", "")),
                         str(x.get("quote", "")), decided_by="review")
        results.append(dict(action="add", item=x, applied=True, result=nid))
    except EN.Refused as e: results.append(dict(action="add", item=x, applied=False, result=str(e)))
for x in J.get("flag", []) if isinstance(J.get("flag"), list) else []:
    try:
        n = memory.flag(str(x.get("kind", "")), str(x.get("why", ""))[:200], note_id=(str(x.get("id") or "").strip() or None),
                        a=x.get("a"), b=x.get("b"), line=(str(x.get("line") or "").strip() or None))
        results.append(dict(action="flag", item=x, applied=True, result=n))
    except EN.Refused as e: results.append(dict(action="flag", item=x, applied=False, result=str(e)))
json.dump(dict(usage=usage, prompt=p, reply=reply, results=results, current_after=memory.current(), open_flags=memory.open_flags()),
          open(out, "w"), indent=1, ensure_ascii=False, default=str)
print(os.path.basename(out), usage, "adds", sum(r["action"] == "add" and r["applied"] for r in results),
      "flags", sum(r["action"] == "flag" and r["applied"] for r in results), "refused", sum(not r["applied"] for r in results))
