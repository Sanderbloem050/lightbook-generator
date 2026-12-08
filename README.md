# Lightbook

Genereert een complete **Lightbook-PDF** + **grandMA3 patch-XML** uit een
WYSIWYG-export (CSV/XLS) of een MVR-bestand. Eén commando of drag-and-drop in de
browser: van ruwe fixture-data naar voorblad, samenvatting, patch list en
power/circuit-schema — met je CAD-plots achteraan meegevoegd.

![Systeem-samenvatting en patch list uit de meegeleverde demoplot](docs/lightbook-paginas.png)

## Wat het maakt

De PDF bevat:

1. **Voorblad** — project, versie, auteur, datum, fixture- en wattage-totaal,
   plus optioneel je eigen **logo's**.
2. **Systeem-samenvatting** — fixture-totalen per type, universe-allocatie
   (adresbereik per universe) en de **fase-balans** L1/L2/L3.
3. **Patch List** — `ID FIX · ID CHAN · Manufacturer · Type · Mode · Patch ·
   Ch · W · Positie · Circuit`, gesorteerd op patch.
4. **Power / Circuit-schema** — fase-balans (belasting en stroom per fase, met
   CEE-advies) en, als je circuits toewijst, een schema per verdeler met fase,
   spanning, stroom per fixture en subtotalen.
5. **Rack-schema's** — als fixtures aan een verdeler hangen (Circuit name +
   Circuit #): per verdeler een schema met kanaal, fase, fixtures, belasting,
   stroom en een overbelasting-vlag per kanaal (zoals de Patchbook-rack-sheets).
6. **CAD-plots** — meegeleverde plot-PDF's worden achteraan geplakt.

En met `--ma3` tegelijk een **grandMA3 patch-XML** (FID, naam, DMX-adres,
footprint, wattage, layer — per fixturetype gegroepeerd).

## Bronformaten

| Formaat | Reader | Wat eruit komt |
|---|---|---|
| `.csv` / `.tsv` | ingebouwd | Alle WYSIWYG-kolommen, scheidingsteken wordt geraden |
| `.xls` | xlrd | Oud BIFF WYSIWYG 'All Data (Sortable)' |
| `.xlsx` | openpyxl | Nieuwe Excel-export |
| `.mvr` | ingebouwd | GDTF/MVR: patch, positie (Layer), fabrikant uit GDTF-spec |

Een MVR bevat geen wattage; geef die dan mee met `--power` (zie hieronder).

## Installeren

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Dependencies (reportlab, pypdf, xlrd, openpyxl, flask) komen mee met de install.
Daarna start `Start Lightbook Web.bat` de web-UI, of gebruik de CLI hieronder.

## Even proberen

Meegeleverd als demoplot: 44 verzonnen fixtures op een podium van 12 x 8 m,
14,1 kW over vier verdelers en drie universes. Dezelfde plot in drie formaten —
`sample_demo.csv` (met wattage en circuits), `sample_demo.xlsx` (identiek, als
Excel-export) en `sample_demo.mvr` (zonder wattage, zoals een echte MVR).

```bash
lightbook inspect sample_demo.csv
lightbook generate sample_demo.csv -o Demo.pdf --project "Mainstage 2026" --ma3

# MVR heeft geen wattage: haal dat uit de CSV
lightbook generate sample_demo.mvr --power sample_demo.csv -o Demo.pdf --ma3
```

## CLI

```bash
# Volledige Lightbook uit een WYSIWYG-export, met logo, grandMA3-XML en CAD-plots
lightbook generate wyg_database_export.csv plots.pdf -o Lightbook.pdf \
    --project "Mainstage 2026" -V v2 --author "S. Bloem" --logo logo.png --ma3

# Rechtstreeks uit een MVR, met wattage/circuit/fase uit een aparte CSV
lightbook generate show.mvr --power power_export.csv --ma3 -o Show.pdf

# Alleen even kijken wat erin zit (geen PDF)
lightbook inspect show.mvr
```

### Circuits handmatig toewijzen (fase-balans + circuit-schema)

