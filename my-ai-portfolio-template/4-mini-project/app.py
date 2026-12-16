import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from groq import APIError, Groq
from streamlit.errors import StreamlitSecretNotFoundError


st.set_page_config(page_title="Used Car Price Check", page_icon="🚗", layout="wide")

ROOT = Path(__file__).resolve().parent
SAMPLE_PATH = ROOT / "data" / "sample_used_cars.csv"
MODEL_NAME = "openai/gpt-oss-120b"
REQUIRED_COLUMNS = ["brand", "model", "year", "km_driven", "fuel", "price_lakhs"]
NUMERIC_COLUMNS = ["year", "km_driven", "price_lakhs"]


def load_csv(uploaded_file):
    if uploaded_file is None:
        return pd.read_csv(SAMPLE_PATH), "Included sample CSV"

    try:
        return pd.read_csv(uploaded_file), uploaded_file.name
    except pd.errors.EmptyDataError:
        st.error("The uploaded file is empty. Choose a CSV with a header and data rows.")
    except pd.errors.ParserError as error:
        st.error(f"The CSV could not be parsed: {error}")
    except UnicodeDecodeError:
        st.error("The CSV encoding could not be read. Save the file as UTF-8 and try again.")
    st.stop()


def validate_data(data):
    data = data.copy()
    data.columns = [str(column).strip().lower() for column in data.columns]

    if len(set(data.columns)) != len(data.columns):
        st.error("The CSV contains duplicate column names after trimming and normalizing case.")
        st.stop()

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in data.columns]
    if missing_columns:
        st.error(
            "This CSV is missing required columns: "
            + ", ".join(missing_columns)
            + ". Required columns are: "
            + ", ".join(REQUIRED_COLUMNS)
            + "."
        )
        st.stop()
    if data.empty:
        st.error("The CSV has headers but no data rows.")
        st.stop()

    for column in ["brand", "model", "fuel"]:
        blank = data[column].isna() | data[column].astype(str).str.strip().eq("")
        if blank.any():
            st.error(f"Column '{column}' contains a blank value (CSV row {blank[blank].index[0] + 2}).")
            st.stop()

    for column in NUMERIC_COLUMNS:
        original = data[column]
        converted = pd.to_numeric(original, errors="coerce")
        invalid = converted.isna()
        if column in ["km_driven", "price_lakhs"]:
            invalid |= converted < 0
        if column == "price_lakhs":
            invalid |= converted == 0
        if column == "year":
            invalid |= (converted < 1950) | (converted > pd.Timestamp.now().year + 1)
            invalid |= converted.mod(1).ne(0)
        if invalid.any():
            row_number = invalid[invalid].index[0] + 2
            st.error(
                f"Column '{column}' must contain "
                f"{'a positive number' if column == 'price_lakhs' else 'a valid non-negative number'}"
                f"{' and a whole year' if column == 'year' else ''}. "
                f"Check CSV row {row_number}."
            )
            st.stop()
        data[column] = converted

    if "car_id" not in data.columns:
        data["car_id"] = [f"Listing {position + 1}" for position in range(len(data))]
    else:
        ids = data["car_id"].fillna("").astype(str).str.strip()
        data["car_id"] = [
            value if value else f"Listing {position + 1}"
            for position, value in enumerate(ids)
        ]

    return data.reset_index(drop=True)


def get_api_key():
    environment_key = os.getenv("GROQ_API_KEY", "").strip()
    if environment_key:
        return environment_key
    try:
        return str(st.secrets.get("GROQ_API_KEY", "")).strip()
    except (FileNotFoundError, KeyError, StreamlitSecretNotFoundError):
        return ""


def build_comparables(data, selected_index):
    target = data.loc[selected_index]
    model_matches = (
        data["model"].astype(str).str.strip().str.casefold()
        == str(target["model"]).strip().casefold()
    )
    year_matches = (data["year"] - target["year"]).abs() <= 2
    distance_matches = (data["km_driven"] - target["km_driven"]).abs() <= 20000
    return data.loc[
        model_matches & year_matches & distance_matches & (data.index != selected_index)
    ].copy()


def price_verdict(target_price, median_price):
    if median_price is None:
        return "Not enough data", "No comparable listings match the selected model, year, and mileage range."

    difference = (target_price - median_price) / median_price
    if difference > 0.05:
        position = "High"
    elif difference < -0.05:
        position = "Low"
    else:
        position = "Fair"
    explanation = (
        f"The listed price is {abs(difference) * 100:.1f}% "
        f"{'above' if difference > 0 else 'below' if difference < 0 else 'at'} "
        f"the comparable-car median of ₹{median_price:.2f} lakh. "
        "Prices within 5% of the median are described as Fair for this estimate."
    )
    return position, explanation


