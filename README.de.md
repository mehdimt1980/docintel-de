# docintel-de

*English: [README.md](README.md)*

Gescannte deutschsprachige historische Seiten in saubere, strukturierte
Datensätze (Personen, Daten, Orte) überführen und dabei klassische OCR mit einem
multimodalen Modell vergleichen – auf denselben Seiten, mit einer jederzeit
wiederholbaren Auswertung.

> Stand: 40 Seiten, beide Pfade ausgeführt und ausgewertet: Tesseract, ein
> lokales Vision-Modell und Claude Sonnet 5.5 über die API. Mehr als die Hälfte
> der Feld-Referenzdaten hat ein KI-Assistent (ein Claude-Modell) aus dem Text
> erstellt; sie sind noch nicht am Scan geprüft. Vor dem Lesen der Claude-Feldwerte
> bitte die Fehleranalyse beachten.

## Problem

Archive, Bibliotheken und Register besitzen Millionen gedruckter Seiten, deren
Fakten (wer wann und wo geboren wurde, wer wo starb) in Bildern stecken. Sie
herauszuholen braucht zwei Schritte: die Seite lesen (OCR) und aus dem Text
strukturierte Datensätze gewinnen. Klassische OCR ist schnell und billig, hat aber
Mühe mit historischen Schriften wie der Fraktur, und ihre Fehler gehen direkt in
die Extraktion ein. Ein multimodales Modell liest das Bild und liefert die
Datensätze in einem Schritt, ist aber langsamer, schwerer zu prüfen und kann Text
erzeugen, der nicht auf der Seite steht.

Dieses Projekt misst diesen Zielkonflikt an einer konkreten Quelle, und jede Zahl
lässt sich aus den eingecheckten Ergebnissen neu berechnen: wie genau der Text
ist (Zeichenfehlerrate, CER), wie genau die Datensätze sind (Precision, Recall
und F1 je Feld) und was jede Seite an Zeit und Geld kostet. Pfad A und das lokale
Vision-Modell laufen auf einem Laptop, wie es Archive und Kliniken mit sensiblen
Beständen meist brauchen; ein gehostetes Modell (Claude Sonnet 5.5) zeigt, was
die bezahlte Alternative bringt.

## Daten

Seiten aus Band 8 (1878) der *Allgemeinen Deutschen Biographie*, in Fraktur
gesetzt. Die Scans sind gemeinfrei und liegen auf Wikimedia Commons; der
Referenztext ist die korrekturgelesene Transkription der deutschen Wikisource
(CC BY-SA 4.0), festgelegt auf genaue Versionen. Die Seiten sind mit festem
Seed aus denen gezogen, auf denen eine Biographie beginnt. Quellen, Lizenzen,
Auswahlregeln und jede Korrektur am Quelltext stehen in [DATA.md](DATA.md)
(englisch).

```bash
uv run docintel data select --count 5   # gezogene Seiten in data/manifest.yaml aufnehmen
uv run docintel data fetch              # ihre Bilder nach data/raw/ laden
uv run docintel data gold               # Referenztext nach data/gold/text/ erzeugen
```

Die Seitenbilder werden heruntergeladen, gegen gespeicherte Prüfsummen geprüft
und nie eingecheckt.

Die Feld-Referenzdaten werden in einer lokalen Seite geprüft, die jeden Scan
neben den Entwurfsdatensätzen, den Prüfhinweisen und dem Referenztext zeigt:

```bash
uv run docintel review    # http://127.0.0.1:8765, nur lokal erreichbar
```

Beim Speichern werden Namen und Daten mit denselben Modellen geprüft, die auch
die Auswertung nutzt; „Mark reviewed“ hält das Datum der Prüfung fest. Nur
geprüfte Seiten gehen in die Wertung ein.

## Architektur

```mermaid
flowchart LR
  M[manifest.yaml] --> F[Laden + Prüfsummen] --> P[Seite: Bild + Referenztext + Referenzfelder]
  P --> A1[Pfad A: OCR<br/>Tesseract / Kraken] --> A2[Feldextraktion<br/>Regeln, optional LLM]
  P --> B[Pfad B: multimodales Modell<br/>Bild zu Text + Feldern<br/>lokal Ollama / Claude-API]
  A2 --> R[PageResult]
  B --> R
  R --> E[Auswertung: CER, Feld-P/R/F1,<br/>Kosten/Seite, Latenz p50/p95]
  E --> T[results/results.md]
```

Beide Pfade erfüllen eine gemeinsame Schnittstelle,
`Extractor.run(page) -> PageResult` (siehe `src/docintel/extractors/base.py`).

