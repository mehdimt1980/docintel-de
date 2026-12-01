# Data

The data set is a sample of printed pages from one volume of the *Allgemeine
Deutsche Biographie* (ADB), the 19th-century German national biography:

> *Allgemeine Deutsche Biographie*, Achter Band (Friedrich I. von
> Sachsen-Altenburg – Gering). Herausgegeben durch die Historische Commission bei
> der Königl. Akademie der Wissenschaften. Leipzig: Duncker & Humblot, 1878.

(Title, range, publisher and year as printed on the title page, PDF page 7 of
the scan.)

ADB entries are short biographies set in Fraktur, one column per page, and
usually open with the subject's birth and death dates and places. That suits a
comparison of reading the page (character error rate) with extracting
persons, dates and places from it (field scores).

Every page in the set, with its pinned sources, is listed in
[`data/manifest.yaml`](data/manifest.yaml).

## Sources and licences

| What | Source | Licence | In the repository? |
|---|---|---|---|
| Page images | Internet Archive scan `allgemeinedeutsc08lili`, as the PDF [on Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Allgemeine_deutsche_biographie_..._Auf_veranlassung_.._(IA_allgemeinedeutsc08lili).pdf); single pages fetched as 1920 px JPEG renderings | Public domain (Commons tag `PD-US-expired`; the printed work is from 1878) | No. `docintel data fetch` downloads them into `data/raw/` (git-ignored) and checks them against the SHA-256 in the manifest |
| Ground-truth text | Transcriptions on [German Wikisource](https://de.wikisource.org/wiki/Allgemeine_Deutsche_Biographie), one article per biography, every article used marked fully proofread (`fertig`) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), by the Wikisource contributors; each article's revision is pinned in the manifest and viewable at `https://de.wikisource.org/w/index.php?oldid=<revid>` | Yes: `data/gold/text/`, built by `docintel data gold`, and itself CC BY-SA 4.0 |
| Running headers and corrections | Transcribed in this project from the scans (see below) | CC BY-SA 4.0, as part of the ground-truth text | Yes, in the manifest |

The code is MIT-licensed; the files under `data/gold/` are CC BY-SA 4.0
because they are derived from Wikisource.

### Sources considered and not used

- **Bayerische Staatsbibliothek (MDZ) scans of the ADB**, which Wikisource links
  to: their IIIF manifest declares
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The
  non-commercial term is a poor fit for a public portfolio that shows page crops.
- **Deutsches Textarchiv (DTA)**: texts are CC BY-SA 4.0, but its terms of use
  limit page images to scientific and private, non-commercial use and require the
  holding library's agreement for republication.

## How pages are chosen

1. `docintel data select` reads every ADB article of volume 8 from Wikisource
   (565 articles, pages 1–796).
2. A page is **usable** only if its whole text is known: every article on it is
   present, proofread and linked to its neighbours, and none of its text uses
   markup the converter does not handle (footnotes, Greek, formulas, tables).
   765 of 796 pages qualify.
3. The sample is drawn only from usable pages **where at least one biography
   begins** (370 pages), because births and deaths are stated at the start of an
   entry. This is a deliberate bias towards pages with fields to extract. Pages
   that only continue a long biography are under-represented, so the CER figures
   describe this kind of page, not the whole volume.
4. The draw is seeded (`seed: 0`) and prefix-stable: asking for 40 pages keeps
   the first 5.

## How the ground truth is built, and where it differs from Wikisource

Wikisource transcribes running text with these conventions, which the
ground truth inherits:

- long s (ſ) is written as s;
- words hyphenated across lines are joined, and line breaks are not kept;
- dashes are written "–", where the print uses a long dash.

This is why the normalized CER, which maps ſ to s and joins line-end
hyphenation, is the primary text metric.

Changes made in this project, all recorded in the manifest:

- **Running headers.** Wikisource leaves out the header line (page number and
  catchword, e.g. `528 Geißler – Geist.`), but OCR reads it. Each header is
  transcribed by hand from the scan, using the conventions above.
- **Signature lines.** The first page of each 16-page sheet carries a printer's
  signature at its foot (`Allgem. deutsche Biographie. VIII. 14`). Wikisource
  leaves it out too; it is transcribed as the page's `footer`.
- **Corrections.** Where the Wikisource text differs from the scan, a correction
  with a note is applied on top of the pinned revision. Each must match exactly
  once, or the build fails.

A word hyphenated across two pages is placed whole on the earlier page by
Wikisource. The ground truth needs what each page prints: the fragment with
its hyphen at the end of one page, the rest at the start of the next. Only the
scan shows where this happens, so **checking both page boundaries is part of
proofreading every page.**

| Page | Wikisource | Scan | Kind | Revision |
|---|---|---|---|---|
| 209 | … wesentlich mitwirkte. | … wesentlich mit= | word split across pages | [4747038](https://de.wikisource.org/w/index.php?oldid=4747038) |
| 528 | durchzog G. daß Rhöngebirge | durchzog G. das Rhöngebirge | transcription error | [4762011](https://de.wikisource.org/w/index.php?oldid=4762011) |
| 566 | auffaßt und ihm … | selbe auffaßt und ihm … | word split across pages | [4743565](https://de.wikisource.org/w/index.php?oldid=4743565) |

## Review status

| Pages | Text checked against the scan | Fields annotated |
|---|---|---|
| 528 | Yes, in full (one correction) | Drafted by rules, not reviewed |
| 209, 298, 538, 566 | Header, footer and both page boundaries only | Drafted by rules, not reviewed |

Field annotation follows [docs/ANNOTATION_GUIDE.md](docs/ANNOTATION_GUIDE.md).
Drafts are in `data/gold/fields/`; a page's records are used in the evaluation
only once its file says `"reviewed": true`.
