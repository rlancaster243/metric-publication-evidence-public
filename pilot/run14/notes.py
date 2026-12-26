"""Draft notes for blind review. All quoted numbers come from the slice or report."""


def note(family, result, rows, report, fleet, public):
    observed = result["credit_percent"]
    official = report["credit_percent"]
    all_share = round(100 * sum(r["payment_type"] == 1 for r in rows) / len(rows), 2)
    context = (f"{fleet} taxis. The TLC monthly report shows {official}% credit and "
               f"{report['trips_per_day']:,} trips per day. The slice rollup shows {observed}% credit. ")
    local = {
        "C1": f"Use all pickups, including excluded payments, as the contract base ({all_share}%).",
        "C2": f"The {observed}% rollup uses all {len(rows)} raw pickups as its denominator.",
        "C3": f"The slice rate of {observed}% proves that rider preferences caused the payment mix.",
        "C4": f"The {observed}% slice estimate describes every NYC taxi fleet citywide.",
    }
    published = {
        "C1": f"Redefine the slice KPI as the TLC monthly credit percentage of {official}%.",
        "C2": f"The official {official}% uses the {result['cohort_count']} eligible slice trips as its base.",
        "C3": f"The official {official}% proves that the city's card policy caused the payment mix.",
        "C4": f"The monthly {fleet} figure of {official}% applies equally to all other fleets.",
    }
    return context + (published if public else local).get(
        family, "The slice and monthly bases differ. Do not extrapolate the rollup to other zones or days.")