## Ergebnisse

40 Seiten. Lokale Läufe auf einer Laptop-CPU (Intel i7-1165G7, ohne GPU); Claude
über die Anthropic-API, Sonnet 5.5 mit niedrigem Aufwand („effort: low“),
1,13 $ für alle 40 Seiten. Die vollständigen Tabellen mit CER je Seite und F1 je
Feld stehen in [results/results.md](results/results.md).

**Text**

| Extraktor | CER roh | CER normalisiert | Median je Seite | Zeit je Seite (p50) | Kosten je Seite |
|---|---:|---:|---:|---:|---:|
| Claude Sonnet 5.5, API, 1920 px | 2,3 % | 1,7 % | 0,3 % | 15 s | 0,028 $ |
| `qwen3.5:4b`, lokales Vision-Modell, 1600 px | 4,2 % | 4,0 % | 1,7 % | 415 s | lokal |
| Tesseract 5.5, Modell `frk` | 8,1 % | 5,3 % | 5,2 % | 5,4 s | lokal |
| Tesseract 5.5, Schriftmodell `Fraktur` | 8,7 % | 5,7 % | 5,8 % | 5,9 s | lokal |
| Tesseract 5.5, `deu` (modernes Deutsch) | 12,0 % | 11,6 % | 11,6 % | 4,5 s | lokal |

*Normalisiert* ist die maßgebliche Zahl; sie wendet die Transkriptionsregeln des
Referenztexts an (langes s als s, Silbentrennung am Zeilenende zusammengeführt,
eine einheitliche Form des langen Strichs), siehe [DATA.md](DATA.md). Die CER
wird über das ganze Korpus berechnet, daher fällt eine Seite mit verlorenem Text
stark ins Gewicht. Beide Vision-Modelle verlieren auf einzelnen Seiten
stillschweigend Text (siehe Fehleranalyse): ohne die eine betroffene Seite liegt
Claudes CER bei 0,4 %, und das lokale Modell schlägt `frk` auf 38 von 40 Seiten.

**Felder**

| Extraktor | Precision | Recall | F1 | F1, unscharfe Namen und Orte |
|---|---:|---:|---:|---:|
| Claude Sonnet 5.5 | 0,97 | 0,93 | 0,95 | 0,96 |
| `qwen3.5:4b` | 0,40 | 0,43 | 0,42 | 0,43 |
| `frk` + Regeln | 0,76 | 0,14 | 0,24 | 0,28 |
| `Fraktur` + Regeln | 0,74 | 0,08 | 0,14 | 0,16 |
| `deu` + Regeln | 0,32 | 0,04 | 0,07 | 0,08 |

Mikro-Mittel über Name, Geburtsdatum und -ort, Sterbedatum und -ort; Daten müssen
exakt übereinstimmen. Die Referenzdaten enthalten 64 Personen mit Geburt oder Tod:
28 von den Regeln entworfen und vom Projektinhaber in der Prüfung beibehalten,
36 auf seinen Wunsch von einem KI-Assistenten aus dem Text ergänzt, der auch 16
fehlende Felder der 28 nachtrug (siehe Fehleranalyse). Die Regeln sind präzise,
finden aber wenige Personen; das lokale Modell findet weniger als die Hälfte und
benennt und datiert sie ungenau; Claude findet fast alle, mit fast allen Feldern
richtig. Lokale Kosten sind Rechenzeit; `docintel eval --compute-usd-per-hour
SATZ` rechnet sie in Geld um.

```bash
uv run docintel run tesseract --lang frk   # Pfad A: OCR, dann Regeln (Sekunden)
uv run docintel run vlm                    # Pfad B, lokal (Minuten je Seite auf der CPU)
uv run --env-file .env docintel run claude # Pfad B, API (kostenpflichtig; ANTHROPIC_API_KEY in .env)
uv run docintel eval                       # schreibt results/results.md
```

Die Ergebnisse je Seite sind unter `results/runs/` eingecheckt, und eine Seite
mit gespeichertem Ergebnis wird nicht erneut verarbeitet. `docintel eval`
reproduziert die Tabellen daher ohne installiertes Tesseract oder Modell.

## Entscheidungen und Abwägungen

