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
- **Signature marks.** The first page of each 16-page sheet carries a printer's
  signature line at its foot (`Allgem. deutsche Biographie. VIII. 14`), and the
  third page a short mark (`6*`). Wikisource leaves both out; they are
  transcribed as the page's `footer`. In the current set: pages 83, 209, 481
  and 531.
- **Corrections.** Where the Wikisource text differs from the scan, a correction
  with a note is applied on top of the pinned revision. Each must match exactly
  once, or the build fails.

A word hyphenated across two pages is placed whole on the earlier page by
Wikisource. The ground truth needs what each page prints: the fragment with
its hyphen at the end of one page, the rest at the start of the next. Only the
scan shows where this happens, so **checking both page boundaries is part of
proofreading every page.**

| Page | Wikisource | Ground truth (as printed) | Kind | Revision |
|---|---|---|---|---|
| 134 | Das kaiserl. Münz- und Antikencabinet | quentur“. Das kaiserl. Münz- und Antikencabinet | word split across pages | [4748357](https://de.wikisource.org/w/index.php?oldid=4748357) |
| 148 | Duodez, in allen möglichen | Duodez, in allen mög- | word split across pages | [4743667](https://de.wikisource.org/w/index.php?oldid=4743667) |
| 151 | (Antwerpen, Dortrecht, | (Antwerpen, Dort- | word split across pages | [4433910](https://de.wikisource.org/w/index.php?oldid=4433910) |
| 170 | spanisch etc. übersetzt. | ländisch, spanisch etc. übersetzt. | word split across pages | [4746109](https://de.wikisource.org/w/index.php?oldid=4746109) |
| 173 | publicirte er „Darstellung | publicirte er „Darstel- | word split across pages | [4489595](https://de.wikisource.org/w/index.php?oldid=4489595) |
| 209 | zu dessen Erlaß F. wesentlich mitwirkte. | zu dessen Erlaß F. wesentlich mit- | word split across pages | [4747038](https://de.wikisource.org/w/index.php?oldid=4747038) |
| 372 | die Gattin Potiphar’s, | die Gattin Poti- | word split across pages | [4704248](https://de.wikisource.org/w/index.php?oldid=4704248) |
| 418 | ohne jedoch zu einer Vermittelung | tabilitätslehre, ohne jedoch zu einer Vermittelung | word split across pages | [4750365](https://de.wikisource.org/w/index.php?oldid=4750365) |
| 453 | zur Erholung, wie zur Erbauung | dung, zur Erholung, wie zur Erbauung | word split across pages | [4759862](https://de.wikisource.org/w/index.php?oldid=4759862) |
| 481 | auf pommersche Geschichte | selben auf pommersche Geschichte | word split across pages | [4757274](https://de.wikisource.org/w/index.php?oldid=4757274) |
| 502 | Fundgrube deutscher Gelehrsamkeit | schöpfliche Fundgrube deutscher Gelehrsamkeit | word split across pages | [4746167](https://de.wikisource.org/w/index.php?oldid=4746167) |
| 507 | deutschen Sprache, mathematischen | deutschen Sprache, mathe- | word split across pages | [4749124](https://de.wikisource.org/w/index.php?oldid=4749124) |
| 528 | durchzog G. daß Rhöngebirge | durchzog G. das Rhöngebirge | transcription error | [4762011](https://de.wikisource.org/w/index.php?oldid=4762011) |
| 531 | sei dem apostolischen Glauben | fassung sei dem apostolischen Glauben | word split across pages | [4746272](https://de.wikisource.org/w/index.php?oldid=4746272) |
| 566 | auffaßt und ihm echt künstlerisch | selbe auffaßt und ihm echt künstlerisch | word split across pages | [4743565](https://de.wikisource.org/w/index.php?oldid=4743565) |
| 600 | Das Ansinnen auf Kriegshülfe | Das Ansinnen auf Kriegs- | word split across pages | [4743406](https://de.wikisource.org/w/index.php?oldid=4743406) |
| 671 | geschaffenen Würde | schaffenen Würde | word split across pages | [4711530](https://de.wikisource.org/w/index.php?oldid=4711530) |
| 718 | unbekannter erster Druck); | unbekannter erster Druck); J. | word split across pages | [4757846](https://de.wikisource.org/w/index.php?oldid=4757846) |

## Review status

| Pages | Text checked against the scan | Fields |
|---|---|---|
| 528 | Yes, in full (one correction) | Rules' drafts kept by the owner; completed by Claude, 2026-12-02 |
| The other 39 | Page number, header, footer and both page boundaries | Rules' drafts kept by the owner; completed by Claude, 2026-12-02 |

The owner marked all 40 pages reviewed on 2026-12-01 and 2026-12-02 and kept
every record the rules drafted: 28 records. At the owner's instruction, Claude
(Opus 5.5, an AI coding assistant) then completed the field ground truth from
the ground-truth text, following docs/ANNOTATION_GUIDE.md, in two passes on
2026-12-02:

1. the subjects of 14 biographies the rules missed (16 records, pages 53, 83,
   140, 148, 213, 372, 405, 416, 418, 453, 551, 600, 671, 718);
2. every other person with a stated birth or death, and every stated field of
   the persons already recorded: 20 more persons and 16 filled fields on 23
   pages, from a list of every birth and death phrase on each page.

The field ground truth now has 64 records, 36 of them written by Claude. Each
changed file's `notes` says so. None of the additions has been checked against
the scans by a person. The second pass came after Claude Sonnet 5.5's output
had been compared with the ground truth, and both are Claude models, so the
README treats Claude's field scores as an upper bound.

Readings where the text left room, and what was chosen:

| Page | Record | Choice |
|---|---|---|
| 53 | Karl Alexander von Würtemberg | Included: mentioned in passing, "gest. 1737" |
| 64 | Caspar David F. | No death place: "gestorben, als Professor an der Kunstakademie zu Dresden" names his post, not where he died |
| 134 | Friedrich Theodor F. | Death from "ertränkte er sich am 16. Octbr. 1836"; no place, "in der Aare" is a river |
| 148 | Christoph F. | Birth place `Neuburg` from "zu Neuburg bei Oetting in Baiern"; qualifiers dropped |
| 173, 253 | Wilh. F., Joh. Dominicus F. | "geb. 1802 (?)", "1781 (?)": the year as printed, not marked approximate |
| 191 | Georg F. | "um 1610" recorded as `~1610` |
| 213 | Carl Joseph Maximilian Freiherr von F. und K. | Birth place `Schlesien`: the text gives only the region |
| 372 | Balthasar G. | Death place `Alsfeld`, from "Er starb hier", after his post at Alsfeld |
| 372 | Theodebald von Auster | Name without the title "König" |
| 405 | Polychromius G. | Death left empty: "† nach 1822" is not a date |
| 457 | G. | "Geboren am 10. (oder 11.?) November 1547": the first reading, `1547-11-10` |
| 140, 457, 557, 573, 671 | G., F. | Persons named on the page only by an initial (the end of an article begun on the page before, or a subject called "G.") are included with that name |
| 551, 566, 718, 191 | | "ebendaselbst", "daselbst", "woselbst" resolved to the place named just before |

Not added: people without a name on the page ("Da starb dieser", page 140;
"der Herzog … seinen Tod fand", page 53; "Der Sohn starb im ersten
Lebensjahre", page 405); dates that belong to another event in the sentence
("nach dem Tode seines Abtes Herman zur Geist am 29. März 1651 die Würde des
Abts erlangte", page 191; "1705 nach Hennig's Tode", page 481); and terms of
office ("David Georg von G. (1726–29)", page 731).

The data set has 40 pages. The rules that pre-fill the field drafts were written
from the first 5 pages (209, 298, 528, 538, 566) and not tuned on the other 35,
so those 35 measure how the rules carry over to unseen pages. On the 35 they
find 20 records; the review hints list every other birth or death phrase.

Field annotation follows [docs/ANNOTATION_GUIDE.md](docs/ANNOTATION_GUIDE.md).
Drafts are in `data/gold/fields/`; a page's records are used in the evaluation
only once its file says `"reviewed": true`.
