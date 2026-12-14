# Customer Churn & Revenue-at-Risk Toolkit

[![tests](https://github.com/AliNegmm/customer-churn-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/AliNegmm/customer-churn-toolkit/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Find out which customers are about to leave, how much revenue leaves with them, and which ones are worth paying to keep. Works on any customer table with a single config file.**

### ▶ [Open the live dashboard](https://alinegmm.github.io/customer-churn-toolkit/)

Move the margin, offer cost and success rate and watch the best campaign size change. Switch between the two demo datasets, or upload the `customers.csv` the toolkit writes for your own data.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/dashboard-dark.png">
  <img alt="Live churn dashboard: churn rate, revenue lost, best campaign and revenue at risk, with the campaign net value curve and assumption sliders" src="docs/img/dashboard.png">
</picture>

Most churn projects stop at "the model scores 0.84 AUC". This one goes on to the questions a business asks next: *how much money is at stake, who should get a retention offer, and is the campaign worth running?*

- **Reusable template.** Point a YAML config at a new CSV or Excel file (or let `init` write the config for you) and you get the full analysis, with no code changes.
- **Honest numbers.** Every customer's churn score comes from a model that never saw that customer (out-of-fold cross-validation), so the campaign backtest isn't flattered by overfitting.
- **Finance built in.** Margin, offer cost, success rate and time horizon are explicit assumptions in the config, and the report turns them into a net value for every possible campaign size.
- **Ready for BI.** The outputs include a written report, CSV tables, Power BI-ready files with DAX measures, the same KPIs written in SQL, and a live web dashboard.

---

## Results on the demo data

The demo uses IBM's Telco Customer Churn sample: 7,043 customers of a phone and internet provider. See the full generated report in [`reports/telco/REPORT.md`](reports/telco/REPORT.md).

| | |
|---|---|
| **Churn** | 1,869 of 7,043 customers left (26.5%), taking **30.5% of monthly revenue** with them ($139.1K a month, a $1.67M annual run-rate). Churners paid more than the customers who stayed ($74.44 vs $61.27 a month). |
| **Where it concentrates** | Month-to-month contracts churn at **42.7%** vs 2.8% on two-year contracts. Customers in their first 6 months churn at **52.9%**. Customers paying by electronic check churn at 45.3%. |
| **Model** | Logistic regression beat gradient boosting (ROC-AUC **0.845** vs 0.841, out-of-fold). The riskiest 20% of customers contain **51% of all churners**. |
| **Campaign** | Offering a retention deal to the riskiest **39%** is worth **$134.5K net**, compared with $18.8K for offering it to everyone and $7.3K for the same number of customers picked at random. *(Assumes 60% margin, $40 per offer, 30% success rate and 12 months of value; all four are editable.)* |
| **Watch list** | **535** active customers are high risk (score ≥ 50%). Weighted by their scores, **$68.3K of monthly revenue** is at risk. |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/telco/figures/campaign-dark.png">
  <img alt="Net value of a retention campaign by how many customers get the offer" src="reports/telco/figures/campaign.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/telco/figures/segments-dark.png">
  <img alt="Churn rate by segment for the six strongest columns" src="reports/telco/figures/segments.png">
</picture>

<table>
<tr>
<td width="50%">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/telco/figures/capture-dark.png">
  <img alt="Share of churners reached when contacting the riskiest customers first" src="reports/telco/figures/capture.png">
</picture>
</td>
<td width="50%">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="reports/telco/figures/model_roc-dark.png">
  <img alt="ROC curves of both models" src="reports/telco/figures/model_roc.png">
</picture>
</td>
</tr>
</table>

---

## Quick start

```bash
git clone https://github.com/AliNegmm/customer-churn-toolkit.git
cd customer-churn-toolkit
pip install -r requirements.txt

python -m churnkit run --config configs/telco.yaml
```

This takes about 10 seconds and writes everything to `reports/telco/`.

## Use it on your own data

Your file needs one row per customer, an id column and a churn column (`Yes`/`No`, `1`/`0`, `True`/`False`, `churned`/`active`, and so on). A revenue column and a tenure column are optional but unlock the money side of the report.

```bash
# 1. Generate a starter config. It detects column types and guesses the revenue, tenure and currency columns.
python -m churnkit init data/my_customers.csv --id customer_id --target churned

# 2. Open configs/my_customers.yaml, check the lines marked CHECK, and put in your real margin and offer cost.

# 3. Run it.
python -m churnkit run --config configs/my_customers.yaml

# 4. Later: score new customers with the saved model.
python -m churnkit score --config configs/my_customers.yaml --input data/new_customers.csv
```

**Example on different data.** [`configs/bank_customers_synthetic.yaml`](configs/bank_customers_synthetic.yaml) was written by `init` for a *simulated* Egyptian retail-bank file with completely different columns (`client_id`, `exited`, `monthly_fees_egp`, `governorate`...). Its report is in [`reports/bank_customers_synthetic/REPORT.md`](reports/bank_customers_synthetic/REPORT.md).

## What you get

| Output | What's in it |
|---|---|
| `REPORT.md` | The full analysis in plain language: headline numbers, segments, tenure, model quality, drivers, targeting, campaign value, watch list, and data checks. Every chart comes with the numbers behind it. |
| `figures/` | Every chart in a light and a dark version (the report switches with GitHub's theme). |
| `at_risk_customers.csv` | Every active customer, ranked by score-weighted revenue at risk, with a High / Medium / Low band. This is the list a retention team works from. |
| `tables/` | Segment churn, column strength, model metrics, feature importance, risk groups, and the campaign curve. |
| `powerbi/` | Tidy tables with generic column names, for the DAX measures in [`powerbi/measures.dax`](powerbi/measures.dax) ([guide](docs/powerbi.md)). |
| `summary.json` | Every headline number, in a machine-readable form. |
| `dashboard.json` | Data for the live dashboard in [`docs/`](docs/index.html): every customer's score, revenue and outcome (no IDs) plus the top of the watch list (with IDs). Set `output.web` in the config to write it somewhere else, e.g. `docs/data/`. Check what it contains before you publish it. |
| `model.joblib` | The trained model, used by `score` (not committed to git). |

## How it works

```mermaid
flowchart LR
    A["Customer file<br/>CSV / Excel / Parquet"] --> B["Check & clean<br/>types, blanks, duplicates"]
    B --> C["Segment analysis<br/>churn by every column"]
    B --> D["Two models<br/>5-fold cross-validation"]
    D --> E["Out-of-fold churn score<br/>for every customer"]
    E --> F["Campaign backtest<br/>net value by campaign size"]
    E --> G["Watch list<br/>active customers at risk"]
    C & F & G --> H["REPORT.md · CSV tables · Power BI files"]
```

1. **Clean.** The toolkit checks that every configured column exists, removes duplicate ids and rows with no churn value, turns number-like text into numbers (counting anything that fails), and labels blank categories `Missing`. It detects column types automatically and leaves out id-like text columns. Everything it changed is listed in the report's *Data checks* section.
2. **Describe.** It calculates churn rate, revenue and lost revenue for every segment of every column. Numbers are cut into bands. Columns are ranked by Cramér's V, which measures how strongly each one separates churners from loyal customers.
3. **Model.** It compares logistic regression and gradient boosting with stratified 5-fold cross-validation (ROC-AUC, PR-AUC, Brier score, top-10% lift) and picks the best one on the metric you choose. Permutation importance on held-out customers shows which columns the model relies on.
4. **Decide.** Customers are ranked by their out-of-fold score. For every campaign size from 1% to 100%, the toolkit counts the *actual* churners reached and calculates:
   `net value = revenue of churners reached × margin × success rate × horizon − customers contacted × cost per offer`
   It compares the result with picking the same number of customers at random, and with contacting everyone.
5. **Act.** Active customers are ranked by `churn score × revenue` for the watch list.

## Live dashboard

[`docs/index.html`](docs/index.html) is a static page (no build step, no server) published with GitHub Pages from the `docs/` folder. It recomputes the campaign backtest in the browser with the same formula as `business.py`, so the sliders give exactly the numbers the Python report would. Two ways to use it with your own data:

- **Upload** `reports/<project>/powerbi/customers.csv` (or any CSV with `churned`, `churn_score` and optional `revenue` and `customer_id` columns) with the *Upload scores* button. The file stays in the browser.
- **Publish your own copy**: set `output.web: "docs/data/<name>.json"` in your config, add the file to `docs/data/demos.json`, and turn on GitHub Pages for `docs/`.

## SQL version

[`sql/churn_kpis.sql`](sql/churn_kpis.sql) has the headline KPIs, segment churn with each segment's share of lost revenue, tenure bands with a running total, and a top-10 ranking. It uses CTEs, `CASE` and window functions. Only the mapping view at the top needs editing for a new dataset. A test checks that the SQL results match the Python results.

```bash
python -m churnkit sql sql/churn_kpis.sql
```

## Project structure

```
customer-churn-toolkit/
├── churnkit/               # the package
│   ├── config.py           # read and check the YAML config
│   ├── data.py             # load, clean, detect column types, banding
│   ├── analysis.py         # headline numbers, segment tables, Cramér's V
│   ├── model.py            # pipelines, cross-validation, permutation importance
│   ├── business.py         # risk groups, campaign backtest, watch list
│   ├── charts.py, style.py # charts (light + dark, colour-blind-safe palette)
│   ├── report.py           # writes REPORT.md
│   ├── pipeline.py         # runs everything and writes the outputs
│   ├── scaffold.py         # `init`: writes a config for a new file
│   ├── web.py              # data for the live dashboard
│   └── __main__.py         # command line: init / run / score / sql
├── configs/                # one YAML file per dataset
├── data/                   # demo data (see data/README.md)
├── docs/                   # live dashboard (GitHub Pages) and the Power BI guide
├── examples/               # synthetic bank data generator
├── powerbi/measures.dax    # DAX measures for the Power BI export
├── reports/                # generated reports (committed so you can browse them)
├── sql/churn_kpis.sql      # the KPIs in SQL
└── tests/                  # pytest: config, cleaning, maths, SQL parity, end-to-end on new data;
                            # tests/web: the dashboard's maths checked against the Python report (node --test)
```

## Tests

```bash
python -m pytest
node --test "tests/web/*.test.mjs"    # the dashboard's maths, against the Python results
```

The tests cover config checks, cleaning rules, the campaign maths (checked against a hand calculation), agreement between the SQL and Python results, and an end-to-end run on a dataset the toolkit has never seen: `init`, then `run`, then `score`. GitHub Actions runs them on every push.

## Data

The demo data is IBM's [Telco Customer Churn](https://github.com/IBM/telco-customer-churn-on-icp4d) sample (Apache 2.0). The bank example is simulated. See [`data/README.md`](data/README.md).

## Author

**Ali Negm**, BI analyst with a finance background (BBA in Business Intelligence, ESLSCA Business School, Cairo).
