"""The shapes the crier passes around.

Every milestone adds the models it owns here, so the whole data model reads in
one file.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class SendResult(BaseModel):
    """The outcome of one call to Bale. A failure is a value, never an exception."""

    ok: bool
    error: str | None = None


class Note(BaseModel):
    """One item in one of the owner's lists: a ``## id`` heading plus its body."""

    list_name: str
    id: str
    text: str


class Story(BaseModel):
    """One entry in the news feed: a headline, its source and its link.

    ``published`` is timezone-aware UTC whenever the feed gave a date, and
    ``None`` when it did not — a story without a date is still a story.
    """

    title: str
    source: str
    link: str
    guid: str
    published: datetime | None


class Watch(BaseModel):
    """One page changedetection.io is watching: what it is, and when it last changed.

    ``last_changed`` is the API's own epoch second, not a parsed date: it is compared
    across runs as a plain watermark, and 0 means the watch has never changed.
    """

    uuid: str
    title: str
    url: str
    last_changed: int


class Bulletin(BaseModel):
    """One message that goes to Bale.

    Kinds so far: ``smoke``, ``alert``, ``note``, ``news``, ``watch``.

    ``warning`` is a Persian notice for a degraded bulletin that still went out —
    today the English fallback when the news model failed. It is not a send failure.
    """

    kind: str
    text: str
    note_id: str | None = None
    list_name: str | None = None
    warning: str | None = None


class HistoryRecord(BaseModel):
    """One line of the history: one bulletin that was sent, and how it went.

    ``error`` is the sender's own words when the send failed. Without it a refused
    bulletin is a bare ``ok: false``, and the cause — a message past the API's
    character limit, a chat the bot cannot reach — has to be guessed from the text.
    """

    ts: datetime
    kind: str
    text: str
    list_name: str | None = None
    note_id: str | None = None
    ok: bool
    error: str | None = None


class RunReport(BaseModel):
    """What one run did, for the summary line and the exit code.

    ``errors`` holds one reason per failed send, in the order they failed, so the
    journal can say why as well as how many. ``warnings`` holds one Persian notice
    per degraded bulletin; those sent fine and do not make the exit code non-zero.
    """

    sent: int
    failed: int
    producers: list[str]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RunRecord(BaseModel):
    """One line of the run log: what one run did, whether or not it said anything.

    The history records the bulletins the owner read; this records the run itself,
    so a timer that dies is a gap in the log rather than a quiet day. ``only`` is
    ``None`` for the ordinary note run and the ``--only`` values otherwise.
    """

    ts: datetime
    only: list[str] | None = None
    producers: list[str] = Field(default_factory=list)
    sent: int = 0
    failed: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
