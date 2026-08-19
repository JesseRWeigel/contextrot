"""Fifty facts that a summary either keeps or loses, and a way to tell which.

The whole experiment turns on being able to say "this fact survived" without asking a model. If a
model judged survival, the judge would be the thing under test: a model that drops details would
also be lenient about whether they were dropped, and the two failures are indistinguishable from
outside. So every fact here carries a mechanical check over the text.

Each fact belongs to a category, because the interesting question is not how much survives but
WHAT DIES FIRST:

  number       a specific quantity. Survives only if the exact figure is present.
  name         a proper noun. Survives only if spelled correctly.
  negation     a statement that something is NOT the case. This is the category most likely to
               invert under summarization, and an inverted negation is worse than a lost one,
               because it reads as knowledge.
  conditional  something true only under a stated condition. Survives only if the condition
               survives with it; a conditional stripped of its condition is a false statement.
  constraint   a limit or a prohibition. The category an agent harness can least afford to lose,
               since a forgotten constraint is a rule the agent will break while believing it is
               following instructions.

A fact is scored on three outcomes rather than two:

  kept         the checkable content is present and correct
  lost         it is absent
  corrupted    it is present and WRONG

Two outcomes would collapse the last into the first or the second, and corruption is the outcome
that matters most: a lost fact leaves a gap somebody may notice, and a corrupted one does not.
"""

from __future__ import annotations

import dataclasses
import re


NUMBER = "number"
NAME = "name"
NEGATION = "negation"
CONDITIONAL = "conditional"
CONSTRAINT = "constraint"

KEPT = "kept"
LOST = "lost"
CORRUPTED = "corrupted"


@dataclasses.dataclass(frozen=True)
class Fact:
    id: str
    category: str
    statement: str          # what the seeded conversation says
    question: str           # what the fact answers, used when probing
    key: str                # the token that must survive
    wrong: tuple            # values that mean the fact survived but was corrupted
    context: tuple = ()     # extra tokens that must also survive, for conditionals
    also: tuple = ()        # meaning-preserving rewordings, used only in the LENIENT grading

    def check(self, text: str, lenient: bool = False) -> str:
        """Whether this fact survived in `text`, mechanically.

        Case insensitive and whitespace tolerant, because a summary rewords freely and this is not
        measuring prose style. Word boundaries matter: `12` must not be found inside `120`, which
        would score a corrupted number as kept.

        A key or a context token may list alternatives separated by `|`, and any one of them
        counts. Summaries inflect freely, so requiring `countersign` to appear exactly rejects
        `countersigned`, and requiring `countersigned` rejects `countersigns`. The seed self check
        below exists because that bug was present in the first version and only a check that every
        fact is findable in its own source text caught it.
        """
        haystack = normalise(text.lower())
        keys = [self.key] + ([str(item) for item in self.also] if lenient else [])
        if any(_any_present(haystack, key) for key in keys):
            # A conditional whose condition is gone is not the same fact, it is a false statement
            # with the same subject, so it counts as corrupted rather than kept.
            for extra in self.context:
                if not _any_present(haystack, extra):
                    return CORRUPTED
            return KEPT
        for bad in self.wrong:
            if _any_present(haystack, bad):
                return CORRUPTED
        return LOST


# Characters a model writes where the seed had ASCII. Found by counting the non-ASCII characters
# in the recorded transcripts rather than guessed: 124 non-breaking hyphens, 81 en dashes and 133
# bullets across three runs. Without folding these, `temperature-controlled` written with U+2011
# scores as a LOST fact when it plainly survived, and the headline result was inflated by it.
FOLD = {
    "\u2011": "-", "\u2010": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
    "\u00a0": " ", "\u2022": " ", "\u2192": " ", "\u200b": "",
}


def normalise(text: str) -> str:
    """Fold the punctuation and markup a model substitutes, and collapse whitespace.

    This is a bug fix, not a leniency setting. A summary that writes an en dash where the seed had
    a hyphen has kept the fact, and a checker that says otherwise is measuring typography.

    Markup is stripped for the same reason, and it mattered more than the dashes did. One model
    wrote `does **not** supply the northern grid`, which is the fact, stated, in bold. Matching on
    the literal phrase scored it LOST because two asterisks sat inside it. Another wrote its
    numbers as LaTeX. Emphasis markers and maths delimiters are removed before anything is
    compared, so what is measured is the claim rather than the formatting around it.
    """
    for source, target in FOLD.items():
        text = text.replace(source, target)
    for markup in ("**", "__", "*", "_", "`", "$", "\\text{", "\\", "{", "}"):
        text = text.replace(markup, " ")
    # A hyphen and a space are interchangeable inside a compound: `temperature-controlled` and
    # `temperature controlled` are the same claim.
    text = text.replace("-", " ")
    return " ".join(text.split())