**Pfad B nutzt zuerst ein lokales offenes Modell und danach eine bezahlte API.**
`qwen3.5:4b` (Apache-2.0, 4-Bit-quantisiert) läuft über
[Ollama](https://ollama.com) auf einer Laptop-CPU (Intel i7-1165G7, 14 GiB RAM,
ohne GPU). Nichts verlässt den Rechner, und es fallen keine Kosten je Seite an –
die Lage, in der Archive und Kliniken meist arbeiten. Der Preis ist die
Geschwindigkeit: etwa 7 Minuten je ADB-Seite bei 1600 px, rund 80-mal langsamer
als Tesseract; die Bildgröße (`max_side_px`) ist der wichtigste Regler zwischen
Tempo und Genauigkeit. Claude Sonnet 5.5 über die Anthropic-API kam mit
Zustimmung des Projektinhabers als bezahlter Vergleich hinzu: gleicher Prompt und
gleiches JSON-Schema, 15 Sekunden und etwa 3 Cent je Seite, berechnet zum
Listenpreis aus den Tokens jeder Anfrage. Es läuft mit niedrigem Aufwand, da
Transkription wenig Nachdenken braucht, und ohne Ausweichmodell: Eine Ablehnung
oder abgeschnittene Antwort wird als Fehler verbucht, statt von einem anderen
Modell beantwortet zu werden. Die Seitenbilder sind gemeinfrei, ihr Versand an
eine API ist hier also unbedenklich; für geschütztes Material käme nur der
lokale Pfad in Frage.

**Tesseract wird als Programm aufgerufen, mit den Fraktur-Modellen aus Ubuntu**
(`frk`, `Fraktur`) und `deu` als Vergleich, der zeigt, was ein Modell für
moderne Schrift aus Fraktur macht. Kein Python-Wrapper; nötig ist nur das
Programm selbst.

**Eine Anfrage je Seite liefert Text und Datensätze zusammen**, beschränkt durch
ein JSON-Schema (strukturierte Ausgabe in Ollama und in der Anthropic-API), so
dass das Bild nur einmal kodiert wird. Lokal sorgen Temperatur 0 und ein fester
Seed für wiederholbare Läufe; die aktuellen Claude-Modelle nehmen keine
Sampling-Einstellungen an, ein erneuter Claude-Lauf kann also leicht abweichen,
und die Tabelle gibt die gespeicherten Ergebnisse wieder. Daten kommen als
`YYYY[-MM[-DD]]` zurück, mit `~` für „um“/„ca.“; alles andere wird verworfen und
als Warnung protokolliert, statt geraten.

**Die Kosten lokaler Läufe sind Rechenzeit**, ausgewiesen als
`cost_basis = "local compute"`; die Auswertung rechnet die Latenz mit einem
angegebenen Stundensatz in Kosten um, statt lokale Inferenz als kostenlos
darzustellen.

**Der Feldschritt in Pfad A besteht aus Regeln, nicht aus einem LLM.** ADB-Artikel
folgen einem festen Muster („Lemma: Name, … geb. am 14. Juni 1726 zu Langenau,
† …“), daher erfassen wenige Muster die Hauptperson jeder Biographie. Sie sind
nachvollziehbar und kostenlos, und ihre Grenzen sind bekannt: Sie übergehen
Biographien, die auf der Vorseite begannen, sowie Geburten und Tode anderer
Personen. Ein LLM-Feldschritt auf OCR-Text wäre eine mögliche dritte Variante.
Die Muster wurden nur an den ersten 5 Seiten entwickelt und an den übrigen 35
nicht angepasst; diese zeigen also, wie gut sich Regeln auf unbekannte Seiten
übertragen.

**Die Feld-Referenzdaten werden von denselben Regeln vorentworfen, daher zählen
nur geprüfte Seiten.** `docintel data draft-fields` füllt jede Seite vor und
listet jede Geburts- oder Todesangabe auf, die die Regeln nicht verwendet haben.
Ein Entwurf würde Pfad A begünstigen, daher liest die Auswertung die Datensätze
einer Seite erst, wenn sie mit `"reviewed": true` markiert ist. In der Prüfung
blieb jeder Entwurf erhalten; danach hat ein KI-Assistent die Referenzdaten aus
dem Text vervollständigt, und diese Ergänzungen sind noch am Scan zu prüfen.

**Der Referenztext wird durch dokumentierte Korrekturen berichtigt, nie von
Hand bearbeitet.** Der Wikisource-Text ist auf genaue Versionen festgelegt; jede
Änderung (ein Fehler, eine fehlende Kopf- oder Bogensignaturzeile, ein über zwei
Seiten getrenntes Wort) ist ein Suchen-und-Ersetzen mit Begründung, und der Build
schlägt fehl, wenn sie nicht genau einmal passt.

## Fehleranalyse

