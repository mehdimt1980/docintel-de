# Annotation guide: person records

This guide defines the field ground truth for the evaluation. Both extraction
paths are scored against it, so it must be written by a person, not by a model.
Rules can pre-fill a draft, but every record counts only after a person has
checked it against the scan.

Status of each rule: **decided** (by the project owner) or **proposed** (to be
confirmed or changed before annotation starts).

## What gets a record

One record per person for whom the page states **a birth or a death**: a date,
a place, or both. A person who is only mentioned gets no record.

*Proposed.* This includes people other than the biography's subject, e.g. the
father in "Sohn des Pfarrers Johann Daniel G. zu Görlitz (gest. am 7. Febr.
1760)".

Only what this page prints counts. A death stated on the next page belongs to
that page's ground truth, not this one.

## Fields

| Field | Content |
|---|---|
| `name` | The person's name |
| `birth_date`, `death_date` | Partial ISO date: `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, with `~` for approximate dates |
| `birth_place`, `death_place` | Place name |
| `evidence` | The text span the record was read from (optional, for failure analysis) |

## Names: as printed (decided)

Record the name as the page prints it, abbreviations included. Do not expand
it from the article heading.

| Page prints | `name` |
|---|---|
| **Geißler:** *Johann Gottfried* G., geb. … | `Johann Gottfried G.` |
| **Geist:** *August (Christian)* G., Landschaftsmaler … | `August (Christian) G.` |
| Sohn des Pfarrers Johann Daniel G. zu Görlitz | `Johann Daniel G.` |

The heading word before the colon ("Geißler:") is not part of the name.
Spelling follows the ground-truth text conventions (ſ as s), see
[DATA.md](../DATA.md).

## Dates (proposed)

| Page prints | Field |
|---|---|
| geb., geboren, * | birth |
| †, gest., starb, verstarb | death |
| getauft (baptised), begraben (buried) | **no field.** These are different events; leave birth or death empty |

- Write what is stated, at the precision stated: "1805" is `1805`, "3. März 1805"
  is `1805-03-03`.
- "um", "ca.", "etwa" make the date approximate: "um 1760" is `~1760`.
- When the page gives Old Style and New Style ("23. März a. St. (2. April n. St.)
  1685"), record New Style.
- Ranges ("1650–52") and floruit dates ("druckte von 1650–52") are not births or
  deaths.

## Places (proposed)

- Record the settlement name as printed, without the preposition: "zu Langenau
  in der Oberlausitz" is `Langenau`.
- Drop regional qualifiers ("in der Oberlausitz", "in Schwaben"). They help a
  reader but are not the place.
- Keep the historical spelling the page uses ("Würtemberg", not "Württemberg").

## Matching rules for scoring (proposed)

- Each field is compared after Unicode and whitespace normalization.
- Dates must match exactly, including precision and the `~` flag.
- Names and places match exactly, and also with a reported fuzzy threshold, so
  near-misses are visible but not silently counted as correct.
- Predicted records are paired with ground-truth records by name before fields
  are compared.
