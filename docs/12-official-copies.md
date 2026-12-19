# Official copies of land records (Landeed)

Users can order a fresh copy of a land record (RTC, 7/12, patta, EC, court cases, mutation and
others) straight from the state's own system, through the
[Landeed Property API](https://web.landeed.com/developers/docs). Each copy is a PDF. It is stored
with the property, read with our document intelligence (OCR, plus Gemini when it is on) and shown
in the property's **Official copies** tab.

## Cost

| Call | Cost |
|---|---|
| Ordering a copy (`POST /document-requests`) | ₹100, refunded unless the record is found |
| Catalogue, village search, pick-lists, reading a request, wallet | Free |

Each of a company's first three Landeed accounts gets ₹1,000 of starting credit. The app never
uses Landeed's paid Resolve call; it finds villages and survey numbers with the free lookups.

Safeguards:

- Nothing is ordered until the user ticks a box that states the price, and the server checks the
  price the user saw (`confirm_price_paise`) against the current one.
- `max_amount` is sent on every order, so Landeed refuses anything above `LANDEED_MAX_AMOUNT_PAISE`.
- `LANDEED_DAILY_BUDGET_PAISE` stops new live orders for the day once charges plus open orders reach it.
- Each user can place `LANDEED_USER_DAILY_ORDERS` orders a day (default 20).
- Every order is saved with its own `search_log_uuid` before the paid call. A retry after a timeout
  re-sends the same id, which Landeed treats as the same request, so it is never charged twice.

## Modes

| `LANDEED_MODE` | What happens |
|---|---|
| empty (default) | `live` when `LANDEED_API_KEY` is set, otherwise `mock` when sample data is on, otherwise `off` |
| `live` | Real searches, charged when found. Needs `LANDEED_API_KEY`; without it the feature is off. |
| `mock` | Practice mode: a local stand-in answers with the documentation's example responses. No network call, nothing charged. Files say "SAMPLE DOCUMENT - NOT A GOVERNMENT RECORD" and every order is marked as sample data. |
| `off` | The tab says official copies are not turned on. |

**Paid requests are blocked by default.** Until `LANDEED_ALLOW_PAID_REQUESTS=true`, no document
request is ever sent to Landeed, even in live mode with a key. The offline stand-in answers instead,
using the example responses copied from Landeed's documentation
(`backend/app/connectors/data/landeed_doc_examples.json`), and the order is labelled as a sample
with ₹0 charged. Only the free lookups (villages, pick-lists, wallet) reach Landeed.

`LANDEED_STATES` (for example `KA,MH,TN`) limits which states offer copies. Empty means every
mapped state.

## Turning it on

1. Create an account on the Landeed developer dashboard with a work email and make an API key.
   It is shown once.
2. Save it as the `LANDEED_API_KEY` environment variable (in the cloud environment settings, or in
   `deploy/production.env`, or `backend/.env` for the local Docker setup). Never commit it or paste it into chat.
   With only the key set, the village and survey pick-lists come live from Landeed for free and
   the copies stay samples.
3. Restart the API. **Admin → Official copies** shows the mode, wallet balance and today's spend.
4. When you are ready to pay for real copies, set `LANDEED_ALLOW_PAID_REQUESTS=true` and restart.
5. Before opening it to everyone, order one copy per state yourself and check that it reads
   correctly. Use `LANDEED_STATES` to open states one at a time.

Orders usually settle within the 30-second wait. Slower ones are settled by the property page
(it re-reads them every 10 seconds while open) and by the scheduled job
(`python -m app.jobs.watch_runner` or `POST /api/internal/watch/run`), which also stores any found
copy whose download failed.

## States and products

Mapped in `backend/app/connectors/landeed.py` (`PRODUCTS`). Field definitions come from the free
catalogue, saved in `backend/app/connectors/data/landeed_products.json`.

| State | Land record | EC | Court cases | Mutation / transactions |
|---|---|---|---|---|
| Karnataka | ka.rtc | ka.ec | ka.revenue_court_cases | ka.mutation_register |
| Maharashtra | mh.seven_by_12 | | | mh.ferfar |
| Tamil Nadu | tn.patta_by_survey | tn.ec_by_survey | | |
| Telangana | | ts.ec_by_survey | | |
| Andhra Pradesh | ap.adangal_by_survey | ap.ec_by_survey | ap.land_disputes | |
| Gujarat | gj.satbar | | | gj.ferfar |
| Rajasthan | rj.old_jamabandi_by_khasra | | | |
| Uttar Pradesh | up.khasra_khatauni | | up.revenue_court_cases | |
| Madhya Pradesh | mp.khasra | | | |
| Haryana | hr.jamabandi_by_khewat | | | |
| West Bengal | wb.ror_by_plot | | | |
| Kerala | kl.tax_dues_ownership | | | kl.transaction_report |
| Odisha | od.unique_plot_id | | | |
| Bihar | bh.jamabandi_by_plot | | | |
| Jharkhand | jh.ror | | jh.revenue_court_cases | |
| Chhattisgarh | cg.khasra_detail | | | cg.mutation_status |
| Uttarakhand | uk.ror_by_khasra | | | |
| Goa | ga.property_register | | | |
| Assam | as.jamabandi_by_dag | | | |
| Delhi | | | dl.disputed_properties | |

Punjab and Himachal Pradesh have no ready product yet.

## How a copy feeds the risk score

After a copy is stored, `backend/app/services/copy_facts.py` reads it:

| Copy | What is read | What it replaces |
|---|---|---|
| Land record (RTC, 7/12, patta, ...) | owners, extent, classification, government land, liabilities | the revenue record and the current owner |
| EC | period and every entry (date, nature, parties, document number, amount) | the title chain (sales, gifts, partitions) and mortgages; a later release entry closes a mortgage. Marks EC as checked. |
| Court cases | each case, or "no cases found" | the court cases. Marks court cases as checked. |
| Mutation | each entry and whether it is certified or pending | mutation status of the matching deeds |

- With Gemini on, Gemini reads the copy into a fixed shape and is told never to guess.
  Without it, a rules reader handles copies written as "Label: value" lines.
- A copy nothing could read is marked **needs review**, changes nothing, and the tab says so.
- The newest readable copy of each kind wins, and it is applied again after every record refresh,
  so a reload from the connector never drops it.
- Records made from a copy are named "... (official copy)", point back to the copy, and carry its
  sample flag. In practice mode the copy is built from the property's own sample records, so the
  risk result stays the same and only the source changes.

Re-run the risk assessment after a copy arrives to include it.

## Still to check

Real copies differ by state. Before relying on them, order one real copy per state (after setting
`LANDEED_ALLOW_PAID_REQUESTS=true`) and check that the owners, entries and cases were read correctly.

## Tests

`backend/tests/test_official_copies.py` runs only against the mock. It fails if any request leaves
the process.

## Finding the village in the records search

**Get land records → Land details** has a "Find the village in the official list" box. It calls
Landeed's free `GET /addresses` with the state's record-of-rights product. When a state's list also
has survey numbers (Maharashtra's 7/12, Madhya Pradesh's khasra), it calls the free `GET /options`.
The chosen place fills the village, taluk and district. No document is ordered, and the records
shown afterwards are still sample data unless a live source is set up for that state. Without a key
the lookups use the practice stand-in and are labelled as sample data.
API: `GET /api/places/search?state=KA&q=…` and `GET /api/places/survey-numbers?state=MH&address_id=…` (sign-in needed).
