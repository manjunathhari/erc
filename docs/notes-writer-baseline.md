# Engram notes writer: baseline (1 December 2026)

## What it is

A memory writer in the style of Hermes Agent, with Engram's rules: nothing is deleted, everything is stored and dated.

- **Sonnet decides meaning.** Once per chat, Claude Sonnet reads the chat and every open note and replies with actions: add, replace, end, correct, same person. Notes are plain sentences about one person; there is no fixed list of kinds and no vocabulary rules in code.
- **Code checks only what needs no meaning** (`engram_notes.py`): the cited line is a line of this chat and not a question; the quote is copied from it; the person is named in it, or is its speaker on a first-person line or a line about no one else, or is the speaker's relative by a family word. For he, she or they, code looks back (same turn or the turn before) to the nearest line that names anyone, and that line must name this person. A relative's "Named X" note makes X one of their names.
- **The store is append-only.** Tables for people, notes and events (added, replaced, ended, corrected, same person, refused, flagged). SQLite triggers refuse any edit or removal. The current state is the notes with no closing event; history comes from the events, with each change's line and date.
- **Background review, as Hermes** (`kit_tools/writer_notes.py`, after every two chats and at the end). It may only add a checked fact or raise a flag (stale, detail, same person, other). It never ends, replaces, corrects or joins. The next chat-close sees new flags and may act only if a line of its own chat states the change.

Files: `engram_notes.py`, `kit_tools/writer_notes.py`, `kit_tools/review_only.py` (runs only the review on a saved memory), `tests/test_notes.py` (12 tests), `tests/notes_data/` (four synthetic conversations and their answer keys).

Run: `python3 -E -P kit_tools/writer_notes.py <repo> <conversation.json> <out.json> [<saved out.json to replay>]` with `ANTHROPIC_API_KEY` set.

## Results (Kaggle, claude-sonnet-5-5)

Pass bar: at most 1 wrong note in 20; none under the wrong person; every current-state check right for each person with a small key (9 in 10 otherwise).

| Run | What ran | Result | Wrong notes | Cost |
|---|---|---|---|---|
| v14 | Rahul, Maya, Dev, 3 runs each (chat-close only) | 5 of 9 pass (7 of 9 on the lenient reading of one Dev check) | 1 in 225, none under the wrong person | $0.97 |
| v15 | Held-out Leah and Omar, 3 runs, code unchanged, key written blind | 3 of 3 pass, 44 of 45 checks | 0, none under the wrong person | $0.28 |
| v16 | Background review alone on 7 saved memories | 4 adds, all right; 8 flags, all true; nothing changed | 0 | $0.26 |

The v14 and v15 runs used the code before the background review was added; v16 tested the review on their saved memories. A full run with the review in place has not been made yet.

## Known limits

- The writer has been tested on four synthetic conversations only.
- Flags fix nothing by themselves; most cite the last chat, so no later chat can act on them.
- Links between people, places and companies are not stored yet, except a relative's link to the speaker through their name.
- Deletion at a person's request (decision D2) is not built in this path.
- Missed by the review in all three Dev runs: Kiran's finished course left open.
