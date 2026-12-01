"""Engram memory, the notes path (step 13, 1 Dec 2026; his direction 20:12: "write the new prompt and the simpler code ... the
same as the hermes").

As in Hermes Agent, a model keeps short plain notes about each person and decides what they mean: it adds, replaces and ends
notes. Unlike Hermes, nothing is overwritten or deleted. Every change is a new dated event; an old note stays in the history
with the line that ended or replaced it. Code reads no meaning. It only guards the record:
  - the cited line is a line of this chat and not a question;
  - the quote is copied word for word from that line;
  - the person is named in that line or in a line just before it (same turn or the turn before, found by code), or is its speaker (on a first-person line, or a line that points at
    no one else: no he/she/they, family word, other speaker or other known person), or is the speaker's
    relative named by a family word ("my dad", "Dad"), or the listener's ("your dad");
  - a replace, end or correct names a note that is open and was shown to the model; a replace, or a correct with a new value,
    must also name the note's person in its line or name line.
"""
from __future__ import annotations

import datetime
import json
import re
import sqlite3

try:
    from engram_knowledge import relations as _R
    _FAMILY = {}
    for _t in (_R.ONE_PERSON, _R.SEVERAL):
        for _form, _base in _t.items(): _FAMILY.setdefault(_base, set()).add(_form)
except Exception:   # outside the repo: a small table of the same words
    _FAMILY = {"mother": {"mother", "mum", "mom", "mama", "ma", "mommy"}, "father": {"father", "dad", "papa", "daddy", "pa"},
               "sister": {"sister"}, "brother": {"brother"}, "wife": {"wife"}, "husband": {"husband"}, "son": {"son"},
               "daughter": {"daughter"}, "cousin": {"cousin"}, "aunt": {"aunt"}, "uncle": {"uncle"},
               "grandmother": {"grandmother", "grandma", "granny", "nana"}, "grandfather": {"grandfather", "grandpa", "grandad"}}
for _base in list(_FAMILY): _FAMILY[_base] = set(_FAMILY[_base]) | {_base}