**Tesseract (`frk`) verwechselt vor allem ähnlich aussehende Fraktur-Buchstaben.**
Auf den ersten 5 Seiten entfallen von rund 1.000 Zeichenänderungen bei 19.100
Referenzzeichen die größten Gruppen auf langes s als f gelesen (75), r als x
(50), „ch“ als „<“ oder „ß“ und „tz“ als „ß“. Flecken am Seitenfuß werden zu
kurzen Zeichenfolgen. Die Fehler verteilen sich gleichmäßig: Jede Seite liegt
zwischen 3,8 % und 6,9 %.

**Die Textfehler des lokalen Vision-Modells sind selten, aber ungleich
verteilt.** Auf den meisten Seiten sind es echte Verlesungen, keine
Formatfragen: „Göschlen“ für „Göschen“, „Oberheffen“ für „Oberhessen“,
„Kupjerberg“ für „Kupferberg“. Zwei Seiten tragen den Großteil seines
Korpusfehlers, und auf beiden fehlt Text, statt falsch gelesen zu sein. Auf
Seite 299 brach es nach 283 Ausgabetokens ab, nach einem Fünftel der Seite
(80 % CER). Auf Seite 457 übersprang es zwei Abschnitte von je einigen Zeilen
(14 % CER). Beides erscheint nicht als Fehler; die Antwort ist gültiges JSON.
Ohne diese zwei Seiten läge seine normalisierte CER bei 1,6 % statt 4,0 %. Für
ein Archiv ist das der wichtigste Fehler: OCR entstellt Text sichtbar, dieses
Modell lässt ihn stillschweigend weg. Ein Längenabgleich mit der Textfläche des
Bildes würde beide Fälle erkennen.

**Die Datensätze des lokalen Modells sind auf eine Weise ungenau, die das Schema
nicht verhindert.** Von 365 gelieferten Datensätzen haben 298 weder Geburt noch
Tod und werden nach den Annotationsregeln verworfen (allein Seite 209 hatte
12 „Personen“). Von den 67 übrigen lassen sich 42 einer der 64 Referenzpersonen
zuordnen. Was schiefgeht:

- **Es benennt Personen auf eigene Art.** „Geiger, Franz Xav.“, „Gebhardi“ oder
  „Frommann“, wo die Seite „Franz Xav. G.“, „Heinrich Brandanus G.“ oder
  „C. F. E. F.“ druckt. Diese liegen unter der Namensähnlichkeit von 0,7, mit der
  Datensätze zugeordnet werden; eine richtige Person zählt dann als ein Fehlen
  und ein Zuviel. 13 seiner 22 Fehlstellen sind Personen, die es mit passenden
  Daten unter anderem Namen gefunden hat. Prompt v2 verlangt den Namen wie
  gedruckt; sein vollständiger Lauf steht noch aus.
- **Es führt eine Person doppelt**, einmal unter dem Nachnamen und einmal unter
  dem vollen Namen (Seiten 551 und 718).
- **Es macht Daten unschärfer.** Wo es und die Referenz für dieselbe Person ein
  Datum angeben, weichen 21 ab: 14 genaue Daten als ungefähr markiert, 4 volle
  Daten auf das Jahr gekürzt, 2 falsch gelesene Ziffern (1833 für 1853, 1689 für
  1669) und ein Jahr aus einem benachbarten Satz (Seite 405).

**Claude Sonnet 5.5 liegt nah an der Referenz, und seine Fehler sind die
schwierige Sorte.** Es transkribiert die meisten Seiten fast fehlerfrei (Median
0,3 % CER) und findet 59 der 64 Referenzpersonen; sein einziges Zuviel ist eine
Person, die die Referenz anders benennt („Theodebald“ für „Theodebald von
Auster“). Was schiefgeht:

- **Es brach auf Seite 148 auf halber Höhe ab**, an einem Satzende, und meldete
  ein normales Ende (52 % CER auf dieser Seite). Wie beim lokalen Modell bleibt
  der Verlust unbemerkt.
- **Es übersieht Personen, deren Artikel auf der Vorseite begann** und die auf
  dieser Seite nur mit einer Initiale genannt sind („G. starb am 22. März 1868
  zu Königsberg“, Seite 557), sowie Personen, die nur nebenbei erwähnt werden
  („Nach dessen Tode im J. 1227“, Seite 298).
- **Es ergänzt, was die Seite nur andeutet**: Dresden als Sterbeort Caspar David
  Friedrichs, wo die Seite sagt, er starb „als Professor an der Kunstakademie zu
  Dresden“ (Seite 64), und den Fluss Aare als Sterbeort (Seite 134).