def starter_checklist(fuel, age_years):
    fuel_lower = str(fuel).strip().lower()
    age_group = (
        "newer (0-3 years)"
        if age_years <= 3
        else "mid-age (4-8 years)"
        if age_years <= 8
        else "older (over 8 years)"
    )
    items = [
        f"For a {age_group} car, verify registration, ownership, insurance, and available service records.",
        "Arrange an independent pre-purchase inspection; the listing data does not establish vehicle condition.",
        "Confirm the odometer reading and match it against available service or inspection documents.",
    ]
    if "diesel" in fuel_lower:
        items.append("Ask a qualified mechanic to check diesel-specific emissions equipment and cold-start operation.")
    elif "cng" in fuel_lower:
        items.append("Check CNG-system documentation and have the cylinder and installation inspected by a qualified provider.")
    elif "electric" in fuel_lower or fuel_lower == "ev":
        items.append("Request a battery-health report and confirm charging compatibility and warranty documents.")
    else:
        items.append("Ask the mechanic to inspect the fuel system and confirm the applicable maintenance schedule.")
    return items


def starter_negotiation(target, comparables, median_price):
    if median_price is None:
        return [
            "This file has no qualifying same-model comparables; request recent local listings before setting a price anchor.",
            f"Use the reported year ({int(target['year'])}) and mileage ({int(target['km_driven']):,} km) to ask for supporting records.",
            "Request an itemized written offer and clarify which fees or transfer costs are included.",
        ]

    difference = (target["price_lakhs"] - median_price) / median_price * 100
    return [
        f"Use the comparable median of ₹{median_price:.2f} lakh as a discussion point; the listing is {abs(difference):.1f}% {'above' if difference > 0 else 'below' if difference < 0 else 'at'} it.",
        f"Ask the seller to explain the asking price against comparable model-year listings (range: ₹{comparables['price_lakhs'].min():.2f}-₹{comparables['price_lakhs'].max():.2f} lakh).",
        f"Request documents supporting the reported year ({int(target['year'])}) and mileage ({int(target['km_driven']):,} km) before agreeing a final price.",
    ]


def ai_request(client, prompt_name, context):
    prompt = (ROOT / "prompts" / prompt_name).read_text(encoding="utf-8")
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
        temperature=0.2,
        max_tokens=450,
    )
    content = response.choices[0].message.content
    if not content:
        raise ValueError(f"The model returned an empty response for {prompt_name}.")
    return content.strip()


st.title("Used-car price check")
st.caption(
    "A data-based estimate for discussion, not a professional valuation, inspection, or guarantee."
)

uploaded_file = st.file_uploader("Upload a CSV of used-car listings", type=["csv"])
st.caption("Required columns: brand, model, year, km_driven, fuel, price_lakhs. car_id is optional.")

raw_data, source_name = load_csv(uploaded_file)
data = validate_data(raw_data)

st.subheader("CSV preview")
st.caption(f"Source: {source_name} · {len(data)} listing(s)")
st.dataframe(data.head(10), use_container_width=True, hide_index=True)

def format_listing(index):
    row = data.loc[index]
    return (
        f"{row['car_id']} — {row['brand']} {row['model']} · "
        f"{int(row['year'])} · {int(row['km_driven']):,} km · "
        f"₹{row['price_lakhs']:.2f} lakh · row {index + 1}"
    )


selected_index = st.selectbox(
    "Choose a listing to estimate",
    options=data.index.tolist(),
    format_func=format_listing,
)
target = data.loc[selected_index]
comparables = build_comparables(data, selected_index)
median_price = (
    float(comparables["price_lakhs"].median()) if not comparables.empty else None
)
verdict, explanation = price_verdict(float(target["price_lakhs"]), median_price)
age_years = max(0, pd.Timestamp.now().year - int(target["year"]))

st.subheader("Estimate")
verdict_columns = st.columns(3)
verdict_columns[0].metric("Price position", verdict)
verdict_columns[1].metric("Listed price", f"₹{target['price_lakhs']:.2f} lakh")
verdict_columns[2].metric(
    "Comparable median",
    f"₹{median_price:.2f} lakh" if median_price is not None else "Unavailable",
)
with st.container(border=True):
    st.markdown(f"**{verdict}** — {explanation}")
    st.caption(
        "This estimate compares asking prices in the uploaded data only. It does not assess "
        "mechanical, cosmetic, accident, or ownership condition."
    )

st.subheader("Comparable listings")
st.caption("Same model, within ±2 model years and ±20,000 km; the selected listing is excluded.")
if comparables.empty:
    st.info("No comparable listings were found in this CSV. No Fair / High / Low label is assigned.")
