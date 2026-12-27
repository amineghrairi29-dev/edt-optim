"""Teachers and rooms named in a sentence, and the sentence with their ids instead.

A name is matched whatever its script or spelling, by consonant skeleton: "Mme Ben Salah",
"ben salah" and its Arabic spelling find the same teacher. Its id (T2) works as well. Part of
a name works when it holds a distinctive word ("Trabelsi" or "Ben Trabelsi" for "Ali Ben
Trabelsi", not "Ben" alone); common words (days, "salle", titles) never match alone. One word
alone must be spelled as in the name, have a long skeleton, or follow a title: a short
skeleton in another script matches ordinary words too. A name matching several entities,
or a word after a title ("M.", "si", the Arabic for "the teacher") matching nobody, becomes a
question: never a guess.

``pseudonymize`` gives the sentence with each name found replaced by its id: what a model
sees, local or online. The names stay here.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from nlp.models import Candidate, EntityKind, Question, QuestionCode
from nlp.normalize import Word, normalize, skeleton, tokens
from nlp.vocabulary import COMMON, ROOM_KIND, ROOM_WORDS, TITLES, article_free
from solver.models import Instance

_LONGEST_NAME = 6  # words


@dataclass(frozen=True)
class _Entity:
    id: str
    kind: EntityKind
    norm_id: str
    words: tuple[str, ...]  # normalized
    skeletons: tuple[frozenset[str], ...]  # every word of the name
    distinctive: tuple[bool, ...]  # usable without the rest of the name


@dataclass(frozen=True)
class Mention:
    start: int  # index of its first word
    end: int  # after its last word
    candidates: tuple[Candidate, ...]
    about: str  # the words as typed

    @property
    def resolved(self) -> Candidate | None:
        return self.candidates[0] if len(self.candidates) == 1 else None


_SHORT = 3  # a skeleton this long or shorter matches one word alone only when spelled alike


def _word_skeletons(word: str) -> frozenset[str]:
    """A word comparable across scripts, with and without an Arabic prefix ("Ferjani" in
    Arabic starts with the letter of the prefix "and then"); a room word is its kind."""
    if (kind := ROOM_KIND.get(word)) is not None:
        return frozenset({kind})
    return frozenset({skeleton(word), skeleton(article_free(word))})


def _alike(a: Sequence[frozenset[str]], b: Sequence[frozenset[str]]) -> bool:
    return len(a) == len(b) and all(x & y for x, y in zip(a, b, strict=True))


class NameIndex:
    """The teachers and rooms of an instance, by name and by id."""

    def __init__(self, instance: Instance) -> None:
        entities: list[_Entity] = []
        named: list[tuple[str, EntityKind, str]] = [
            *((t.id, "teacher", t.name) for t in instance.teachers),
            *((r.id, "room", r.name) for r in instance.rooms),
        ]
        for id_, kind, name in named:
            words = tokens(name)
            entities.append(
                _Entity(
                    id=id_,
                    kind=kind,
                    norm_id=normalize(id_),
                    words=words,
                    skeletons=tuple(_word_skeletons(w) for w in words),
                    distinctive=tuple(
                        w not in COMMON and len(skeleton(w)) >= _SHORT for w in words
                    ),
                )
            )
        self._entities = tuple(entities)

    def _candidates(self, words: Sequence[str], *, after_title: bool) -> tuple[Candidate, ...]:
        seq = tuple(_word_skeletons(w) for w in words)
        n = len(seq)
        found: list[Candidate] = []
        for e in self._entities:
            whole = _alike(seq, e.skeletons)
            by_id = n == 1 and words[0] == e.norm_id
            # One word alone, sure not to be a lookalike: spelled as in the name, long (the
            # skeleton that matches, not the word without a prefix: "Ferjouli" in Arabic
            # starts with the letter of "and then"), or after a title.
            sure = n > 1 or after_title
            part = all(w not in COMMON for w in words) and any(
                _alike(seq, e.skeletons[i : i + n])
                and any(e.distinctive[i : i + n])
                and (
                    sure
                    or words[0] == e.words[i]
                    or max(map(len, seq[0] & e.skeletons[i])) > _SHORT
                )
                for i in range(len(e.skeletons) - n + 1)
            )
            if whole or by_id or part:
                found.append(Candidate(id=e.id, kind=e.kind))
        return tuple(found)

    def find(
        self, sentence: str, words: Sequence[Word]
    ) -> tuple[tuple[Mention, ...], tuple[Question, ...]]:
        """The names in ``words`` (from ``normalize.words(sentence)``), longest first, and a
        question for each one ambiguous or unknown."""
        texts = [w.text for w in words]
        mentions: list[Mention] = []
        i = 0
        while i < len(texts):
            for k in range(min(_LONGEST_NAME, len(texts) - i), 0, -1):
                after_title = i > 0 and (texts[i - 1],) in TITLES
                candidates = self._candidates(texts[i : i + k], after_title=after_title)
                if candidates:
                    about = sentence[words[i].start : words[i + k - 1].end]
                    mentions.append(Mention(i, i + k, candidates, about))
                    i += k
                    break
            else:
                i += 1
        questions = [
            Question(code=QuestionCode.AMBIGUOUS_NAME, about=m.about, candidates=m.candidates)
            for m in mentions
            if m.resolved is None
        ]
        covered = {j for m in mentions for j in range(m.start, m.end)}
        for j, text in enumerate(texts[:-1]):
            title = (text,) in TITLES or (text,) in ROOM_WORDS
            nxt = j + 1
            if title and j not in covered and nxt not in covered and texts[nxt] not in COMMON:
                questions.append(
                    Question(
                        code=QuestionCode.UNKNOWN_NAME,
                        about=sentence[words[j].start : words[nxt].end],
                    )
                )
        return tuple(mentions), tuple(questions)


def pseudonymize(
    sentence: str,
    words: Sequence[Word],
    mentions: Sequence[Mention],
    alias: Mapping[str, str] | None = None,
) -> str:
    """``sentence`` with each name resolved replaced by its id, or the id's alias."""
    out: list[str] = []
    at = 0
    for m in sorted(mentions, key=lambda m: m.start):
        if m.resolved is None:
            continue
        start, end = words[m.start].start, words[m.end - 1].end
        id_ = m.resolved.id
        out += [sentence[at:start], alias.get(id_, id_) if alias else id_]
        at = end
    out.append(sentence[at:])
    return "".join(out)
