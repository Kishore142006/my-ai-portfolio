# Used-car price check

A Streamlit app that compares an asking price with matching listings in a CSV and presents a transparent estimate. It is not a professional valuation and does not determine a vehicle's condition.

## Problem and dataset source

The app addresses the difficulty of interpreting an asking price using a small set of comparable listings. Its included example, `data/sample_used_cars.csv`, is a copy of the `used_cars (1).csv` file supplied with this project. The dataset's original provenance and licensing were not provided or independently verified.

Upload a CSV with these required columns:

- `brand`
- `model`
- `year`
- `km_driven`
- `fuel`
- `price_lakhs`

`car_id` and `owners` are optional. The app rejects empty files, missing columns, blank key fields, and invalid numeric values. A reported mileage of `0` is valid.

## Comparable and verdict method

Comparables are other rows with the same model, within ±2 model years and ±20,000 km of the selected listing. The selected row is excluded. The app calculates the median asking price with pandas. It labels a price **Fair** when it is within 5% of the median, **High** when more than 5% above, or **Low** when more than 5% below. With no matches, it shows that there is insufficient data and does not assign a label.

These are comparisons within the uploaded file only; they are not a market-wide valuation.

## AI workflow and prompts

The deterministic comparison, verdict, chart, starter checklist, and starter negotiation points work without an API key. To generate AI-written text, the app sends only the selected listing facts and aggregate comparable statistics to the Groq API. It makes separate requests using the system prompts in `prompts/price_explanation.txt`, `prompts/checklist.txt`, and `prompts/negotiation.txt`.

**Model:** `openai/gpt-oss-120b`, served through the Groq API. The configured API model identifier is 120b; the app does not describe it as a 121-billion-parameter model.

## Run locally

1. Install dependencies with `pip install -r requirements.txt`.
2. Optionally set `GROQ_API_KEY` in your environment to enable generated insights. `.env.example` contains only an empty placeholder; the app does not load a `.env` file.
3. Run `streamlit run app.py`.
4. Without an upload, the app loads the included sample CSV.

## Streamlit Community Cloud

1. Push this project to a GitHub repository.
2. Create a Streamlit Community Cloud app with `app.py` as the entry point.
3. Add `GROQ_API_KEY = "your-key"` in the app's **Settings → Secrets**. Do not commit the key.
4. The sample dataset is included in the repository so the app can render without an upload.

**Live app link:** Not deployed yet.

## Test results and prompt improvement

See [`test-log.md`](test-log.md). It documents 12 planned inputs, including a rare model with no comparables and a listing with 0 km. No app runs or tests were executed in this delivery, so no pass/fail outcomes or measured prompt improvement are claimed.

One prompt refinement is included in `prompts/negotiation.txt`: negotiation suggestions are constrained to the supplied listing/comparable facts, and the no-comparable case must not invent a price target. The requested re-test was not run; whether this improves results is unknown.

## Responsible-use checks

- The interface describes output as an estimate, not a valuation.
- The app and prompts do not claim to know the car's condition.
- When there are no comparables, the app withholds the Fair / High / Low label.
- Avoid uploading personal or confidential data. The included CSV is the supplied project dataset.
