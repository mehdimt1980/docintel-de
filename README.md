# docintel-de

Turn scanned German-language historical pages into clean structured records
(persons, dates, places), and compare classic OCR against a multimodal model
on the same pages with one re-runnable evaluation.

> Status: 40 pages, both paths run and evaluated. 16 of the 44 field
> ground-truth records were added by an AI assistant from the text and have not
> been checked against the scan by a person (see the failure analysis).

## Problem

Archives, libraries and registries hold millions of printed pages whose facts
(who was born where and when, who died where) are locked in images. Getting them
out takes two steps: reading the page (OCR) and pulling structured records out
of the text. Classic OCR is fast and cheap but struggles with historical type
such as Fraktur, and its errors pass straight into the extraction step. A
multimodal model reads the image and returns the records in one pass, but it is
slower, harder to audit, and can produce text that is not on the page.

This project measures that trade-off on one concrete source, with every number
re-computable from committed outputs: how accurate the text is (character error
rate), how accurate the records are (precision, recall and F1 per field), and
what each page costs in time. Everything runs locally, which is the setting
archives and hospitals with sensitive material usually need.

## Data

Pages from volume 8 (1878) of the *Allgemeine Deutsche Biographie*, set in
Fraktur. The scans are public domain, on Wikimedia Commons; the ground-truth
text is the proofread German Wikisource transcription (CC BY-SA 4.0), pinned to
exact revisions. Pages are sampled with a fixed seed from those where a
biography begins. Sources, licences, selection rules and every correction to the
source text are in [DATA.md](DATA.md).

```bash
uv run docintel data select --count 5   # add sampled pages to data/manifest.yaml
uv run docintel data fetch              # download their images into data/raw/
uv run docintel data gold               # build ground-truth text into data/gold/text/
```

Page images are downloaded, checked against recorded checksums, and never
committed.

Field ground truth is reviewed in a local page that shows each scan beside its
draft records, the review hints and the ground-truth text:

```bash
uv run docintel review    # http://127.0.0.1:8765, localhost only
```

Saving checks names and dates with the same models the evaluation uses, and
"Mark reviewed" records the date. Only reviewed pages are scored.

## Architecture

```mermaid
flowchart LR
  M[manifest.yaml] --> F[fetch + verify checksums] --> P[Page: image + GT text + GT fields]
  P --> A1[Path A: OCR<br/>Tesseract / Kraken] --> A2[Field extraction<br/>rules, optional LLM]
  P --> B[Path B: multimodal model<br/>image to text + fields]
  A2 --> R[PageResult]
  B --> R
  R --> E[Eval: CER, field P/R/F1,<br/>cost/page, latency p50/p95]
  E --> T[results/results.md]
```

Both paths implement one interface, `Extractor.run(page) -> PageResult`
(see `src/docintel/extractors/base.py`).

## Results

40 pages, all runs on the same laptop CPU (Intel i7-1165G7, no GPU). The full
tables, with per-page CER and per-field F1, are in
[results/results.md](results/results.md).

**Text**

| Extractor | CER raw | CER normalized | Median page | Time per page (p50) |
|---|---:|---:|---:|---:|
| Tesseract 5.5, `frk` model | 8.1% | 5.3% | 5.2% | 5.4 s |
| Tesseract 5.5, `Fraktur` script model | 8.7% | 5.7% | 5.8% | 5.9 s |
| Tesseract 5.5, `deu` (modern German) | 12.0% | 11.6% | 11.6% | 4.5 s |
| `qwen3.5:4b`, local vision model, 1600 px | 4.2% | 4.0% | 1.7% | 415 s |

*Normalized* is the primary figure; it applies the ground truth's transcription
conventions (long s as s, joined line-end hyphenation, one kind of long dash), see
[DATA.md](DATA.md). CER is corpus-level, so two vision-model pages that lost
text (see the failure analysis) weigh heavily: it beats `frk` on 38 of 40 pages,
and its median page error is a third of Tesseract's.