else:
    display_columns = [
        column
        for column in ["car_id", "brand", "model", "year", "km_driven", "fuel", "owners", "price_lakhs"]
        if column in comparables.columns
    ]
    st.dataframe(
        comparables[display_columns].sort_values("price_lakhs"),
        use_container_width=True,
        hide_index=True,
    )

chart_rows = [
    {
        "vehicle": f"Selected: {target['car_id']}",
        "price_lakhs": float(target["price_lakhs"]),
        "kind": "Selected car",
    }
]
for _, row in comparables.iterrows():
    chart_rows.append(
        {
            "vehicle": f"{row['car_id']} · {int(row['year'])}",
            "price_lakhs": float(row["price_lakhs"]),
            "kind": "Comparable",
        }
    )
chart_data = pd.DataFrame(chart_rows)
bars = alt.Chart(chart_data).mark_bar().encode(
    x=alt.X("price_lakhs:Q", title="Asking price (₹ lakh)"),
    y=alt.Y(
        "vehicle:N",
        title=None,
        sort=alt.EncodingSortField(field="price_lakhs", order="descending"),
    ),
    color=alt.Color(
        "kind:N",
        scale=alt.Scale(
            domain=["Selected car", "Comparable"],
            range=["#d95f02", "#4c78a8"],
        ),
        legend=alt.Legend(title=None),
    ),
    tooltip=[
        alt.Tooltip("vehicle:N", title="Listing"),
        alt.Tooltip("price_lakhs:Q", title="Price (₹ lakh)", format=".2f"),
        alt.Tooltip("kind:N", title="Type"),
    ],
)
if median_price is not None:
    median_rule = alt.Chart(pd.DataFrame({"median_price": [median_price]})).mark_rule(
        color="#2a7f62", strokeDash=[5, 4], size=2
    ).encode(x=alt.X("median_price:Q"))
    chart = alt.layer(bars, median_rule).properties(
        height=max(220, min(600, len(chart_rows) * 22))
    )
else:
    chart = bars.properties(height=220)
st.subheader("Price position chart")
st.altair_chart(chart, use_container_width=True)
if median_price is not None:
    st.caption("Dashed line: comparable-car median. Charted values are asking prices from this CSV.")

st.subheader("Pre-purchase checklist")
st.caption(f"Starter checks for {target['fuel']} fuel and an estimated age of {age_years} year(s).")
for item in starter_checklist(target["fuel"], age_years):
    st.markdown(f"- {item}")

st.subheader("Negotiation points")
for point in starter_negotiation(target, comparables, median_price):
    st.markdown(f"- {point}")
st.caption("These are discussion prompts based on listing data, not claims about the car's condition.")

st.subheader("AI-generated insights")
st.caption(f"Model: {MODEL_NAME} · Served through the Groq API.")
api_key = get_api_key()
if not api_key:
    st.info(
        "Add GROQ_API_KEY to Streamlit Community Cloud App settings → Secrets "
        "to generate AI-written explanations, checklists, and negotiation points. "
        "The data-based estimate and starter suggestions above work without the key."
    )
else:
    if st.button("Generate AI insights"):
        client = Groq(api_key=api_key)
        context = {
            "selected_car": {
                "brand": str(target["brand"]),
                "model": str(target["model"]),
                "year": int(target["year"]),
                "age_years": age_years,
                "km_driven": int(target["km_driven"]),
                "fuel": str(target["fuel"]),
                "asking_price_lakhs": float(target["price_lakhs"]),
            },
            "comparable_count": len(comparables),
            "comparable_median_lakhs": median_price,
            "comparable_price_range_lakhs": (
                [float(comparables["price_lakhs"].min()), float(comparables["price_lakhs"].max())]
                if not comparables.empty
                else None
            ),
            "price_position": verdict,
            "price_comparison_explanation": explanation,
        }
        prompts = {
            "Price explanation": "price_explanation.txt",
            "Pre-purchase checklist": "checklist.txt",
            "Negotiation points": "negotiation.txt",
        }
        results = {}
        for label, prompt_name in prompts.items():
            try:
                results[label] = ai_request(client, prompt_name, context)
            except APIError as error:
                st.error(f"Groq API request failed for {label}: {error}")
                break
            except ValueError as error:
                st.error(str(error))
                break
        st.session_state["ai_insights"] = results

    for label, content in st.session_state.get("ai_insights", {}).items():
        st.markdown(f"**{label}**")
        st.markdown(content)

st.divider()
st.caption(
    "Responsible use: verify listing details independently, avoid uploading personal or confidential data, "
    "and do not treat this estimate or AI-generated text as a vehicle inspection."
)
