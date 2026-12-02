# Why the free engine first (pypdf + Tesseract + rules)

UC2 can read reports two ways. We build the free engine first and add Claude vision later as a switch (`EXTRACTOR=claude`).

## What the free engine is

| Part | Tool | Job |
|---|---|---|
| Read digital pages | pypdf (pure Python) | Pull the text layer out of PDFs made on a computer |
| Read scanned pages | Tesseract OCR (open source, Google-backed) | Turn page images into text, with a confidence per word |
| Find the fields | Our rules (regular expressions) | Turn text into boring ID, depths, USCS, SPT N and more |

## Why we start here

1. **No cost per page.** Terracon has 60+ years of reports. At that scale even a small charge per page adds up; the free engine costs nothing to run.
2. **Data stays on the machine.** Pages never leave the laptop or server. For client reports this avoids a data-sharing review before the pilot can start.
3. **No approvals or keys needed.** We can build and test today, without waiting for API access.
4. **Explainable.** Every value comes from a rule we can point to, and every confidence score has a stated reason. Engineers can see why a value was flagged.
5. **It is the baseline.** To prove Claude adds value we need something to compare it with. The free engine's accuracy on the same answer key is that baseline.
6. **It runs on a locked-down laptop.** pypdf is pure Python, so Windows Application Control does not block it (the compiled `cryptography` package used by pdfplumber was blocked, which is why we switched).

## Where it falls short

| Weakness | What happens | Plan |
|---|---|---|
| Handwritten field logs | Tesseract reads little or nothing | Low OCR confidence sends the page to review; Claude vision handles it later |
| Faint, skewed or rotated scans | More OCR mistakes | Confidence drops; add deskew and contrast cleanup if needed |
| New log layouts | Rules miss rows or fields | Missing fields get confidence 0 and go to review; add rules or use Claude |
| Tables split across pages | Rows at page breaks can be lost | Join consecutive log pages for the same boring (later step) |

## How confidence works today

- Header fields found by a labelled pattern start at 0.9; missing fields are 0.
- Layers start at 1.0 and lose points for a missing USCS symbol (-0.2), an N value that had to be computed (-0.1), or a printed N that disagrees with the blow counts (-0.4).
- On OCR pages every value is multiplied by Tesseract's confidence. A layer read from a 93%-sure scan scores at most 0.93.
- Anything below `REVIEW_THRESHOLD` (0.8 by default) goes to an engineer.

## When to switch to Claude

Use the Claude engine for the pages the free engine is unsure about, not for every page. That keeps cost low and puts the stronger model where it matters. The evaluation step will measure both engines on the same answer key.
