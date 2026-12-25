"""One run: ask the producers, send every bulletin, record every outcome."""

from collections.abc import Callable, Sequence
from datetime import datetime

from .bale import send_message
from .config import Settings
from .history import append
from .memory import WatcherMemory
from .models import HistoryRecord, RunRecord, RunReport, SendResult
from .news.producer import NewsProducer
from .notes.producer import NoteProducer
from .producers import Producer, SmokeProducer
from .runs import append as append_run
from .watchers.changedetection import ChangedetectionWatcher
from .watchers.disk import DiskWatcher

Sender = Callable[..., SendResult]

SMOKE = SmokeProducer.name
DISK = DiskWatcher.name
CHANGEDETECTION = ChangedetectionWatcher.name
NOTE = NoteProducer.name
NEWS = NewsProducer.name

# Every name `--only` may name, whether or not this run can build it.
KNOWN_PRODUCERS = (SMOKE, DISK, CHANGEDETECTION, NOTE, NEWS)

# A sender that failed without a word — an empty `error` — still gets a line in the
# journal, and an empty one there would read as a bug in the reporting.
NO_REASON = "بدون توضیح"


def build_producers(
    settings: Settings,
    *,
    memory: WatcherMemory,
    only: Sequence[str] | None = None,
) -> list[Producer]:
    available: dict[str, Producer] = {}
    if settings.smoke:
        available[SmokeProducer.name] = SmokeProducer()
    # The disk needs no key and no network, so it is always registered.
    available[DiskWatcher.name] = DiskWatcher(settings, memory)
    # Without the API key changedetection refuses every read, so the watcher is not
    # registered at all rather than registering one that can only fail.
    if settings.changedetection_api_key:
        available[ChangedetectionWatcher.name] = ChangedetectionWatcher(settings, memory)
    # The note producer needs no model: its bulletin carries the note's own text
    # unless `CRIER_NOTE_REWORD` asks for an expansion. The digest does need one,
    # so no key means no digest. The digest's feed is fetched at produce time, so
    # an unreachable feed is not a reason to leave it out.
    available[NoteProducer.name] = NoteProducer(settings)
    if settings.open_ai_api_key:
        available[NewsProducer.name] = NewsProducer(settings, memory)

    if only is not None:
        unknown = [name for name in only if name not in KNOWN_PRODUCERS]
        if unknown:
            raise ValueError(f"unknown producer name: {', '.join(unknown)}")
        return [available[name] for name in only if name in available]

    if settings.smoke:
        # The smoke producer is the deploy check, and it stays one fixed message: a
        # run that is proving the path must not also spend a note on the owner.
        return [available[SmokeProducer.name]]

    return [producer for producer in available.values() if not producer.own_timer]


def run_once(
    settings: Settings,
    *,
    now: datetime,
    send: Sender = send_message,
    only: Sequence[str] | None = None,
) -> RunReport:
    memory = WatcherMemory.load(settings.watchers_state_path)
    producers = build_producers(settings, memory=memory, only=only)

    sent = 0
    failed = 0
    errors: list[str] = []
    warnings: list[str] = []
    for producer in producers:
        # Per producer, because one that also writes back — today only the
        # changedetection watcher, which clears the pages' unread dots — must learn
        # whether *its* bulletin landed, not how the run as a whole went.
        landed = True
        for bulletin in producer.produce(now):
            if bulletin.warning and bulletin.warning not in warnings:
                warnings.append(bulletin.warning)
            result = send(
                bulletin.text,
                token=settings.bale_bot_token,
                chat_id=settings.bale_chat_id,
                timeout=settings.http_timeout,
            )
            if result.ok:
                sent += 1
            else:
                failed += 1
                errors.append(result.error or NO_REASON)
            landed = landed and result.ok
            # Written for a failed send too: a silent failure is the one outcome the
            # owner cannot debug afterwards.
            append(
                HistoryRecord(
                    ts=now,
                    kind=bulletin.kind,
                    text=bulletin.text,
                    list_name=bulletin.list_name,
                    note_id=bulletin.note_id,
                    ok=result.ok,
                    error=result.error,
                ),
                path=settings.history_path,
                max_lines=settings.history_max_lines,
            )
        # A producer that must know how its bulletin went says so by having this
        # method; the ones that do not are told nothing and need nothing.
        notify = getattr(producer, "sent", None)
        if notify is not None:
            notify(ok=landed, now=now)

    # Saved only when every send landed: a failed send must cost a repeat next run,
    # never the change it was carrying. A crash between produce and send already left
    # the memory unsaved for the same reason.
    if not failed:
        memory.save()

    producer_names = [producer.name for producer in producers]
    # Written even when the run said nothing and even when it built no producer: a
    # stale line is the dashboard's signal that the timer stopped, and a missing line
    # must mean the run never finished, not that it had nothing to say.
    append_run(
        RunRecord(
            ts=now,
            only=list(only) if only is not None else None,
            producers=producer_names,
            sent=sent,
            failed=failed,
            errors=list(errors),
            warnings=list(warnings),
        ),
        path=settings.runs_path,
        max_lines=settings.runs_max_lines,
    )

    return RunReport(
        sent=sent,
        failed=failed,
        producers=producer_names,
        errors=errors,
        warnings=warnings,
    )
