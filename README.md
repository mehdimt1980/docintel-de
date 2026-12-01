# docintel-de

Turn scanned German-language historical pages into clean structured records
(persons, dates, places), and compare classic OCR against a multimodal model
on the same pages with one re-runnable evaluation.

> Status: early. The skeleton, schema and metrics are in place; data, extractors
> and results follow. Sections marked *planned* are not written yet.

## Problem

*Planned.*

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

**Preliminary: 5 pages, text only.** Field scores appear once the field ground
truth for a page has been reviewed by a person (see below). Full table, per page: [results/results.md](results/results.md).

| Extractor | CER raw | CER normalized | Time per page |
|---|---:|---:|---:|
| Tesseract 5.5, `frk` model | 8.3% | 5.3% | 4.2 s |
| Tesseract 5.5, `Fraktur` script model | 9.4% | 6.1% | 4.2 s |
| Tesseract 5.5, `deu` (modern German) | 12.8% | 12.6% | 3.1 s |
| `qwen3.5:4b`, local vision model, 1600 px | 1.9% | 1.7% | 404 s |

All runs on the same laptop CPU (Intel i7-1165G7, no GPU). *Normalized* is the
primary figure; it applies the ground truth's transcription conventions (long s
as s, joined line-end hyphenation, one kind of long dash), see [DATA.md](DATA.md).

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
price is speed: about 6.7 minutes per ADB page at 1600 px, roughly 100 times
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
evaluation reads a page's records only after a person has checked them against
the scan and set `"reviewed": true`.

**The ground truth is fixed by recorded corrections, never edited by hand.** The
Wikisource text is pinned to exact revisions; each change (an error, a missing
header or signature line, a word split across pages) is a find-and-replace with
a note, and the build fails if it does not match exactly once.

## Failure analysis

*Preliminary, from the first 5 pages; field errors follow with the field ground
truth.*

**Tesseract (`frk`) mostly confuses Fraktur letters that look alike.** Of roughly
1,000 character edits on 19,100 ground-truth characters, the largest groups are
long s read as f (75), r read as x (50), "ch" read as "<" or "ß", and "tz" read
as "ß". Specks at the foot of a page come out as short runs of noise.

**The local vision model's text errors are real misreadings**, not formatting:
"Göschlen" for "Göschen", for example. It writes modern s even when told to keep
long s, which is why its raw and normalized CER are nearly equal. Its first
record lists are noisy: on page 209 it returned 12 "persons", 11 of them names
with no birth or death, and it marked an exact birth date as approximate.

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
