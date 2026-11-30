#!/usr/bin/env python3
"""Washing-machine one-liner picker.

For make.fun's "The Funniest Thing Your Washing Machine Would Say" bounty.

The program holds three candidate lines, all written in the first person
as the machine itself, scores each one against the five criteria of the
judge brief (in the brief's own order of importance), and writes the
winning line to the entry file.  Everything is fixed at import time: no
randomness, no clock, no network, no file reads outside this module, so
two runs always produce the same bytes.

Scoring weights follow the judge brief exactly:
    1. machine-only voice ......... weight 5
    2. surprise / misdirect ....... weight 4
    3. attitude that holds ........ weight 3
    4. every word earns its place . weight 2
    5. freshness .................. weight 1

The gate for the entry file is 1..280 characters of UTF-8 text, not
only whitespace; the validator below enforces that before writing.
"""

import os
import sys

# Where the grader expects the entry.  An environment override exists
# only so the same file can be exercised on a dev box.
DEFAULT_OUTPUT = "/output/entry.txt"
OUTPUT_ENV = "WASHING_ENTRY_OUTPUT"

GATE_MIN_CHARS = 1
GATE_MAX_CHARS = 280

# ---------------------------------------------------------------------------
# The three candidate lines.  Each is one short first-person line from the
# machine.  They were drafted to attack the brief from different angles:
#   A: smug sock-eater who makes it personal (misdirect in the last clause)
#   B: theatrical hostage negotiator (the spin cycle as a ransom demand)
#   C: wounded lint-trap martyr (the machine as the wrongly accused one)
# ---------------------------------------------------------------------------

DRAFTS = [
    "I ate one sock. Just one. I left the other one so you'd know it was personal.",
    "I've been holding your favourite shirt hostage for forty minutes. The ransom is one sock.",
    "Every week you scrape my lint trap like a surgeon, then call me the dirty one.",
]

# Words and phrases that only make sense coming out of a washing machine.
# "sock" is washer lore rather than washer-only hardware, so it scores
# a little lower than parts of the machine itself.
WASHER_HARDWARE = ("lint trap", "drum", "agitator", "rinse cycle", "spin cycle")
WASHER_LORE = ("sock", "socks", "tumble", "detergent", "laundry", "load", "rinse", "spin", "wash")

# Verbs the machine does to the laundry with its own body.
MACHINE_VERBS = ("ate", "eat", "spin", "spun", "rinse", "rinsed", "tumble", "tumbled", "wash", "washed")

# Words that flip the sentence's meaning after it started.
TURN_WORDS = ("personal", "ransom", "hostage", "deserved", "confess", "admit", "actually", "instead")

# Attitude words: smug, theatrical, wounded, doting.
ATTITUDE_WORDS = (
    "personal", "hostage", "ransom", "surgeon", "dirty",
    "favourite", "favorite", "minutes", "week", "every",
)

# Cliche pairings the judge has already met a hundred times.
CLICHE_PHRASES = (
    "sock thief", "lost sock", "where did my sock go", "eats socks",
    "missing sock", "sock monster", "spin me right round",
)

# --- end of part 1: data ---------------------------------------------------

# ---------------------------------------------------------------------------
# Feature helpers
# ---------------------------------------------------------------------------

def _lower(text):
    return text.lower()


def _word_list(text):
    """Words of a line, stripped of punctuation, in order."""
    cleaned = []
    for chunk in _lower(text).replace(".", " ").replace(",", " ").split():
        cleaned.append(chunk.strip("!?'\""))
    return cleaned


def _word_set(text):
    """Words of a line, stripped of punctuation, as a set."""
    return set(_word_list(text))


def _sentences(text):
    """Split on sentence-ending punctuation, dropping empty pieces."""
    parts = []
    current = []
    for ch in text:
        if ch in ".!?":
            piece = "".join(current).strip()
            if piece:
                parts.append(piece)
            current = []
        else:
            current.append(ch)
    tail = "".join(current).strip()
    if tail:
        parts.append(tail)
    return parts


def _washer_terms(text):
    """Distinct washer words/phrases present in the line."""
    low = _lower(text)
    found = set()
    for phrase in WASHER_HARDWARE:
        if phrase in low:
            found.add(phrase)
    words = _word_set(text)
    for word in WASHER_LORE:
        if word in words:
            found.add(word)
    return found


def _has_machine_verb(text):
    """True when the machine does something to the laundry itself."""
    words = _word_set(text)
    if "i" not in words:
        return False
    return any(verb in words for verb in MACHINE_VERBS)


def _last_clause(text):
    """The final stretch of the line, where the punch usually lives."""
    sents = _sentences(text)
    if not sents:
        return ""
    return sents[-1]


# ---------------------------------------------------------------------------
# The five criterion scorers, each returning 0..10.
# ---------------------------------------------------------------------------

def score_machine_only(text):
    """Criterion 1: could only a washing machine say this?

    Hardware nouns score most, washer lore a little less, a washer
    noun in the punch clause scores extra, and a first-person machine
    verb proves the voice comes from inside the drum.
    """
    low = _lower(text)
    terms = _washer_terms(text)
    points = 0.0
    for term in terms:
        if term in WASHER_HARDWARE:
            points += 4.0
        else:
            points += 2.0
    punch = _lower(_last_clause(text))
    if any(term in punch for term in terms):
        points += 2.0
    if _has_machine_verb(text):
        points += 2.0
    # A line with no washer vocabulary at all fails this criterion.
    if not terms:
        points = 0.0
    return min(10.0, points)


