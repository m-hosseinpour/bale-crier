"""The news digest: the feed, filtered, reworded by the LLM, in groups of bulletins.

The producer orchestrates and the modules around it own their parts: ``feed``
fetches and parses, ``select`` filters, prompts, parses the answer and words every
message, and this only decides the order of those steps and what to remember.

The seen set is this producer's own memory, keyed by guid, so it is the producer
that reads and writes it — and the run loop that saves it, after the sends.
"""

import time
from datetime import datetime

from ..config import Settings
from ..llm import Llm, complete
from ..memory import WatcherMemory
from ..models import Bulletin
from .feed import FeedReader, fetch_feed
from .select import (
    CANDIDATE_LIMIT,
    blocklist_words,
    blocked,
    build_messages,
    digest_text,
    feed_failure_text,
    grouped,
    newest_first,
    parse_answer,
    raw_text,
    reword_failed_line,
    remember,
    seen_guids,
)

# A transient provider failure or one bad answer must not turn the whole digest
# into English on the first try. After these attempts the fallback goes out.
LLM_ATTEMPTS = 3
RETRY_DELAY = 1


class NewsProducer:
    name = "news"
    # The digest runs on its own timer, so the note run leaves it out and
    # the two cannot race over one seen set.
    own_timer = True

    def __init__(
        self,
        settings: Settings,
        memory: WatcherMemory,
        *,
        complete: Llm = complete,
        read: FeedReader = fetch_feed,
    ) -> None:
        self._settings = settings
        self._memory = memory
        self._complete = complete
        self._read = read

    def produce(self, now: datetime) -> list[Bulletin]:
        """One bulletin per group: the chosen stories split by ``news_batch_size``.

        ``now`` is the protocol's, not this producer's. The seen set is keyed by
        guid, so nothing here depends on the clock; the parameter stays because
        every producer takes it.
        """
        read = self._read(url=self._settings.news_feed_url, timeout=self._settings.http_timeout)
        if read.stories is None:
            # A read that failed is never a quiet day, and it costs no model call
            # and no memory write: nothing was chosen, so nothing is remembered.
            return [Bulletin(kind=self.name, text=feed_failure_text(read.error))]

        words = blocklist_words(self._settings.news_blocklist)
        seen = seen_guids(self._memory.get(self.name))
        known = set(seen)
        survivors = [
            story
            for story in read.stories
            if not blocked(story.title, words) and story.guid not in known
        ]
        if not survivors:
            return []

        candidates = newest_first(survivors)[:CANDIDATE_LIMIT]
        max_items = self._settings.news_max_items
        messages = build_messages(candidates, max_items=max_items)
        chosen = None
        error = ""
        for attempt in range(LLM_ATTEMPTS):
            llm_read = self._complete(
                messages,
                key=self._settings.open_ai_api_key or "",
                model=self._settings.open_ai_model,
                base_url=self._settings.open_ai_base_url,
                timeout=self._settings.open_ai_timeout,
            )
            if llm_read.text is None:
                error = llm_read.error
            else:
                chosen = parse_answer(llm_read.text, candidates, max_items=max_items)
                if chosen is not None:
                    break
                error = "unparsable answer"
            if attempt + 1 < LLM_ATTEMPTS:
                time.sleep(RETRY_DELAY)

        if chosen is not None and not chosen:
            # The model read the candidates and found none of them worth sending.
            # A quiet run is not a failure and costs no memory write: nothing was
            # carried, so nothing is marked seen, and a story that grows into
            # something important before it leaves the feed can still be picked.
            return []

        batch = self._settings.news_batch_size
        warning = None
        if chosen is not None:
            carried = [item.story for item in chosen]
            texts = grouped(chosen, batch_size=batch, render=digest_text)
        else:
            # The model's failure is the owner's English fallback: the newest
            # survivors go out as they came, capped here because the cap is the
            # settings' business and `raw_text` renders only what it is given.
            carried = candidates[:max_items]
            texts = grouped(carried, batch_size=batch, render=lambda part: raw_text(part, error))
            warning = reword_failed_line(error)

        # Every story the digest carried is marked seen, whichever group carried it:
        # the memory is a fact about the digest. `run_once` still saves it only when
        # every send landed, so a group that failed repeats the whole digest.
        self._memory.set(self.name, {"seen": remember(seen, [story.guid for story in carried])})
        return [Bulletin(kind=self.name, text=text, warning=warning) for text in texts]