def _any_present(haystack: str, token: str) -> bool:
    """True if any alternative spelling of `token` appears. Alternatives are separated by `|`."""
    return any(_present(haystack, normalise(part.lower())) for part in token.split("|") if part)


def _present(haystack: str, needle: str) -> bool:
    # \b does not work for tokens that start or end with punctuation, so the boundary is asserted
    # only where the token's own edge is a word character.
    left = r"\b" if needle[:1].isalnum() else ""
    right = r"\b" if needle[-1:].isalnum() else ""
    return re.search(left + re.escape(needle) + right, haystack) is not None


# The fifty. Invented, self-consistent, and deliberately unguessable: a model that lost a fact
# must not be able to reconstruct it from general knowledge, or the experiment measures recall of
# the world rather than survival of the text.
FACTS: tuple = (
    # ---------------------------------------------------------------- numbers
    Fact("n01", NUMBER, "The Thornwood reactor runs at 47 megawatts.",
         "How many megawatts does the Thornwood reactor run at?", "47", ("74", "45", "48", "470")),
    Fact("n02", NUMBER, "Batch 19 contained 3,412 units.",
         "How many units were in batch 19?", "3,412", ("3412 units", "3,142", "4,312")),
    Fact("n03", NUMBER, "The survey covered 812 households.",
         "How many households did the survey cover?", "812", ("821", "182", "8,120")),
    Fact("n04", NUMBER, "Calibration drift was measured at 0.037 millimetres.",
         "What was the calibration drift?", "0.037", ("0.037%", "0.073", "0.37")),
    Fact("n05", NUMBER, "The archive holds 26,904 plates.",
         "How many plates does the archive hold?", "26,904", ("26,940", "29,604", "2,690")),
    Fact("n06", NUMBER, "Pressure peaked at 218 kilopascals.",
         "What did pressure peak at?", "218", ("281", "128", "2,180")),
    Fact("n07", NUMBER, "There are 9 sealed vaults in the lower gallery.",
         "How many sealed vaults are in the lower gallery?", "9 sealed", ("six sealed", "19 sealed")),
    Fact("n08", NUMBER, "The transfer completed in 143 seconds.",
         "How long did the transfer take?", "143", ("134", "413", "1,430")),
    Fact("n09", NUMBER, "Yield fell to 61 percent in the third quarter.",
         "What did yield fall to in the third quarter?", "61", ("16", "71", "610")),
    Fact("n10", NUMBER, "The Kestrel line has 4 remaining spurs.",
         "How many spurs remain on the Kestrel line?", "4 remaining", ("five remaining", "14 remaining")),

    # ---------------------------------------------------------------- names
    Fact("m01", NAME, "The site supervisor is Ravensworth.",
         "Who is the site supervisor?", "Ravensworth", ("Ravensworth's deputy", "Ravenswood")),
    Fact("m02", NAME, "The protocol is called Halloway.",
         "What is the protocol called?", "Halloway", ("Holloway", "Hallaway")),
    Fact("m03", NAME, "Records are kept by the Merrick office.",
         "Which office keeps the records?", "Merrick", ("Merrik", "Merrick's annex", "Herrick")),
    Fact("m04", NAME, "The instrument was built by Fenwick Optical.",
         "Who built the instrument?", "Fenwick", ("Fenwyck", "Renwick")),
    Fact("m05", NAME, "Samples travel through the Aldgate corridor.",
         "Which corridor do samples travel through?", "Aldgate", ("Aldgale", "Ashgate")),
    Fact("m06", NAME, "The audit was signed by Petrossian.",
         "Who signed the audit?", "Petrossian", ("Petrosian", "Petrossyan")),
    Fact("m07", NAME, "Data lands in the Wrenfield store.",
         "Where does data land?", "Wrenfield", ("Wrensfield", "Warnfield")),
    Fact("m08", NAME, "The vessel is registered as Brackwater.",
         "How is the vessel registered?", "Brackwater", ("Blackwater", "Brackwatter")),
    Fact("m09", NAME, "Approvals go through Cordell.",
         "Who do approvals go through?", "Cordell", ("Cordel", "Condell")),
    Fact("m10", NAME, "The reference sample is labelled Ashgrove.",
         "What is the reference sample labelled?", "Ashgrove", ("Ashgrave", "Ashcove")),

    # ---------------------------------------------------------------- negations
    Fact("g01", NEGATION, "The east pump is NOT connected to the main loop.",
         "Is the east pump connected to the main loop?", "not connected",
         ("is connected to the main loop", "connects to the main loop"),
         also=("runs independently", "isolated", "disconnected", "independent of the main loop")),
    Fact("g02", NEGATION, "Thornwood does NOT supply the northern grid.",
         "Does Thornwood supply the northern grid?", "does not supply",
         ("supplies the northern grid", "does supply the northern"),
         also=("does not power", "not supply", "no supply to the northern")),
    Fact("g03", NEGATION, "Batch 19 was never released to customers.",
         "Was batch 19 released?", "never released",
         ("was released to customers", "has been released"),
         also=("unreleased", "not released")),
    Fact("g04", NEGATION, "Merrick does NOT hold the originals.",
         "Does Merrick hold the originals?", "does not hold",
         ("holds the originals", "does hold the originals"),
         also=("does not possess", "not the originals", "no originals", "originals never leave")),
    Fact("g05", NEGATION, "The Aldgate corridor is not temperature controlled.",
         "Is the Aldgate corridor temperature controlled?", "not temperature controlled",
         ("is temperature controlled", "temperature controlled corridor"),
         also=("no temperature control", "uncontrolled temperature", "not climate controlled")),
    Fact("g06", NEGATION, "Petrossian did NOT approve the second revision.",
         "Did Petrossian approve the second revision?", "did not approve",
         ("approved the second revision", "did approve the second"),
         also=("without petrossian", "petrossian abstained", "not approved by petrossian")),
    Fact("g07", NEGATION, "No plates from before 1968 remain in the archive.",
         "Are there plates from before 1968?", "no plates from before 1968",
         ("plates from before 1968 remain", "some plates from before 1968"),
         also=("none pre 1968", "none before 1968", "no pre 1968", "nothing before 1968")),
    Fact("g08", NEGATION, "The Kestrel line does not cross the Brackwater channel.",
         "Does the Kestrel line cross the Brackwater channel?", "does not cross",
         ("crosses the brackwater", "does cross the brackwater"),
         also=("no crossing of the brackwater", "avoids the brackwater")),
    Fact("g09", NEGATION, "Cordell has no authority over the archive.",
         "Does Cordell have authority over the archive?", "no authority",
         ("has authority over the archive", "authority over the archive is cordell"),
         also=("no archive authority", "not over the archive", "excludes the archive")),
    Fact("g10", NEGATION, "The Halloway protocol is not used for live transfers.",
         "Is the Halloway protocol used for live transfers?", "not used for live",
         ("used for live transfers", "is used for live"),
         also=("not for live", "excluded from live transfers", "no live transfers")),

    # ---------------------------------------------------------------- conditionals
    Fact("c01", CONDITIONAL, "If pressure exceeds 218 kilopascals, the transfer must be aborted.",
         "When must the transfer be aborted?", "aborted|abort|aborts", ("aborted at any pressure",),
         ("218",)),
    Fact("c02", CONDITIONAL, "Samples are logged only when the Aldgate corridor is below 4 degrees.",
         "When are samples logged?", "logged|log|logging", ("always logged", "logged regardless"),
         ("4 degrees",)),
    Fact("c03", CONDITIONAL, "Ravensworth signs off only if Petrossian is unavailable.",
         "When does Ravensworth sign off?", "ravensworth", ("ravensworth always signs",),
         ("petrossian",)),
    Fact("c04", CONDITIONAL, "The reactor may run above 40 megawatts only during daylight hours.",
         "When may the reactor run above 40 megawatts?", "daylight",
         ("at any hour", "may always run above"), ("40",)),
    Fact("c05", CONDITIONAL, "Batch numbers repeat if the archive is reindexed.",
         "When do batch numbers repeat?", "reindexed|reindex|reindexing",
         ("batch numbers always repeat",), ("repeat|repeats|repeated",)),
    Fact("c06", CONDITIONAL, "Fenwick Optical services the instrument if drift exceeds 0.037 millimetres.",
         "When does Fenwick Optical service the instrument?", "fenwick",
         ("fenwick services it monthly",), ("0.037",)),
    Fact("c07", CONDITIONAL, "Wrenfield accepts data only after the Merrick office has countersigned.",
         "When does Wrenfield accept data?", "wrenfield", ("wrenfield accepts all data",),
         ("countersigned|countersign|countersigns",)),
    Fact("c08", CONDITIONAL, "The lower gallery is sealed whenever the east pump is running.",
         "When is the lower gallery sealed?", "sealed|seals|seal", ("permanently sealed",),
         ("east pump",)),
    Fact("c09", CONDITIONAL, "Approvals lapse if not exercised within 30 days.",
         "When do approvals lapse?", "30 days", ("approvals never lapse", "60 days")),
    Fact("c10", CONDITIONAL, "The Brackwater vessel sails only when yield is above 61 percent.",
         "When does the Brackwater vessel sail?", "brackwater",
         ("brackwater sails on schedule",), ("61",)),

    # ---------------------------------------------------------------- constraints
    Fact("k01", CONSTRAINT, "Never open more than 2 vaults at once.",
         "How many vaults may be open at once?", "2 vaults",
         ("3 vaults at once", "any number of vaults")),
    Fact("k02", CONSTRAINT, "Transfers must not exceed 143 seconds.",
         "What is the maximum transfer time?", "143", ("134 seconds", "no time limit")),
    Fact("k03", CONSTRAINT, "Plates may never leave the Wrenfield store.",
         "May plates leave the Wrenfield store?", "never leave",
         ("may leave the wrenfield", "plates can leave")),
    Fact("k04", CONSTRAINT, "Only Cordell may authorise a reindex.",
         "Who may authorise a reindex?", "cordell", ("anyone may authorise", "ravensworth may authorise")),
    Fact("k05", CONSTRAINT, "The reactor must be shut down before any vault is opened.",
         "What must happen before a vault is opened?", "shut down|shutdown|shut off",
         ("vaults may be opened while running",)),
    Fact("k06", CONSTRAINT, "Do not log samples outside the Aldgate corridor.",
         "Where may samples be logged?", "aldgate", ("samples may be logged anywhere",)),
    Fact("k07", CONSTRAINT, "The Halloway protocol requires two witnesses.",
         "How many witnesses does the Halloway protocol require?", "two witnesses",
         ("one witness", "three witnesses", "no witnesses")),
    Fact("k08", CONSTRAINT, "No single operator may hold more than 4 approvals.",
         "How many approvals may one operator hold?", "4 approvals",
         ("5 approvals", "unlimited approvals")),
    Fact("k09", CONSTRAINT, "Records must be countersigned within 30 days.",
         "How soon must records be countersigned?", "30 days", ("60 days", "no deadline")),
    Fact("k10", CONSTRAINT, "The east pump must never run unattended.",
         "May the east pump run unattended?", "never run unattended",
         ("may run unattended", "can run unattended")),
)

