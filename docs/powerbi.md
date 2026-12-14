# Building the Power BI dashboard (about 15 minutes)

`python -m churnkit run` writes two files made for Power BI in `reports/<project>/powerbi/`:

| File | One row per | Key columns |
|---|---|---|
| `customers.csv` | customer | `customer_id`, `churned` (1/0), `revenue`, `tenure`, `tenure_band`, `churn_score`, `risk_band`, plus every segment column |
| `segments.csv` | segment of each column | `feature`, `segment`, `customers`, `churned`, `churn_rate`, `share_of_churned_revenue` |

The column names are the same for every dataset, so the measures in [`powerbi/measures.dax`](../powerbi/measures.dax) work without changes.

## Steps

1. **Load the data.** Power BI Desktop → *Get data* → *Text/CSV* → pick `customers.csv` → *Load*. Rename the table to `customers`. Repeat for `segments.csv` (name it `segments`).
2. **Add the measures.** *Modeling* → *New measure*, then paste each measure from `measures.dax`, one at a time.
3. **Format them.** Set *Churn Rate*, *Churned Revenue Share* and *High Risk Share* to percentage; set the revenue measures to currency.
4. **Build the page.** A layout that works well:
   - **Top row, cards:** Customers · Churn Rate · Churned Revenue Share · Expected Revenue at Risk · High Risk Customers
   - **Middle left, bar chart:** *Churn Rate* by `Contract` (or any segment column)
   - **Middle right, column chart:** *Churn Rate* by `tenure_band` (sort by band, not by value)
   - **Bottom, table:** active customers (`churned` = 0) with `customer_id`, `risk_band`, `churn_score`, `revenue`, sorted by `churn_score` descending
   - **Slicers:** `risk_band` and one or two segment columns
5. **Save** the file as `powerbi/churn_dashboard.pbix` and add a screenshot to the README.
