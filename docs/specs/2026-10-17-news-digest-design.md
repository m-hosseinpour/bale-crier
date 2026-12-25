# bale-crier — the news digest (design)

Settled with the owner on 2026-10-17. This is the second design document. The first,
`2026-10-17-bale-crier-design.md`, covers the path end to end, the owner's lists and
the other watchers; it points here for this subsystem.

## What it is

One message per group of `CRIER_NEWS_BATCH_SIZE` stories (default five), drawn from a Google News
query, selected and written in Persian by the LLM. The owner asked for it on 2026-10-17 — the news he
wants is AI trends; it now runs three times a day (09:07, 15:07 and 21:07).

It is a **producer**, like the disk watcher and the note producer, so the run loop, the Bale
sender and the history are untouched.

It is **not** the news of `bale-news-digest`: that project reads Bale channels. This one reads a
web feed, which is a new capability in this repo. The owner ruled that nothing moves between the
two projects.

## Vocabulary

One new word, settled with the owner on 2026-10-17.

| word | what it is |
| --- | --- |
| `story` | one entry in the feed: a headline, its source and its link |

A `story` is not a `note`: a note is the owner's own text in `lists/`, a story is someone else's
headline. The message that carries the chosen stories is a `bulletin` — the word the project
already has, and the digest is one of them.

## The source

A Google News search, `https://news.google.com/rss/search?q=…`, whose query the owner owns and may
tighten whenever he likes. The default, tightened on 2026-11-05:

```
AI ("new model" OR releases OR launches OR unveils OR breakthrough OR "state of the art"
OR "major shift" OR "turning point" OR milestone OR shock OR "first ever")
-investment -funding -startup -stocks -earnings -lawsuit when:1d
```

The first default (the owner's query of 2026-10-17,
`"new features" OR "now available" OR "update" OR "version" AI (tool OR model) …`) is gone: he
asked on 2026-11-05 for only the most valuable news, and that query led with device updates and
listicles. The query now carries the words a model release or a big shift is written with, and it
only decides what the model gets to see; the prompt decides what is worth sending.

Measured on 2026-10-17, so a later reader does not have to probe again:

- **The HTML search page is not fetchable from a server.** `https://news.google.com/search?q=…`
  answers `302` to `google.com/sorry` — Google's bot check. Scraping it is a dead end.
- **The RSS form works.** The same query on `/rss/search` answers `200`,
  `application/xml; charset=utf-8`, and carried **53 items** for one day — a figure that moves
  day to day with the news, so nothing depends on it. Each item has `title` (with the source
  name appended after `" - "`), `link`, `guid`, `pubDate` and `source`.
- **The item link is a Google redirect**, not the publisher's URL, and `requests` cannot resolve
  it: the page is a JavaScript shell, and a probe of Google's `batchexecute` endpoint came back
  with a null result. A real browser does resolve it — headless Chromium reached
  `https://tech-insider.org/codex-cli-0-163-ai-coding-agents-2026/` from the link. So the link
  works for the owner tapping it in Bale, which is all that is needed; the server never resolves
  it.
- **The feed is noisy and repeats itself.** The 53 items included a California legislative update
  and a Netflix story, and four different outlets carried the same DeepSeek release.