NOTES_VERSION = "notes-1"
EVENT_KINDS = ("added", "replaced", "ended", "corrected", "same_person", "refused", "flagged")
FLAG_KINDS = ("stale", "detail", "same_person", "other")   # step 16: a background review may only add and flag (as Hermes)
_FIRST = re.compile(r"(?i)\b(?:i|me|my|mine|myself|i'm|i've|i'd|i'll|i’m|i’ve|i’d|i’ll|we|our|us)\b")
_TITLES = {"mr", "mrs", "ms", "miss", "dr", "prof", "sir", "madam"}
_NAMED = re.compile(r"^\s*(?:[Ii]s\s+)?[Nn]amed\s+([A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)*)\s*\.?\s*$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS people (name TEXT PRIMARY KEY, first_line TEXT);
CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, person TEXT NOT NULL, text TEXT NOT NULL, line TEXT NOT NULL,
                                  quote TEXT NOT NULL, said_on TEXT, n INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS note_events (n INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, note TEXT, other TEXT,
                                        line TEXT, said_on TEXT, quote TEXT NOT NULL DEFAULT '', why TEXT NOT NULL DEFAULT '',
                                        decided_by TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS notes_never_changed BEFORE UPDATE ON notes BEGIN SELECT RAISE(ABORT, 'notes are never changed'); END;
CREATE TRIGGER IF NOT EXISTS notes_never_removed BEFORE DELETE ON notes BEGIN SELECT RAISE(ABORT, 'notes are never removed'); END;
CREATE TRIGGER IF NOT EXISTS events_never_changed BEFORE UPDATE ON note_events BEGIN SELECT RAISE(ABORT, 'events are never changed'); END;
CREATE TRIGGER IF NOT EXISTS events_never_removed BEFORE DELETE ON note_events BEGIN SELECT RAISE(ABORT, 'events are never removed'); END;
"""


class Refused(Exception):
    """A hard check failed; the reason is recorded as a "refused" event (without the content)."""


def norm(text: str) -> str:
    t = (text or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').lower()
    return " ".join(re.sub(r"[^\w'%,.\- ]+", " ", t).split()).strip(" .,")


def _words(name: str) -> list[str]:
    return [w for w in norm(name).replace(".", "").split() if w not in _TITLES]


def _has_words(text: str, words: list) -> bool:
    """The words appear together in the text as whole words ("Ana" is not in "Banashankari")."""
    if not words: return False
    tw = " ".join(re.findall(r"[\w'-]+", norm(text).replace("'s", " ")))
    return re.search(rf"(?<![\w'-]){re.escape(' '.join(words))}(?![\w'-])", tw) is not None


class Line:
    def __init__(self, line_id, turn, speaker, text, said_on):
        self.id, self.turn, self.speaker, self.text, self.said_on = line_id, turn, speaker, text, said_on


class Notes:
    def __init__(self, path=":memory:", speakers=()):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA recursive_triggers = ON")   # INSERT OR REPLACE must fire the delete guard too
        self.db.executescript(SCHEMA + """
CREATE TRIGGER IF NOT EXISTS people_never_changed BEFORE UPDATE ON people BEGIN SELECT RAISE(ABORT, 'people are never changed'); END;
CREATE TRIGGER IF NOT EXISTS people_never_removed BEFORE DELETE ON people BEGIN SELECT RAISE(ABORT, 'people are never removed'); END;
""")
        self.speakers = tuple(speakers)
        self.lines: dict[str, Line] = {}
        self.order: list[str] = []
        self.turns: list[str] = []

    # ---- the conversation's lines
    def add_line(self, line_id, turn, speaker, text, said_on):
        self.lines[line_id] = Line(line_id, turn, speaker, text, said_on)
        self.order.append(line_id)
        if not self.turns or self.turns[-1] != turn: self.turns.append(turn)

    def chat_of(self, line_id):
        return line_id.split(":")[0] if line_id in self.lines else None

    # ---- the record
    def event(self, kind, decided_by, note=None, other=None, line=None, quote="", why=""):
        assert kind in EVENT_KINDS
        said = self.lines[line].said_on if line in self.lines else None
        cur = self.db.execute("INSERT INTO note_events(kind, note, other, line, said_on, quote, why, decided_by, recorded_at) "
                              "VALUES (?,?,?,?,?,?,?,?,?)", (kind, note, other, line, said, quote, why[:300], decided_by,
                                                             datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")))
        self.db.commit()
        return cur.lastrowid

    def events(self, note=None) -> list[dict]:
        q = "SELECT n, kind, note, other, line, said_on, quote, why, decided_by FROM note_events"
        rows = self.db.execute(q + (" WHERE note=? OR other=? ORDER BY n" if note else " ORDER BY n"), (note, note) if note else ()).fetchall()
        return [dict(zip(("n", "kind", "note", "other", "line", "said_on", "quote", "why", "decided_by"), r)) for r in rows]

    def state(self, note_id) -> dict:
        for e in self.events(note_id):
            if e["note"] != note_id: continue
            if e["kind"] == "corrected": return dict(state="corrected", by=e["line"], on=e["said_on"], new=e["other"])
            if e["kind"] == "replaced": return dict(state="replaced", by=e["line"], on=e["said_on"], new=e["other"])
            if e["kind"] == "ended": return dict(state="ended", by=e["line"], on=e["said_on"])
        return dict(state="open")

    def people(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT name FROM people ORDER BY rowid")]

    def groups(self) -> dict:
        parent = {p: p for p in self.people()}
        def find(x):
            while parent.setdefault(x, x) != x: x = parent[x]
            return x
        for e in self.events():
            if e["kind"] == "same_person": parent[find(e["note"])] = find(e["other"])
        out = {}
        for p in parent: out.setdefault(find(p), set()).add(p)
        return {p: frozenset(g) for g in out.values() for p in g}

    def open_notes(self, people=None) -> list[dict]:
        rows = self.db.execute("SELECT id, person, text, line, quote, said_on FROM notes ORDER BY n").fetchall()
        want = None
        if people is not None:
            g = self.groups(); want = set().union(*[g.get(p, {p}) for p in people]) if people else set()
        out = []
        for r in rows:
            d = dict(zip(("id", "person", "text", "line", "quote", "said_on"), r))
            if want is not None and d["person"] not in want: continue
            if self.state(d["id"])["state"] == "open": out.append(d)
        return out

    def current(self) -> dict:
        """person -> open notes (a same-person group is shown under its first-named member)."""
        g, out = self.groups(), {}
        for d in self.open_notes():
            head = sorted(g.get(d["person"], {d["person"]}), key=lambda p: self.people().index(p))[0]
            out.setdefault(head, []).append(d["text"])
        return out

    def history(self) -> list[dict]:
        rows = self.db.execute("SELECT id, person, text, line, quote, said_on FROM notes ORDER BY n").fetchall()
        return [dict(zip(("id", "person", "text", "line", "quote", "said_on"), r), state=self.state(r[0])) for r in rows]

    # ---- the hard checks (no reading of meaning)
    def _citable(self, line_id, chat):
        if line_id not in self.lines or self.chat_of(line_id) != chat: raise Refused("not a line of this chat")
        if self.lines[line_id].text.rstrip().endswith("?"): raise Refused("a question is never a source")

    def _quoted(self, line_id, quote):
        q = norm(quote)
        if len(q) < 2: raise Refused("no quote")
        if q not in norm(self.lines[line_id].text): raise Refused("the quote is not copied from the line")

    def _name_line_ok(self, line_id, name_line):
        if name_line not in self.lines: return False
        a, b = self.lines[line_id], self.lines[name_line]
        if self.chat_of(name_line) != self.chat_of(line_id): return False
        return self.order.index(name_line) < self.order.index(line_id) and (a.turn == b.turn or self.turns.index(a.turn) - self.turns.index(b.turn) == 1)

    def _relation(self, person):
        """("Maya", "father") for "Maya's father", else None."""
        m = re.fullmatch(r"(.+?)['’]s\s+(.+)", (person or "").strip())
        if not m: return None
        base = next((b for b, forms in _FAMILY.items() if norm(m[2]) in forms), None)
        return (m[1].strip(), base) if base else None

    def _named(self, person, line: Line, speaker_ok=True) -> bool:
        text = line.text or ""
        rel = self._relation(person)
        if rel:
            owner, base = rel
            for form in _FAMILY[base]:
                f = re.escape(form)
                if norm(line.speaker) == norm(owner) and re.search(rf"(?i)(?:^|\bmy\s+|[^\w'’])(?:{f})\b", text) \
                        and not re.search(rf"(?i)(?:\b(?:your|his|her|their)\s+|\w['’]s\s+)(?:{f})\b", text): return True
                if norm(line.speaker) != norm(owner) and owner in self.speakers and re.search(rf"(?i)\byour\s+(?:{f})\b", text): return True
                if re.search(rf"(?i)\b{re.escape(owner)}['’]s\s+(?:{f})\b", text): return True
            return False
        w = _words(person)
        if not w: return False
        if speaker_ok and norm(person) == norm(line.speaker) and (_FIRST.search(text) or not self._about_someone_else(line)): return True
        return _has_words(text, w[:1]) or _has_words(text, w)

    def _about_someone_else(self, line: Line) -> bool:
        """The line points at someone other than its speaker: a third-person word (he, she, they ...), a family word, another
        speaker, or another known person. Then the speaker may be its person only if the line is in the first person."""
        text = line.text or ""
        if re.search(r"(?i)\b(?:he|she|they|him|her|them|his|hers|their|theirs)\b", text): return True
        if any(re.search(rf"(?i)\b{re.escape(f)}\b", text) for forms in _FAMILY.values() for f in forms if len(f) > 2): return True
        others = [p for p in list(self.speakers) + self.people() if norm(p) != norm(line.speaker) and not self._relation(p)]
        return any(_words(p) and _has_words(text, _words(p)[:1]) for p in others)

    def given_names(self, person) -> list:
        """Names a relative is known by: open notes of the form "Named Arjun" (step 14: "Rahul's cousin" is then also "Arjun")."""
        out = []
        for d in self.open_notes([person]):
            m = _NAMED.match(d["text"] or "")
            if m: out.append(m[1].strip())
        return out

    def _names_person(self, person, line: Line, speaker_ok=True) -> bool:
        g = self.groups()
        names = set(g.get(person, {person}))
        given = set()
        for p in list(names): given |= set(self.given_names(p))
        return any(self._named(p, line, speaker_ok) for p in names) or any(self._named(p, line, False) for p in given - names)

    _THIRD = r"\b(?:he|she|they|him|her|them|his|hers|their|theirs|he's|she's|they're)\b"

    def _refs(self, line: Line):
        """Positions of words that point at a person: names of known people and other speakers, given names, family words."""
        t = norm(line.text).replace("'s", " ")
        names = set(self.speakers) | set(self.people())
        for p in self.people(): names |= set(self.given_names(p))
        pos = []
        for n in names:
            if self._relation(n) or norm(n) == norm(line.speaker): continue
            w = _words(n)[:1]
            m = w and re.search(rf"(?<![\w'-]){re.escape(w[0])}(?![\w'-])", t)
            if m: pos.append(m.start())
        for forms in _FAMILY.values():
            for f in forms:
                m = len(f) > 2 and re.search(rf"(?<![\w'-]){re.escape(f)}(?![\w'-])", t)
                if m: pos.append(m.start())
        return pos

    def _points_back(self, line: Line) -> bool:
        """May a line just before supply the person? Not when the line's first word for a person is I/my or a name or family
        word (that is who it is about); yes when it is he/she/they, or the line has no word for a person at all."""
        t = norm(line.text).replace("'s", " ")
        third = re.search(r"(?i)" + self._THIRD, t)
        first = _FIRST.search(t)
        others = ([first.start()] if first else []) + self._refs(line)
        if not others: return True
        return bool(third) and all(p > third.start() for p in others)

    def _person_ok(self, person, line_id, name_line):
        if not (person or "").strip(): raise Refused("no person")
        line = self.lines[line_id]
        if self._names_person(person, line): return None
        if not self._points_back(line): raise Refused("the person is not named in the line or a line just before it")
        for cand in reversed(self.order[:self.order.index(line_id)]):   # nearest line that names anyone must name this person
            if not self._name_line_ok(line_id, cand): break
            if self._names_person(person, self.lines[cand], False): return cand
            if self._refs(self.lines[cand]): break
        raise Refused("the person is not named in the line or a line just before it")

    def _open_in_view(self, note_id, view):
        if note_id not in view: raise Refused("the note was not shown")
        if self.state(note_id)["state"] != "open": raise Refused("the note is not open")

    # ---- what the model may do
    def _new_note(self, person, text, line_id, quote, decided_by, why):
        if not (text or "").strip(): raise Refused("no note text")
        if person not in self.people(): self.db.execute("INSERT INTO people(name, first_line) VALUES (?,?)", (person, line_id))
        n = (self.db.execute("SELECT COALESCE(MAX(n), 0) FROM notes").fetchone()[0] or 0) + 1
        nid = f"N{n}"
        self.db.execute("INSERT INTO notes(id, person, text, line, quote, said_on, n) VALUES (?,?,?,?,?,?,?)",
                        (nid, person, text.strip(), line_id, quote, self.lines[line_id].said_on, n))
        self.event("added", decided_by, note=nid, line=line_id, quote=quote, why=why)
        return nid

    def standard(self, person):
        """One form for a relative: "Dev's dad" and "Dev's father" are both "Dev's father"."""
        rel = self._relation(person)
        return f"{rel[0]}'s {rel[1]}" if rel else (person or "").strip()

    def add(self, chat, person, text, line, quote, name_line=None, decided_by="model", why=""):
        person = self.standard(person)
        if decided_by == "review":   # step 16 (review B1, S2): a review adds only to a known person, and never brings back a closed note
            if person not in self.people(): raise Refused("a review adds only to a known person")
            group = self.groups().get(person, {person})
            for h in self.history():
                if h["person"] in group and h["state"]["state"] != "open" and (h["line"] == line or norm(h["text"]) == norm(text)):
                    raise Refused("that note was replaced or ended; a review cannot bring it back")
        self._citable(line, chat); self._quoted(line, quote); found = self._person_ok(person, line, name_line)
        m = _NAMED.match(text or "")
        if m and not any(_has_words(self.lines[l].text, _words(m[1])[:1]) for l in (line, found) if l):
            raise Refused("the name is not in the line or its name line")
        same = [d for d in self.open_notes([person]) if norm(d["text"]) == norm(text)]
        if same: raise Refused("already noted")
        return self._new_note(person, text, line, quote, decided_by, why)

    def replace(self, chat, view, note_id, text, line, quote, name_line=None, decided_by="model", why=""):
        self._citable(line, chat); self._quoted(line, quote); self._open_in_view(note_id, view)
        person = self.db.execute("SELECT person FROM notes WHERE id=?", (note_id,)).fetchone()[0]
        self._person_ok(person, line, name_line)
        if norm(text) == norm(self.db.execute("SELECT text FROM notes WHERE id=?", (note_id,)).fetchone()[0]): raise Refused("no change")
        new = self._new_note(person, text, line, quote, decided_by, why)
        self.event("replaced", decided_by, note=note_id, other=new, line=line, quote=quote, why=why)
        return new

    def end(self, chat, view, note_id, line, quote, decided_by="model", why=""):
        self._citable(line, chat); self._quoted(line, quote); self._open_in_view(note_id, view)
        return self.event("ended", decided_by, note=note_id, line=line, quote=quote, why=why)

    def correct(self, chat, view, note_id, text, line, quote, name_line=None, decided_by="model", why=""):
        self._citable(line, chat); self._quoted(line, quote); self._open_in_view(note_id, view)
        person = self.db.execute("SELECT person FROM notes WHERE id=?", (note_id,)).fetchone()[0]
        if (text or "").strip(): self._person_ok(person, line, name_line)   # a new value must be about the same person
        new = self._new_note(person, text, line, quote, decided_by, why) if (text or "").strip() else None
        self.event("corrected", decided_by, note=note_id, other=new, line=line, quote=quote, why=why)
        return new

    def same_person(self, chat, a, b, line, decided_by="model", why=""):
        if line not in self.lines or self.chat_of(line) != chat: raise Refused("not a line of this chat")
        a, b = self.standard(a), self.standard(b)
        if a not in self.people() or b not in self.people(): raise Refused("both must be known people")
        if a == b: raise Refused("the same name")
        l = self.lines[line]
        if not (self._named(a, l) and self._named(b, l)): raise Refused("the line does not name both")
        return self.event("same_person", decided_by, note=a, other=b, line=line, why=why)

    # ---- step 16 (his choice 1 Dec 22:28, "safety is better ... same as Hermes"): a background review adds and flags only
    def flag(self, kind, why, note_id=None, a=None, b=None, line=None, decided_by="review"):
        """A flag changes nothing: it is a dated event that the next chat-close pass and the person can see. A note flag names a
        note that is open; a same-person flag names two known people; a cited line, if any, must be a real line."""
        kind = (kind or "").strip().lower()
        if kind not in FLAG_KINDS: raise Refused("not a kind of flag")
        if any(e["kind"] == "flagged" and e["why"].startswith(kind + ":") and e["note"] == (note_id if kind != "same_person" else self.standard(a or ""))
               for e in self.events()): raise Refused("already flagged")
        if line and line not in self.lines: raise Refused("not a line of the conversation")
        if kind == "same_person":
            a, b = self.standard(a or ""), self.standard(b or "")
            if a not in self.people() or b not in self.people() or a == b: raise Refused("both must be known people")
            return self.event("flagged", decided_by, note=a, other=b, line=line, why=f"{kind}: {why}")
        if not note_id or not self.db.execute("SELECT 1 FROM notes WHERE id=?", (note_id,)).fetchone(): raise Refused("no such note")
        if self.state(note_id)["state"] != "open": raise Refused("the note is not open")
        return self.event("flagged", decided_by, note=note_id, line=line, why=f"{kind}: {why}")

    def open_flags(self) -> list[dict]:
        """Flags still worth showing: on a note that is still open, or on two people not yet joined."""
        g, out = self.groups(), []
        for e in self.events():
            if e["kind"] != "flagged": continue
            if e["why"].startswith("same_person:"):
                if e["other"] not in g.get(e["note"], {e["note"]}): out.append(e)
            elif self.state(e["note"])["state"] == "open": out.append(e)
        return out

    def refused(self, line, action, reason):
        return self.event("refused", "code", line=line if line in self.lines else None, why=f"{action}: {reason}")

    def check_record(self) -> list[str]:
        """Every note and every change points to a line; nothing has gone."""
        problems = []
        for r in self.db.execute("SELECT id, line FROM notes"):
            if r[1] not in self.lines: problems.append(f"note {r[0]} has no line")
        for e in self.events():
            if e["kind"] in ("added", "replaced", "ended", "corrected", "same_person") and e["line"] not in self.lines:
                problems.append(f"event {e['n']} has no line")
        return problems
