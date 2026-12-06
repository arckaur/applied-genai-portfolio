# Analyzing Customer Orders Using Python

Analyze 10,000 sample purchases from a fixed dataset. The report shows customer spending classifications, popular products, category revenue, and cross-category shopping.

Run from this project folder with Python 3. No third-party packages are required.

```bash
python3 customer_sales.py
python3 -m unittest -v test_customer_sales.py
```

Keep [orders.csv](data/orders.csv) and [customers.csv](data/customers.csv) in `data/` beside the script. The order file contains one row per purchase. The customer roster lists all 1,000 IDs, including customers who placed no orders. The dataset is synthetic and supplied as fixed input.

Open the CSVs in Excel or another spreadsheet app to check the report independently:

| Metric | Spreadsheet check | Expected result |
| --- | --- | ---: |
| Rice purchases | Count order rows where product is rice | 2,484 |
| Electronics revenue | Sum price where category is electronics | 1,331,642.50 |
| Inactive customers | Count roster IDs absent from the order file | 100 |

The report uses exact decimal arithmetic for prices. Revenue is the sum of purchase prices; calculating profit would also require cost data.

## Problem Statement

An e-commerce company wants to understand what customers buy and how spending
varies across product categories. Use Python’s built-in data structures to
classify customers by total spending, identify the most frequently purchased
products, and analyze purchasing patterns across categories. Present the
findings in a report that can inform marketing and inventory decisions.
