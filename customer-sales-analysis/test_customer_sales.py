import unittest
from customer_sales import count_products, find_buyers_of_both, calculate_category_revenue, classify_customer, calculate_customer_spending
class TestFindBuyersOfBoth(unittest.TestCase):
    customer_category = {
                "Sam": {"foodgrains", "dairy"},
                "Ian": {"foodgrains"},
                "Lily": {"dairy"},
                "Tam": {"meat"},
                "Tom": set()
            }
    def test_find_common(self):
        self.assertEqual(find_buyers_of_both(self.customer_category, "foodgrains", "dairy"), {"Sam"})
    def test_no_common_buyers(self):
        self.assertEqual(find_buyers_of_both(self.customer_category, "foodgrains", "meat"), set())
        self.assertEqual(find_buyers_of_both(self.customer_category, "dairy", "meat"), set())
        self.assertEqual(find_buyers_of_both(self.customer_category, "foodgrains", "nonexistent"), set())

class TestCountProducts(unittest.TestCase):
    purchases = [
            ("Sam", "rice", 50.00, "foodgrains"),
            ("Ian", "rice", 60.00, "foodgrains"),
            ("Sam", "milk", 40.00, "dairy"),
        ]
    def test_count_products(self):
        self.assertEqual(count_products(self.purchases), {'rice': 2, 'milk': 1})
    def test_count_products_empty(self):
        self.assertEqual(count_products([]), {})

class TestCategoryRevenue(unittest.TestCase):
    purchases = [
            ("Sam", "rice", 50.00, "foodgrains"),
            ("Ian", "rice", 60.00, "foodgrains"),
            ("Sam", "milk", 40.00, "dairy"),
        ]
    def test_calculate_category_revenue(self):
        self.assertEqual(calculate_category_revenue(self.purchases), {'foodgrains': 110.0, 'dairy': 40.0})
    def test_calculate_category_revenue_empty(self):
        self.assertEqual(calculate_category_revenue([]), {})

class TestClassifyCustomer(unittest.TestCase):
    def test_classify_customer_vip(self):
        self.assertEqual(classify_customer(6000), "VIP Customer")
    def test_classify_customer_standard(self):
        self.assertEqual(classify_customer(5000), "Standard Customer")
        self.assertEqual(classify_customer(100), "Standard Customer")
    def test_classify_customer_negative(self):
        with self.assertRaises(ValueError):
            classify_customer(-100)
    def test_classify_customer_inactive(self):
        self.assertEqual(classify_customer(0), "Inactive Account")

class TestCalculateCustomerSpending(unittest.TestCase):
    customer_names = ["Sam", "Ian", "Lily"]
    purchases = [
            ("Sam", "rice", 50.00, "foodgrains"),
            ("Ian", "rice", 60.00, "foodgrains"),
            ("Sam", "milk", 40.00, "dairy")
        ]
    def test_calculate_customer_spending(self):
        expected_spending = {"Sam": 90.00, "Ian": 60.00, "Lily": 0.00}
        self.assertEqual(calculate_customer_spending(self.customer_names, self.purchases), expected_spending)
    def test_calculate_customer_spending_empty(self):
        expected_spending = {"Sam": 0.00, "Ian": 0.00, "Lily": 0.00}
        self.assertEqual(calculate_customer_spending(self.customer_names, []), expected_spending)
    def test_purchases_without_registered_customers_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown customer: Sam"):
            calculate_customer_spending([], self.purchases)

    def test_customer_and_category_totals_reconcile(self):
        spending = calculate_customer_spending(self.customer_names, self.purchases)
        revenue = calculate_category_revenue(self.purchases)
        self.assertEqual(sum(spending.values()), 150.0)
        self.assertEqual(sum(revenue.values()), 150.0)


if __name__ == "__main__":
    unittest.main()
