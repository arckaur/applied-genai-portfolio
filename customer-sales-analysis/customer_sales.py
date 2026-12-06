"""Summarize customer purchases using Python collections."""

import csv
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path


def classify_customer(spending):
    if spending > 5000:
        return "VIP Customer"
    elif spending > 0:
        return "Standard Customer"
    elif spending < 0:
        raise ValueError("Spending cannot be negative")
    else:
        return "Inactive Account"

def count_products(customer_details):
    product_count = {}
    for _, product, _, _ in customer_details:
        product_count[product] = product_count.get(product, 0) + 1
    return product_count


def find_buyers_of_both(customer_category, first_category, second_category):
    first_category_buyers = {name for name, categories in customer_category.items() if first_category in categories}
    second_category_buyers = {name for name, categories in customer_category.items() if second_category in categories}
    return first_category_buyers & second_category_buyers

def calculate_category_revenue(customer_details):
    category_revenue={}
    for customer, product, price, category in customer_details:
        category_revenue[category] = category_revenue.get(category, 0) + price
    return category_revenue

def calculate_customer_spending(customer_names, customer_details):
    customer_spending = {name: 0 for name in customer_names}
    for name, product, price, category in customer_details:
        if name not in customer_spending:
            raise ValueError(f"Unknown customer: {name}")
        customer_spending[name] += price
    return customer_spending

def load_sales_data(data_dir):
    """Read the customer roster and purchase rows from CSV files."""
    with (data_dir / "customers.csv").open(newline="", encoding="utf-8-sig") as file:
        customers = [row["customer_id"].strip() for row in csv.DictReader(file)]
    if "" in customers or len(customers) != len(set(customers)):
        raise ValueError("Customer IDs must be nonblank and unique.")

    orders = []
    with (data_dir / "orders.csv").open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        for row in reader:
            try:
                price = Decimal(row["price"])
                if not price.is_finite() or price <= 0 or price != price.quantize(Decimal("0.01")):
                    raise ValueError
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValueError(
                    f"orders.csv line {reader.line_num}: expected a positive price in whole cents."
                ) from exc
            orders.append((row["customer_id"], row["product"], price, row["category"]))
    return customers, orders


def print_report(customers, orders):
    spending = calculate_customer_spending(customers, orders)
    product_counts = count_products(orders)
    revenue = calculate_category_revenue(orders)
    categories = {name: set() for name in customers}
    buyers = set()
    for name, _, _, category in orders:
        buyers.add(name)
        categories[name].add(category)
    inactive = {name for name, amount in spending.items()
                if classify_customer(amount) == "Inactive Account"}
    total = sum(revenue.values())
    checks = {
        "Product counts match order count": sum(product_counts.values()) == len(orders),
        "Category revenue matches customer spending exactly": total == sum(spending.values()),
        "Customers without orders match inactive accounts": inactive == set(customers) - buyers,
    }
    print(f"Customer sales report: {len(orders):,} orders, {len(customers):,} customers")
    print(f"Total revenue: {total:,.2f}")
    for label, count in sorted(Counter(map(classify_customer, spending.values())).items()):
        print(f"{label}: {count:,}")
    print("Top products by purchase count:")
    for product, count in sorted(product_counts.items(), key=lambda item: (-item[1], item[0]))[:5]:
        print(f"  {product}: {count:,}")
    print("Revenue by category:")
    for category, amount in sorted(revenue.items(), key=lambda item: (-item[1], item[0])):
        print(f"  {category}: {amount:,.2f}")
    print(f"Customers shopping across categories: {sum(len(items) > 1 for items in categories.values()):,}")
    print(f"Customers buying foodgrains and dairy: {len(find_buyers_of_both(categories, 'foodgrains', 'dairy')):,}")
    for label, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}: {label}")
    return all(checks.values())


def main():
    data_dir = Path(__file__).resolve().parent / "data"
    try:
        customers, orders = load_sales_data(data_dir)
        return 0 if print_report(customers, orders) else 1
    except (OSError, csv.Error, KeyError, ValueError) as exc:
        print(f"Could not analyze sales data: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