Measured again on 2026-11-05 with the tightened query: the feed answers with **100 items** — Google's
cap for one query — the 60 newest of them spanning about twenty hours, so the candidate cap costs at
most the oldest few of a day, which an earlier run already saw. A dry run of the new prompt on that
feed picked six stories out of 94 survivors (three model releases, a world model, an embodied-AI
benchmark and a regulator's warning) and left the press releases alone.

## One run, step by step

1. Fetch `CRIER_NEWS_FEED_URL` with `requests`, the project's `http_timeout`, and parse the XML
   with the standard library's `ElementTree`. A failed read is tried once more after three seconds
   (the host throttles and drops connections; measured 2026-11-16), and the second attempt's
   outcome is the one used. A transport error, a non-200 or unparsable XML is a **feed failure**
   (below).
2. Turn each item into a `story`: `title`, `source`, `link`, `guid`, `published`. The title carries
   the source appended to it (`" - The Straits Times"`, sometimes `" - https://tech-insider.org/"`);
   it is stripped using that item's own `<source>`. A `<source>` that is a URL is shown by its
   hostname.
3. Drop the stories whose title matches the **hard filter**.
4. Drop the stories whose guid is already in the **seen set**.
5. If nothing is left, the run sends nothing: a day without news is not a failure.
6. Hand the survivors, newest first, to the LLM, capped at `CANDIDATE_LIMIT` (60). Each survivor is
   given to it as a number, its title and its source. It chooses only the stories that clear the
   bar and writes one short Persian line for each — or answers `0|` alone, meaning none did.
7. Render the bulletins: one per group of `CRIER_NEWS_BATCH_SIZE` stories, each a short Persian
   header, then its stories as their Persian lines, source names and Google News links.
8. Add the chosen stories' guids to the seen set. A quiet run adds none.

## The hard filter and the model

Both, in that order — the owner's ruling of 2026-10-17.

**The hard filter** is a list of words; a story whose title contains one of them is dropped before
the model ever sees it. Matching is case-insensitive and on word boundaries, so `ban` does not fire
on `urban`. The list is the owner's: it comes from `CRIER_NEWS_BLOCKLIST` (comma-separated), and
when that is empty the built-in default is used —
`funding, raises, valuation, lawsuit, ban, regulation, layoffs, earnings, iPhone, iOS, Android,
gaming, laptop, laptops, GPU, driver, drivers, DLSS, Fitbit, Sims, Chrome, Netflix`. The first
eight are news types the owner does not want; the rest are consumer-device words, added after
measuring three days of feeds, where the query then in use pulled in phone, gaming and driver
releases. Matching is whole-word, so the plural forms that the titles used are listed too. A domain
blocklist was considered and dropped: the owner chose words only.

**The model** then reads the survivors and returns the digest in one call, which the code renders as
several bulletins (one per group). One call per run, not per message: the prompt is written for the
whole digest, and a call per group would ask the model to rank the day's news again and again.

It is not asked for "the most important of what is here" — that instruction filled the digest with
whatever the feed happened to carry. On 2026-11-05 the owner asked for a far stricter bar: only news
that is genuinely valuable reaches him. The prompt now names four categories that qualify and
everything else that must be dropped:

| qualifies | does not |
| --- | --- |
| a new AI model, especially a frontier or open-weight one | a product or feature announcement, a minor version |
| a leap in capability — a record broken, a problem solved | funding, a commercial deal, an earnings report |
| an event whose impact goes past one company or device | a list, a how-to, a rumour, a prediction |
| a serious documented warning from a credible body | anything confined to one company, device or market |

It is still told to keep each headline's meaning with no claim of its own added, to write fresh
Persian with a correct U+200C in every half-space word, to put the most important first, to choose at
most `CRIER_NEWS_MAX_ITEMS` (default 10 — fewer is the normal case now), and to carry one story per
event — which is the only place the several outlets carrying one release are collapsed, since the
seen set works by guid and those are separate guids.

**A quiet run is a real answer.** When no candidate clears the bar the model is told to answer
`0|` and nothing else. Its index is 0, which no story ever has, so it cannot be mistaken for one; the
parser accepts it only as the whole answer, which keeps a truncated or garbled call a **model
failure** rather than a false quiet day. An empty selection sends nothing and marks nothing seen, so
a story that grows into something important before it leaves the feed can still be picked by a later
run.

**The model answers with indices, not links.** Each answer line is `<index>|<Persian sentence>`,
where `<index>` is the story's number in the list it was given. The code maps the index back to the
real title, source and link, so a model that invents a link is impossible rather than merely
unlikely. Parsing splits each line on its **first** `|`, so a `|` inside the Persian sentence is
harmless. An index out of range, a line that does not parse, or an answer with no usable line at all
is a **model failure** (below); `0|` alone is the empty selection, not a failure. The order of the
answer is the order of the message, and the code truncates it to `CRIER_NEWS_MAX_ITEMS` however many
lines the model returned.

## What goes out

```
چند خبر تازه از دنیای هوش مصنوعی:

۱. <the model's Persian line>
منبع: [The Straits Times](https://news.google.com/rss/articles/…)

۲. …
```

Numbered with Persian digits, one blank line between stories. The header is one fixed Persian
sentence, a constant: no date and no count (owner's ruling, 2026-10-17).

The address is a Markdown link whose label is the source name (owner's choice, 2026-10-29): Bale
formats every message as Markdown, with no `parse_mode` to ask for, so `[name](url)` renders as a
tappable name and the owner never sees the three-hundred-character Google News redirect. A story
with no source keeps the address and takes the label «لینک خبر». A `]` in the source name and a
parenthesis in the address would both end the link early, so the label loses its brackets and the
address has them percent-encoded — the same address a browser opens. The rule lives in
`bale.py` as `markdown_link`. Only the digest builds Markdown links: the changedetection watcher
sends its pages' addresses as plain text (owner's request, 2026-11-05). The English fallback keeps
the same header, Persian numbering, source line and blank-line spacing as the digest, with the
headline standing in for the missing Persian sentence and the failure line after the stories.

Nothing about the character budget changes: the address is still in the text the API counts, so a
link's markup only ever makes a group close a little sooner.

### The groups

The owner reads the digest in groups of five stories (2026-10-29), so the producer returns one
bulletin per group and each message restarts its numbering at ۱ with the same header — a message is
read on its own, and a number that runs ۶…۱۰ in it would mean nothing.

The split has a second job. Bale's `sendMessage` takes 1 to 4096 characters and refuses the whole
message beyond that, and ten stories with their Google News links come to 4300 to 5100: five digests
between 22 and 29 October 2026 were refused at the API, each recorded as `ok: false` and never seen
in the chat, while every digest that landed was under 4000 characters. The history is the evidence;
the API's own error text is not recorded anywhere, which is why the length was the only clue.

So a group also closes early when the next story would cross `TEXT_CHARS` (4000, a little under the
documented limit), and the remainder becomes the next message. A story that alone crosses the limit
still ships alone and uncut: the link is the owner's only way to it, and a cut link is a dead one.
With this feed it cannot happen — its links run 150 to 650 characters, so one story would need a
title and link of four thousand — and a message it produced would be refused and recorded rather
than a story dropped quietly. Nothing is dropped by the split, only moved.

The seen set is unchanged by the grouping: every story any group carries is remembered, and the
memory is still saved only when every send landed. A group that fails therefore repeats next run —
and the groups that landed repeat with it, which is the existing rule's price, not a new one.

## Failure behaviour

The owner's ruling of 2026-10-17. The second row is a deliberate exception to the project's rule
that every string reaching the owner is Persian.

| what happened | what goes to Bale |
| --- | --- |
| the feed could not be read (two attempts) | one short Persian bulletin saying so, naming the short error code, and stating that this was a failed read and not a quiet day |
| the model failed, or its answer did not parse after three attempts (one-second pauses) | the raw headlines of the newest `CRIER_NEWS_MAX_ITEMS` survivors, in English, each with its source and link, split into the same groups, each message ending with one Persian line saying the rewording did not happen and the call's short error code; the bulletin records that line as a run-log warning |
| the model found nothing worth sending (`0|`) | nothing |
| the feed was read but no story survived | nothing |

A failed read is never announced as "there was no news": *"I cannot tell" stays "I cannot tell"*,
the rule the disk and changedetection watchers follow. Because a quiet run sends nothing at all, the
failed-read bulletin says in words that it is a failed read and not a quiet day; the two states
must never be confusable. The digest runs three times a day, so a broken feed speaks at
most three times a day and needs no throttle of its own — the window the disk watcher has exists because
that watcher runs hourly.

## The seen set

The producer's own memory, in `CRIER_WATCHERS_STATE_PATH` under the name `news` — the store the
disk watcher's latch already uses. It holds the guids of the stories the digest carried, newest
last, capped at `SEEN_LIMIT` (500) so it cannot grow without bound.

It is deliberately not the history: the history records the text the owner read, and this is
bookkeeping about the feed. It is written by `produce`, and `run_once` saves the memory only when
every send landed — so a crash between the two, or one refused group, costs a re-send of the whole
digest next run, the safe direction. The re-send is noisy but never loses a story; the feed's
`when:1d` window means a story dropped from the feed by tomorrow is one the owner is no longer
waiting for. A quiet run carries nothing and writes nothing: the model's "not worth sending" is not
recorded, so a story can still be picked later if it becomes the day's big news.

## Scheduling

Its own timer, the disk watcher's shape: `bale-crier-news.service` — a `Type=oneshot` user
service running `--only news` — and `bale-crier-news.timer`, three times a day (09:07, 15:07
and 21:07, the owner's choice on 2026-10-29) at fixed times with a small `RandomizedDelaySec`. The
times moved seven minutes past the hour on 2026-11-27 so each model call starts after the other
project's :00 news run instead of landing with it; the two-minute spread matches that project's
jitter. The producer sets `own_timer = True`, so the note run leaves it out and the two cannot
race over one seen set.

## Configuration

| variable | meaning |
| --- | --- |
| `CRIER_NEWS_FEED_URL` | the Google News RSS URL (default: the owner's query) |
| `CRIER_NEWS_MAX_ITEMS` | the most stories in one digest (default 10, at least 1) |
| `CRIER_NEWS_BATCH_SIZE` | the most stories in one message (default 5, at least 1) |
| `CRIER_NEWS_BLOCKLIST` | comma-separated filter words; empty means the built-in default |

The digest needs the LLM, so `CRIER_OPEN_AI_API_KEY` must be set. Without a key the producer is not
registered, exactly as the note producer is not,
and the CLI says so in Persian. A *failing* call is the raw-headline case above; a *missing* key is
not, so the digest does not quietly start arriving in English every day.

A model call is allowed `CRIER_OPEN_AI_TIMEOUT` (default 600 seconds, ten minutes, raised from 120
on 2026-11-27) rather than the project's 30-second `http_timeout`. The digest tries a failed call,
or an unparsable answer, three times with a one-second pause between attempts before falling back;
the news unit's `TimeoutStartSec` is sized for three attempts. Measured on 2026-10-17, this
model took **30 to 50 seconds** to answer the digest prompt — with five candidates as well as with
fifty-four, so the latency was the model's own, not the prompt's size. A slow router route can now
take minutes, so the allowance is ten minutes; at the HTTP timeout every call would be cut off and
the digest would arrive in English every day, which is the one outcome the failure rules exist to
avoid.

## Where it sits in the code

```
bale_crier/news/feed.py       the Google News RSS fetch and parse, into Story objects
bale_crier/news/select.py     the hard filter, the seen set, the prompt, the answer's parse, the message text
bale_crier/news/producer.py   NewsProducer
bale_crier/models.py          + Story
deploy/user/bale-crier-news.service + .timer
tests/                        the digest's pytest
```

`run.py` gains the producer's registration and its name; `cli.py` gains it to `--only`'s choices and
to the missing-key warning. Nothing else on the existing path changes.

## Testing

pytest, all offline. A real feed response is saved as a fixture — the 54-item reply actually saved
at `tests/fixtures/news_feed.xml`, captured live on 2026-10-17 — so the parser is tested against
the real shape rather than one invented for the test.
Covered: parsing into stories (title, source, link, guid, published), the title's source suffix and
a URL-shaped source, the word-boundary filter, the seen-set filter and its cap, the candidate cap
and the newest-first order, the feed read's single retry, the prompt, the index-and-sentence
answer's parse including a bad index
and an unparsable line, the `0|` empty selection and the quiet run it produces, the rendered message,
both failure bulletins, the producer's wiring, and the `--only news` CLI path. The live Bale send is
verified by hand once, like every milestone.

## Still open

- The digest shipped once a day at 09:00; on 2026-10-29 the owner made it three times a day, at
  09:00, 15:00 and 21:00. On 2026-11-27 all three moved seven minutes later (09:07, 15:07 and
  21:07) so the AI call starts after the other project's 15-minute news run.
- The query is the owner's to tighten. The default was rewritten on 2026-11-05 for the stricter bar;
  the digests that follow will show whether its words need adding or dropping.
- How strict is strict enough is the owner's call, and only his reading of the digests answers it.
  The bar now lives in the prompt and in nothing else, so it moves without a code change.
- The feed is parsed with the standard library's `ElementTree`, which is not hardened against
  hostile XML. The feed is one known host, so nothing is done about it now; if the URL ever becomes
  free-form, it becomes a real concern.