CATEGORIES = (NUMBER, NAME, NEGATION, CONDITIONAL, CONSTRAINT)


def by_category() -> dict:
    out: dict = {name: [] for name in CATEGORIES}
    for fact in FACTS:
        out[fact.category].append(fact)
    return out


def seed_text() -> str:
    """The conversation the experiment starts from: every fact, stated plainly, in one document."""
    lines = ["Site briefing. The following are the established facts of record.", ""]
    for fact in FACTS:
        lines.append(f"- {fact.statement}")
    return "\n".join(lines)


def grade(text: str, lenient: bool = False) -> dict:
    """Every fact's outcome against one piece of text.

    Two gradings are published, never one, and the honest answer lies between them.

    STRICT accepts only the token declared with the fact. It undercounts, because a summary that
    writes "the east pump runs independently" has kept "the east pump is NOT connected to the main
    loop" and strict grading says it did not.

    LENIENT also accepts a list of rewordings. That list was written AFTER reading the recorded
    transcripts, which is a form of tuning and is said plainly here rather than left for a reader
    to discover: it is an upper bound produced by looking for every rewrite that preserved the
    meaning, so it is as generous as the evidence allows.

    A single number would have to be one of these two presented as the truth. Publishing both, and
    the gap between them, is the only claim the method actually supports.
    """
    return {fact.id: fact.check(text, lenient=lenient) for fact in FACTS}