**Fields**

| Extractor | Precision | Recall | F1 | F1, fuzzy names and places |
|---|---:|---:|---:|---:|
| `qwen3.5:4b` | 0.31 | 0.49 | 0.38 | 0.39 |
| `frk` + rules | 0.76 | 0.21 | 0.33 | 0.38 |
| `Fraktur` + rules | 0.74 | 0.11 | 0.19 | 0.23 |
| `deu` + rules | 0.32 | 0.06 | 0.10 | 0.11 |

Micro-averaged over name, birth date and place, death date and place; dates must
match exactly. The ground truth has 44 persons with a birth or death. 28 are the
rules' drafts on the clean text, kept in review; 16, on 14 pages where the rules
missed the subject of a biography, were added from the text by an AI assistant at
the owner's request and are not yet checked against the scan (see the failure
analysis). The two paths fail in opposite directions: the rules are precise but
find few people, and the vision model finds most people but names and dates them
loosely. Cost per page is compute time; `docintel eval --compute-usd-per-hour
RATE` turns it into money.

```bash
uv run docintel run tesseract --lang frk   # path A: OCR, then rules (seconds)
uv run docintel run vlm                    # path B (minutes per page on CPU)
uv run docintel eval                       # writes results/results.md
```

Per-page outputs are committed under `results/runs/`, and a page with a stored
result is not run again, so `docintel eval` reproduces the table without
Tesseract or the model installed.

## Decisions and trade-offs

