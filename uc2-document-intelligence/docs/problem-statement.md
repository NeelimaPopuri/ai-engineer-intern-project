# Problem statement: Boring log extraction for Terracon

Use Case 2, document intelligence. Written in STAR format for a client executive.

## S - Situation

Terracon is a US geotechnical, environmental and materials engineering firm. It describes having more than 60 years of subsurface exploration data and adding more than 15,000 new projects a year. Its own writing says this historical data "lies hidden in paper reports": scanned PDFs, handwritten field logs and log templates that differ by office and decade.

Terracon's site-intelligence products depend on that data. Stage1 and Compass combine historical borings with public data to predict ground conditions before anyone drills, and in its July 2025 webinar Terracon said access to 60 years of exploration data can allow a reduced field program.

The wider industry has the same gap. In a February 2025 post on r/GeotechnicalEngineer, an apprentice engineer named his most laborious task as extracting borehole log data into Excel (log number, test depths, test results). The replies offered do-it-yourself Python, template parsers that break when the layout changes, and an in-house tool lost when its author changed jobs. A 2025 ISSMGE paper reports that key geotechnical parameters are still predominantly extracted by hand because reports are unstructured and inconsistent.

## T - Task

A Terracon engineer is scoping a new site. About a dozen historical Terracon borings, drilled between 1985 and 2010, sit within a mile of it, but they exist only as scanned PDF reports.

The task:

- Pull the useful values out of those reports quickly and accurately.
- Put them into one structured format that Stage1, Compass and 3D site models can use.
- Use them to plan a smaller, better-targeted drilling program.

Fields to extract per boring:

| Group | Fields |
|---|---|
| Boring | Boring ID, project number, date drilled, location (lat/long or northing/easting), ground surface elevation, total depth, drilling method |
| Strata | Top and bottom depth, soil description, USCS group symbol |
| Samples | Sample number, depth, type (SS, ST, auger), SPT blow counts and N value, recovery |
| Water | Depth while drilling, after drilling, date |
| Lab | Moisture content, dry density, liquid limit, plastic limit, percent fines, unconfined strength |

## A - Action

Build a document intelligence pipeline in eight steps:

1. **Ingest** whole report PDFs, with no manual splitting.
2. **Classify** each page as boring log, lab results, site plan or text.
3. **Read** the text layer, or OCR the page when it is a scan.
4. **Extract** the fields above into a fixed schema. Two engines: free rules and OCR first, then Claude vision for handwriting and unusual layouts.
5. **Validate** every value with a confidence score and rule checks (depths increase down the hole, N values in range, units present). Low-confidence values go to an engineer.
6. **Store** borings, strata, samples and lab results with a reference to their source page.
7. **Review** flagged values next to the page image in a simple web screen.
8. **Export** to CSV, and later DIGGS XML for gINT and OpenGround.

## R - Result (targets for the pilot, to be measured)

| Measure | Target |
|---|---|
| Boring-log pages found by the classifier | At least 95 percent of log pages in the test set |
| Field accuracy on digital (text-layer) logs | At least 95 percent of values match a hand-checked answer key |
| Field accuracy on scanned logs | At least 85 percent with rules and OCR; measure Claude vision against the same key |
| Values sent to review that were actually wrong | Most review flags should point at real errors, so engineers trust them |
| Time per report | Minutes instead of hours of manual typing |
| Traceability | Every stored value opens the page it came from |

These are proposals, not measured results. Replace them with real numbers after the evaluation step.

## Out of scope for the pilot

- Engineering interpretation: bearing capacity, foundation recommendations or design values.
- Terracon's confidential client reports. The pilot uses public geotechnical reports only (for example reports filed with state DOT bid documents).
- Environmental (Phase I ESA) documents. These are a natural second document type.
- CPT data files and other digital formats that are already structured.

## Sources

- Reddit r/GeotechnicalEngineer, "Automation", 20 Feb 2025: https://www.reddit.com/r/GeotechnicalEngineer/comments/1iu8l1y/automation/
- Terracon webinar Q&A, Subsurface Data-Enriched Site Intelligence, July 2025: https://www.terracon.com/wp-content/uploads/2025/07/Live-Webinar-Questions-and-Answers.pdf
- Terracon on historical data in paper reports (Zweig List): https://zweiglist.com/epc-model-design-challenges/
- Terracon Stage1 and digitizing historical data (NEREJ): https://nerej.com/print/44538
- ISSMGE paper on AI for unstructured site investigation reports: https://www.issmge.org/uploads/publications/1/141/515.pdf

## Open questions

- Will the program brief allow the Claude API, or must the target be Azure AI Document Intelligence?
- Which public report set should be the test set?
- Who builds the answer key (hand-checked values) for evaluation?