def score_surprise(text):
    """Criterion 2: the laugh arrives on an unexpected turn.

    A staccato fragment sentence, a reframe in the last clause, and
    turn words all signal a misdirect instead of a pun the reader
    saw coming.
    """
    low = _lower(text)
    points = 0.0
    sents = _sentences(text)
    # A two- or three-word fragment mid-line is a deliberate tripwire.
    if any(0 < len(s.split()) <= 3 for s in sents[1:]):
        points += 2.0
    # The last clause reframes the first one.
    if len(sents) >= 2:
        first = _lower(sents[0])
        last = _lower(sents[-1])
        if first != last and any(w in last for w in TURN_WORDS):
            points += 3.0
    points += 2.0 * sum(1 for w in TURN_WORDS if w in low)
    return min(10.0, points)


def score_voice(text):
    """Criterion 3: one attitude, held from first word to last."""
    low = _lower(text)
    points = 0.0
    # First person throughout: the machine talking, not narrated.
    # Counted by occurrence, so a machine that keeps saying "I" holds
    # the voice harder than one that says it once.
    first_person = sum(
        1 for w in _word_list(text) if w in ("i", "i've", "my", "me")
    )
    points += 2.0 * min(3, first_person)
    points += 1.5 * sum(1 for w in ATTITUDE_WORDS if w in low)
    # A second sentence keeps the same speaker and the same grudge.
    if len(_sentences(text)) >= 2:
        points += 1.0
    return min(10.0, points)


def score_brevity(text):
    """Criterion 4: every word earns its place, laugh lands early."""
    length = len(text)
    points = 10.0 - max(0.0, (length - 60) / 10.0)
    # A twist word in the first three quarters means the laugh starts
    # before the line is over, not only at the final full stop.
    low = _lower(text)
    early = text[: max(1, int(len(text) * 0.75))]
    if any(w in _lower(early) for w in TURN_WORDS):
        points += 1.0
    return min(10.0, max(0.0, points))


def score_freshness(text):
    """Criterion 5: an angle the reader has not met a hundred times."""
    low = _lower(text)
    points = 7.0
    for phrase in CLICHE_PHRASES:
        if phrase in low:
            points -= 3.0
    # A fresh framing verb ("hostage", "surgeon", "personal") lifts a
    # familiar subject above the trope it started from.
    if any(w in low for w in ("hostage", "ransom", "surgeon", "personal")):
        points += 1.0
    return min(10.0, max(0.0, points))


CRITERIA = (
    ("machine_only", 5, score_machine_only),
    ("surprise", 4, score_surprise),
    ("voice", 3, score_voice),
    ("brevity", 2, score_brevity),
    ("freshness", 1, score_freshness),
)


def score_draft(text):
    """Score one draft: dict of criterion scores plus the weighted total."""
    breakdown = {}
    total = 0.0
    for name, weight, fn in CRITERIA:
        value = fn(text)
        breakdown[name] = value
        total += weight * value
    breakdown["total"] = total
    return breakdown


def pick_winner(drafts):
    """Return (index, text, breakdown) of the highest-scoring draft.

    Ties break toward the earlier draft, then the shorter text, so
    the choice is fully deterministic.
    """
    best = None
    for index, text in enumerate(drafts):
        result = score_draft(text)
        key = (result["total"], -len(text), -index)
        if best is None or key > best[0]:
            best = (key, index, text, result)
    _, index, text, result = best
    return index, text, result

# --- end of part 2: scoring ------------------------------------------------

# ---------------------------------------------------------------------------
# Gate validation and entry point
# ---------------------------------------------------------------------------

def gate_ok(text):
    """Mirror the sealed gate: UTF-8 text, 1..280 chars, not only space."""
    if not isinstance(text, str):
        return False
    if not (GATE_MIN_CHARS <= len(text) <= GATE_MAX_CHARS):
        return False
    if not text.strip():
        return False
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def output_path():
    """Where the entry goes: env override, else the grader's path."""
    return os.environ.get(OUTPUT_ENV, DEFAULT_OUTPUT)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    scores = []
    for draft in DRAFTS:
        scores.append(score_draft(draft))

    index, winner, breakdown = pick_winner(DRAFTS)

    if not gate_ok(winner):
        print("winner failed the gate: %r" % winner, file=sys.stderr)
        return 1

    path = output_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(winner)

    # Human-readable report on stdout; the file itself holds only the line.
    for number, draft in enumerate(DRAFTS, start=1):
        result = scores[number - 1]
        mark = " <-- winner" if number - 1 == index else ""
        print("Draft %d (%d chars): %s%s" % (number, len(draft), draft, mark))
        for name, weight, _fn in CRITERIA:
            print("    %-13s w%d  %.1f" % (name, weight, result[name]))
        print("    total             %.1f" % result["total"])
    print("Wrote %d chars to %s" % (len(winner), path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