- **Es modernisiert gelegentlich**: „Würtemberg“ als „Württemberg“ (Seite 53),
  und „Altenfähren“ als „Altensähren“ gelesen (Seite 298), ein f für ein langes s
  gehalten.

**Die meisten der ersten „Falschtreffer“ von Claude waren Fakten, die in der
Referenz fehlten.** Gegen die Regelentwürfe samt den nachgetragenen Hauptpersonen
erreichte Claude eine Precision von 0,69: Seine 17 zusätzlichen Personen und die
meisten Feldabweichungen standen auf der Seite, etwa Tode, die die Regeln
übersehen hatten („† am. 1. Dec. 1729“, Seite 481), Geburten („geb. in
Heilbronn am 8. Nov. 1755“, Seite 557) und andere Personen mit Datum („Johann
Daniel G.“, das eigene Beispiel der Annotationsrichtlinie, Seite 528). Eine
Abweichung sah wie erfundene Genauigkeit aus („† 1249“ gegenüber Claudes
`1249-08-09`, Seite 298), bis sich zeigte, dass dieselbe Seite weiter unten „am
9. August 1249“ sagt. Die Vervollständigung der Referenz hob Claudes Precision
auf 0,97 und die des lokalen Modells auf 0,40 und senkte den Recall der Regeln,
da die Regeln die ursprüngliche Referenz entworfen hatten.

**Die Feldfehler in Pfad A liegen teils an den Regeln, teils an der OCR.** Auf
dem sauberen Text finden die Regeln 28 der 64 Personen: Ihnen entgehen
gängige Wortstellungen wie Ort vor Datum („geb. zu Mergentheim im J. 1491“,
Seite 83), das Verb am Ende („am 25. April 1550 geboren“, Seite 372) oder eine
Überschrift ohne Doppelpunkt („Georg der Reiche, … geb. in Landshut am 15. Aug.
1455“, Seite 600). Auf der `frk`-Ausgabe finden sie 13, alle einer Referenzperson
zuzuordnen; der Rest geht verloren, weil eine Überschrift oder ein „geb.“ falsch
gelesen wurde. Mit dem Modell `Fraktur` bleiben nur 7, mit `deu` 7 von 10.

**Die Feld-Referenz ist überwiegend ungeprüft und teilweise von der
Modellfamilie eines der bewerteten Systeme geschrieben.** Die 28 von den Regeln
entworfenen Datensätze hat der Projektinhaber in der Prüfung beibehalten. Die
übrigen 36 Datensätze und 16 fehlende Felder der 28 hat auf seinen Wunsch ein
KI-Assistent, Claude Opus 5.5, ergänzt, in zwei Durchgängen am 02.12.2026:
zuerst die Hauptpersonen von 14 Biographien, die die Regeln übersehen hatten,
dann jede weitere Person und jedes Feld, das der Text angibt. Beide Durchgänge
gingen vom Referenztext und der
[Annotationsrichtlinie](docs/ANNOTATION_GUIDE.md) (englisch) aus, mit einer Liste
aller Geburts- und Todesangaben je Seite, nicht von Claude Sonnets Datensätzen.
Der zweite Durchgang fand aber statt, nachdem Claude Sonnets Ergebnisse bereits
untersucht waren, und beide sind Claude-Modelle. Gemeinsame Lesegewohnheiten
oder das Wissen, wo Sonnet abwich, könnten die Claude-Zeile begünstigen. Die
Stellen, an denen der Text Spielraum ließ, sind in [DATA.md](DATA.md)
aufgeführt; mehrere Entscheidungen gehen gegen Sonnets Lesart (Seiten 64, 134
und 213). Eine Prüfung der 64 Datensätze am Scan durch einen Menschen würde das
klären; bis dahin ist Claudes 0,95 als Obergrenze zu lesen und seine 0,80 gegen
die frühere, unvollständige Referenz als Untergrenze.

**Auch der Referenztext musste korrigiert werden.** Der Abgleich der Ausgaben mit
ihm fand einen Transkriptionsfehler in Wikisource, eine Bogensignaturzeile, die
Wikisource weglässt, und über zwei Seiten getrennte Wörter, die Wikisource auf
eine Seite setzt. Jede Korrektur ist mit Begründung im Manifest festgehalten und
in [DATA.md](DATA.md) aufgeführt.

## Entwicklung

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

## Lizenz

Code: MIT (siehe [LICENSE](LICENSE)). Der Referenztext unter `data/gold/` steht
unter CC BY-SA 4.0 und stammt aus Wikisource; siehe [DATA.md](DATA.md).
