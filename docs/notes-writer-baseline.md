# Engram notes writer: baseline (1 December 2026)

## What it is

A memory writer in the style of Hermes Agent, with Engram's rules: nothing is deleted, everything is stored and dated.

- **Sonnet decides meaning.** Once per chat, Claude Sonnet reads the chat and every open note and replies with actions: add, replace, end, correct, same person. Notes are plain sentences about one person; there is no fixed list of kinds and no vocabulary rules in code.
- **Code checks only what needs no meaning** (`engram_notes.py`): the cited line is a line of this chat and not a question; the quote is copied from it; the person is named in it, or is its speaker on a first-person line or a line about no one else, or is the speaker's relative by a family word. For he, she or they, code looks back (same turn or the turn before) to the nearest line that names anyone, and that line must name this person. A relative's "Named X" note makes X one of their names.
- **The store is append-only.** Tables for people, notes and events (added, replaced, ended, corrected, same person, refused, flagged). SQLite triggers refuse any edit or removal. The current state is the notes with no closing event; history comes from the events, with each change's line and date.
- **Background review, as Hermes** (`kit_tools/writer_notes.py`, after every two chats and at the end). It may only add a checked fact or raise a flag (stale, detail, same person, other). It never ends, replaces, corrects or joins. The next chat-close sees new flags and may act only if a line of its own chat states the change.

- **Typed links, riding on notes** (steps 17 and 18). A note may carry one link: the same fact as a tie from the note's person to another person or to a named place, company, group or thing (kinds: person, place, organisation, group, thing). Code saves the note first, then the link with the note's own line and quote, and pairs them. A link must name what its note names, starts at the note's person, and is checked at both ends like a note. When a note is replaced, ended or corrected, code closes its link with the same line; a new link on the new note records which link it follows. A link is never given, replaced or ended on its own. One tie per note. `graph()` returns the people, things and open links.

Files: `engram_notes.py`, `kit_tools/writer_notes.py`, `kit_tools/review_only.py` (runs only the review on a saved memory), `tests/test_notes.py` (17 tests), `tests/notes_data/` (four synthetic conversations, their answer keys, and the Leah expected-links list).

Run: `python3 -E -P kit_tools/writer_notes.py <repo> <conversation.json> <out.json> [<saved out.json to replay>]` with `ANTHROPIC_API_KEY` set.

## Results (Kaggle, claude-sonnet-5-5)

Pass bar: at most 1 wrong note in 20; none under the wrong person; every current-state check right for each person with a small key (9 in 10 otherwise).

| Run | What ran | Result | Wrong notes | Cost |
|---|---|---|---|---|
| v14 | Rahul, Maya, Dev, 3 runs each (chat-close only) | 5 of 9 pass (7 of 9 on the lenient reading of one Dev check) | 1 in 225, none under the wrong person | $0.97 |
| v15 | Held-out Leah and Omar, 3 runs, code unchanged, key written blind | 3 of 3 pass, 44 of 45 checks | 0, none under the wrong person | $0.28 |
| v16 | Background review alone on 7 saved memories | 4 adds, all right; 8 flags, all true; nothing changed | 0 | $0.26 |
| v17 | Leah, 3 runs, with review and first links | Notes 2 of 3 pass (41 of 45); links 5, 5, 4 of 7 core | 0, none under the wrong person | $0.54 |
| v18 | Leah, 3 runs, links riding on notes (this baseline) | Notes 3 of 3 pass (45 of 45); links 7, 7, 7 of 7 core, none wrong or stale | 0 in 89 open notes | $0.58 |

The v14 and v15 runs used the code before the background review was added; v16 tested the review on their saved memories. v17 and v18 ran the full path, review included, on Leah only.

## Known limits

- The writer has been tested on four synthetic conversations only.
- Flags fix nothing by themselves; most cite the last chat, so no later chat can act on them.
- Links have been tested on Leah only. A known place is named only by its words in the cited line, its turn or the turn before, so a true link is sometimes refused when the other speaker talks in between; a place may also be given two names across runs ("Cedar Lane Community Garden" and the same with "committee").
- No reader yet: the store has not been asked questions.
- Deletion at a person's request (decision D2) is not built in this path.
- Missed by the review in all three Dev runs: Kiran's finished course left open.
