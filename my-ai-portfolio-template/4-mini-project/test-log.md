# Test log

**Execution status:** Not run. The user requested that the app not be run and not be tested. The entries below are planned test inputs, not executed results; no pass/fail outcome is claimed.

| # | Planned input / scenario | Expected behavior | Result |
|---|---|---|---|
| 1 | Load the included sample CSV with no upload | Preview appears and a listing can be selected | NOT RUN |
| 2 | Upload a valid CSV with all required columns | Preview and estimate render | NOT RUN |
| 3 | Upload a CSV missing `price_lakhs` | Clear required-column error | NOT RUN |
| 4 | Upload an empty file | Clear empty-file error | NOT RUN |
| 5 | Upload a header-only CSV | Clear no-data-rows error | NOT RUN |
| 6 | Upload malformed CSV text | Clear parse error | NOT RUN |
| 7 | Select a listing with one or more matching comparables | Selected row excluded; median and chart use matching rows | NOT RUN |
| 8 | Select a rare model with no matching comparables | No comparable table rows; no Fair / High / Low verdict | NOT RUN |
| 9 | Select a valid listing with `km_driven = 0` | Listing is accepted and comparable filtering runs normally | NOT RUN |
| 10 | Upload a row with non-numeric mileage | Clear invalid-value error | NOT RUN |
| 11 | Upload a row with a negative asking price or mileage | Clear invalid-value error | NOT RUN |
| 12 | Run without `GROQ_API_KEY` | Data estimate and starter guidance render; AI key setup is explained | NOT RUN |

## Prompt change and re-test

One change was made to the negotiation prompt: it now requires all points to use only supplied listing/comparable facts and explicitly forbids inventing a target price when no comparables exist. This is a more constrained version of the original generic request to draft three negotiation points.

The re-test was **not run** because app testing was explicitly prohibited for this delivery. There is no evidence yet that the change helped; its effect is unknown.