De fasen worden automatisch gebalanceerd. Wil je een echt schema per verdeler,
wijs dan circuits toe via een invulsjabloon:

```bash
lightbook circuits show.mvr -o circuits.csv   # sjabloon met FID/Type/Patch
# vul de kolommen 'Circuit' (bv. Verdeler A/1) en 'Phase' (1/2/3, optioneel) in
lightbook generate show.mvr --power circuits.csv --ma3
```

Een toegewezen circuit blijft als geheel op één fase; een vaste `Phase` wordt
gerespecteerd, de rest wordt greedy over L1/L2/L3 verdeeld. Spanning komt uit de
WYG-kolom `Circuit Type` (230/208/120V) en bepaalt de stroom per fixture.
`--logo` mag je meerdere keren meegeven.

### Rack-schema's (stroomverdelers)

Vul in de WYG-data (of het sjabloon) per fixture **Circuit** = verdelernaam
(bv. `12ch distro 63A`, `LSC 24x 13A`) en **Output** = uitgang/kanaal (bv. `1.1`,
`A3.2`). De tool herkent het verdelertype uit de ingebouwde catalogus
(`lightbook/distros.py`) en berekent per kanaal de fase (roterend of geblokt),
de belasting en overbelasting t.o.v. de ampèregrens van dat kanaal.

Standaardcatalogus: 12ch distro 63A (16A), LSC 24×13A (13A), SRS 32A (10A),
32A RST (10A), 24ch dimmer / 12ch dim pack (10A, geblokt), 12ch dimmer. Eigen
verdelers voeg je toe met een JSON-bestand:

```bash
lightbook generate patch.csv --distros mijn_verdelers.json --ma3
```

JSON-vorm: `[{"key":"Mijn distro","channels":12,"amp":16,"phase_mode":"rotating",
"voltage":230,"multi":6,"schuko":6,"aliases":["mijndistro"]}]`
(`phase_mode`: `rotating` of `blocked`).

Zonder `-o` schrijft de tool `<bron>_Lightbook.pdf` naast de bron. Met `--ma3`
komt er een `<naam>.ma3.xml` bij. De PDF is standaard **A3 liggend** (meer ruimte);
met `--pagesize a4` krijg je A4. De brede tabellen schalen mee met het formaat.

## Web-UI (drag-and-drop)

```bash
lightbook web            # http://127.0.0.1:8770
```

![De web-UI: bronbestand, extra's en projectgegevens](docs/web-ui.jpg)

Sleep je databestand erin, optioneel een power-bron en CAD-plot-PDF's, vul
projectgegevens in, klik **Analyseren** voor een live samenvatting of
**Lightbook genereren** voor de download (PDF, of een zip met PDF + MA3-XML).

Snelstart op Windows: `Start Lightbook Web.bat`.

## Structuur

| Map/bestand | Wat |
|---|---|
| `lightbook/model.py` | Datamodel + afgeleide overzichten (types, universes, power) |
| `lightbook/normalize.py` | Watt-, patch- en GDTF-parsing |
| `lightbook/parsers/` | CSV-, XLS- en MVR-parsers → gedeeld `Fixture`-model |
| `lightbook/merge.py` | Power-bron mergen op een MVR (match op FID / patch) |
| `lightbook/pdfbuild.py` | ReportLab-opmaak + plot-merge via pypdf |
| `lightbook/ma3.py` | grandMA3 patch-XML export |
| `lightbook/cli.py` | `generate` · `inspect` · `web` |
| `lightbook/web/` | Flask-app + drag-and-drop UI |
| `tests/` | Pytest tegen de sample-data |

## Testen

```bash
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

## grandMA3-import — let op

De `.ma3.xml` is een **patch-startpunt**: het zet FID's, namen en DMX-adressen
klaar, gegroepeerd per type. grandMA3 koppelt fixtures aan GDTF-fixturetypes;
wijs bij import de juiste GDTF toe waar dat nog niet automatisch matcht. Adressen
en FID's staan dan al goed.

## Licentie

MIT — zie [LICENSE](LICENSE).