**Path B runs a local open model, not a paid API.** `qwen3.5:4b` (Apache-2.0,
4-bit quantized) served by [Ollama](https://ollama.com) on a laptop CPU
(Intel i7-1165G7, 14 GiB RAM, no GPU). Nothing leaves the machine and there is no
per-page bill, which is the setting archives and hospitals usually work in. The
price is speed: about 7 minutes per ADB page at 1600 px, roughly 80 times
slower than Tesseract, and the image size cap (`max_side_px`) is the main
speed/accuracy dial.

**Tesseract is called as a command, with the Fraktur models Ubuntu ships**
(`frk`, `Fraktur`), and `deu` as a baseline that shows what a modern-type model
does to Fraktur. No Python wrapper, so the only requirement is the binary.

**One request per page returns text and records together**, constrained by a JSON
schema (Ollama structured outputs), so the image is encoded once. Temperature 0 and
a fixed seed keep runs repeatable. Dates come back as `YYYY[-MM[-DD]]` with `~` for
"um"/"ca."; anything else is dropped and logged as a warning rather than guessed.

**Cost of local runs is compute time**, reported as `cost_basis = "local compute"`;
the evaluation converts latency to cost with a stated rate instead of pretending
local inference is free.

**Path A's field step is rules, not an LLM.** ADB entries follow a house style
("Lemma: Name, … geb. am 14. Juni 1726 zu Langenau, † …"), so a few patterns
cover the subject of each biography. They are transparent and cost nothing, and
their limits are known: they skip biographies continued from the previous page
and other people's births and deaths. An LLM field step on OCR text is a possible
third variant. The patterns were written from the first 5 pages only and are not
tuned on the other 35, which therefore show how rules carry over to unseen pages.

**Field ground truth is drafted by those same rules, so only reviewed pages
count.** `docintel data draft-fields` pre-fills each page and lists every birth or
death phrase the rules did not use. A draft would favour path A, so the
evaluation reads a page's records only once they are marked `"reviewed": true`.
Review kept every draft; the missing subjects on 14 pages were then added by an
AI assistant from the text and are still to be checked against the scan.

**The ground truth is fixed by recorded corrections, never edited by hand.** The
Wikisource text is pinned to exact revisions; each change (an error, a missing
header or signature line, a word split across pages) is a find-and-replace with
a note, and the build fails if it does not match exactly once.

## Failure analysis

**Tesseract (`frk`) mostly confuses Fraktur letters that look alike.** On the
first 5 pages, of roughly 1,000 character edits on 19,100 ground-truth
characters, the largest groups are long s read as f (75), r read as x (50), "ch"
read as "<" or "ß", and "tz" read as "ß". Specks at the foot of a page come out
as short runs of noise. Its errors are spread evenly: every page is between 3.8%
and 6.9%.

**The vision model's text errors are few but not evenly spread.** On most pages
they are real misreadings, not formatting: "Göschlen" for "Göschen",
"Oberheffen" for "Oberhessen", "Kupjerberg" for "Kupferberg". Two pages carry
most of its corpus error, and both lose text rather than misread it. On page 299
it stopped after 283 output tokens, a fifth of the page (80% CER). On page 457 it
skipped two passages of a few lines each (14% CER). Neither shows up as an
error; the response is valid JSON. Without those two pages its normalized CER
is 1.6% instead of 4.0%. This is the failure that matters most for an archive: OCR garbles
text visibly, while this model drops it silently. A length check against the
image's text area would catch both.

**The vision model's records are noisy in ways the schema does not prevent.** Of
365 records it returned, 298 have no birth or death and are dropped by the
annotation rules (page 209 alone had 12 "persons"). Of the 67 left, 32 pair with
one of the 44 ground-truth persons. What goes wrong:

- **It names people its own way.** "Geiger, Franz Xav.", "Gebhardi" or
  "Frommann" where the page prints "Franz Xav. G.", "Heinrich Brandanus G." or
  "C. F. E. F." These fall below the 0.7 name similarity used to pair records,
  so a correct person counts as one miss and one extra. 11 of its 12 misses are
  people it did find, with matching dates, under another name. Asking for the
  name as printed in the prompt, or pairing on dates as well as names, would
  recover most of its recall.
- **It lists one person twice**, under the surname and under the full name
  (pages 551 and 718).
- **It hedges dates.** Where it and the ground truth both give a date for the
  same person, 16 differ: 12 exact dates marked approximate, 2 full dates cut to
  the year, and 2 misread digits (1833 for 1853, 1689 for 1669).

**Path A's field errors are partly the rules, partly OCR.** On the clean text the
rules find 28 of the 44 persons: they miss common word orders such as place
before date ("geb. zu Mergentheim im J. 1491", page 83), the verb last ("am 25.
April 1550 geboren", page 372), or a heading without a colon ("Georg der Reiche,
… geb. in Landshut am 15. Aug. 1455", page 600). On `frk` output they find 13,
all pairing with a ground-truth person; the rest are lost because a heading or a
"geb." was misread. With the `Fraktur` model only 7 survive, and with `deu` 7
of 10.

**The field ground truth is partly unchecked.** The 28 records the rules drafted
were kept in review. On 14 pages (53, 83, 140, 148, 213, 372, 405, 416, 418, 453,
551, 600, 671, 718) the drafts had no record for the subject of the biography, so
16 records were added from the ground-truth text by an AI assistant (Claude),
following [the annotation guide](docs/ANNOTATION_GUIDE.md), at the owner's
request. Each file says so in its notes. These records are not yet checked
against the scan by a person; where the text was open to reading, the choices
are listed in [DATA.md](DATA.md). People mentioned only in passing with a date
("Abt Gozbert († 1001)", page 151) are still missing on some pages, so the vision
model's precision remains somewhat understated.

**The ground truth needed fixing too.** Comparing outputs with it found a
transcription error in Wikisource, a printer's signature line Wikisource leaves
out, and words split across two pages that Wikisource places on one. Each fix is
recorded with a note in the manifest and listed in [DATA.md](DATA.md).

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

## Licence

Code: MIT (see [LICENSE](LICENSE)). Ground-truth text under `data/gold/` is
CC BY-SA 4.0, derived from Wikisource; see [DATA.md](DATA.md).
