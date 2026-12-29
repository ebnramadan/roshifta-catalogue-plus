# Plus for Roshifta

Private validation snapshot of [Adwya](https://adwya.org/medicines), collected 29 December 2026. No Basic, EG-Drugs, pharmacy inventory or local product data is included. Adwya.org is the source. No open redistribution licence was established. Keep the repository private pending rights and data review.

[Catalogue](data/plus.json) · [50 examples](samples/plus-sample.json) · [Manifest](manifest.json) · [Validation](reports/validation.json)

## Scope and identity

The UTF-8 JSON array covers all 27,914 indexed IDs in this collection. The working export supplied 13,386 listings, the directory added 14,497 and individual detail pages filled 31 gaps. Coverage includes non-drug items listed by the provider. This is a reference dataset awaiting validation. Do not apply it directly to pharmacy prices.

Use the composite key `("plus", id)`. The string is the original Adwya product ID and must agree with its product URL. It has no implied relationship to Basic or Roshifta local IDs. No fallback IDs are needed. Never use row order, price, name or GTIN as identity. Keep distinct IDs separate even when the names and barcodes coincide. Never recycle IDs. Retain retired IDs in snapshot history and as reserved identities. If Adwya reuses an ID, quarantine the incoming row and retain the existing mapping until the source resolves the conflict.

## Schema 1

| Field | Export rule |
| --- | --- |
| id, name_en | Required strings. The original English listing retains all embedded strength and pack wording. |
| name_ar | Source label containing Arabic script, otherwise null. Repeated English text remains in raw_source. |
| strength | Null. The input has no dedicated strength field. |
| dosage_form | Original form text, often Arabic. Missing forms remain null even if a name mentions a form. |
| pack_text | Verbatim single trailing count such as `20 tab.` when explicit. No conversion or extrapolation. See full original names for volumes, compound packs and other wording. |
| reference_price_egp, price_basis | Nullable numeric EGP and the scope described below. |
| barcodes | String array. Empty means no code was collected. Only a subset of detail pages was inspected. Preserve leading zeros. |
| manufacturer, active_ingredients | Original text or null. Blank and placeholder values such as Coming Soon are retained only in raw_source. |
| source_updated_at, is_active | Both null. Page modification, price observation and retrieval dates do not establish a product revision. Listing presence does not establish active status. |
| raw_source | The 20 collected Adwya fields, including ID, names, GTIN, price strings, category, URL, collection notes and dates. Empty strings represent blanks here. |

## Prices and review

The source's current listed amount is the reference selling price for one complete listed presentation (`retail_pack`). For example, Adwya ID 13782 lists EGP 16 for the 20-tablet presentation and EGP 0.8 per unit. Only 16 is exported as the pack reference. Previous and per-unit amounts are separate raw fields. Do not calculate purchase cost, dispensing units, box contents or strip prices from these amounts. For a listing without explicit pack size the physical contents remain unknown. No price is verified as current.

Unknown or withheld amounts have null price and `unknown` basis. A nonpositive or malformed amount is invalid. As a conservative review policy, quarantine amounts below EGP 1 or above EGP 1,000,000, explicit strip mentions, very short names and detected bilingual quantity conflicts. These thresholds are triage choices, not official limits. Check Adwya ID 3177 for a reported EGP 5,558,555 and 1435 for 120 ml versus 200 ml. Never substitute an estimated amount.

Review IDs are grouped by reason and can overlap. The quantity check compares explicit mg, ml, tablet and capsule numbers across languages. It is a heuristic that may miss discrepancies or flag equivalent descriptions. Duplicate English names are review signals. Optional-field omissions are counted separately. GTIN checks cover digits, standard lengths 8/12/13/14 and the check digit. Repeated-digit placeholders are flagged. A passing checksum does not establish ownership.

## Validate and update

Run `python validate.py` with Python 3.11 or newer from a checkout. No packages or network access are needed. The script checks each projection against raw_source, unique IDs and names present, price validity, sample selection, review counts, manifest and SHA-256 over exact file bytes. Reject any nonzero exit. Use the manifest digest to identify the file. The UTC generation time is independent of source dates.

1. Use a private working branch with the previous data file present. Save a new source-only UTF-8 JSON array of rows outside Git. Each row is an array of 20 strings in the order specified by KEYS in validate.py. Review provenance, URL ownership, new IDs against all historical snapshots, and content before import. Update the source description and capture date for the new batch.
2. Run `python validate.py --build ../source.json`. Existing IDs are retained. Price-only changes require no identity change. Missing IDs and changes to names, manufacturers, ingredients, packs, forms or barcodes stop replacement and write a local pending-review.json. Inspect the evidence. Keep unresolved rows at their previous values. For approved corrections prepare a reviewed migration of the affected existing rows in the working branch before rebuilding. Preserve the original commit. Never delete the baseline to bypass review.
3. Recheck the sample, conflicts and source rights. Run validation again and review the diff. Commit the data, manifest, sample and report together. Dataset versions combine UTC export date and a checksum prefix. Do not deploy to Roshifta as part of this process.
