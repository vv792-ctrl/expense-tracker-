import csv
import os
from datetime import datetime
import matplotlib.pyplot as plt
import streamlit as st

DATA_FILE = "finance_data.csv"
BUDGET_FILE = "budgets.csv"

st.set_page_config(
    page_title="Personal Finance Tracker",
    page_icon="💰",
    layout="wide",
)

def initialize_files():
    if not os.path.exists(DATA_FILE):
        with open(DATA_FILE, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["ID", "Date", "Type", "Category", "Description", "Amount"])

    if not os.path.exists(BUDGET_FILE):
        with open(BUDGET_FILE, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Category", "Monthly_Limit"])

def load_transactions():
    initialize_files()
    transactions = []
    try:
        with open(DATA_FILE, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    row["ID"] = int(row["ID"])
                    row["Amount"] = float(row["Amount"])
                    transactions.append(row)
                except (ValueError, KeyError):
                    continue
    except Exception as e:
        st.error(f"Error loading transaction data: {e}")
    return transactions

def load_budgets():
    initialize_files()
    budgets = {}
    try:
        with open(BUDGET_FILE, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    budgets[row["Category"].capitalize()] = float(row["Monthly_Limit"])
                except (ValueError, KeyError):
                    continue
    except Exception as e:
        st.error(f"Error loading budget data: {e}")
    return budgets

initialize_files()

st.title("💰 Personal Finance & Expense Tracker")

st.sidebar.title("Navigation")
menu_option = st.sidebar.radio(
    "Go to",
    [
        "Dashboard & Ledger",
        "Add Transaction",
        "Budget Limits",
        "Monthly Analysis & Charts",
    ],
)

if menu_option == "Dashboard & Ledger":
    st.header("📊 Financial Dashboard")
    transactions = load_transactions()

    if not transactions:
        st.info("No financial records found. Add a transaction to get started!")
    else:
        total_income = sum(t["Amount"] for t in transactions if t["Type"] == "Income")
        total_expense = sum(t["Amount"] for t in transactions if t["Type"] == "Expense")
        net_savings = total_income - total_expense
        savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0.0

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total Income", f"${total_income:,.2f}")
        col2.metric("Total Expenses", f"${total_expense:,.2f}")
        col3.metric("Net Balance", f"${net_savings:,.2f}")
        col4.metric("Savings Rate", f"{savings_rate:.1f}%")

        st.subheader("Transaction History")
        sorted_tx = sorted(transactions, key=lambda x: x["Date"], reverse=True)
        st.dataframe(sorted_tx, use_container_width=True)

elif menu_option == "Add Transaction":
    st.header("➕ Log Income or Expense")
    with st.form("transaction_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            entry_type = st.selectbox("Type", ["Expense", "Income"])
            description = st.text_input("Description", placeholder="e.g., Groceries, Rent")
            category = st.text_input("Category", placeholder="e.g., Food, Housing, Transport")
        with col2:
            amount = st.number_input("Amount ($)", min_value=0.01, step=1.00, format="%.2f")
            tx_date = st.date_input("Date", value=datetime.now())

        submit = st.form_submit_button("Save Transaction")

    if submit:
        desc_clean = description.strip() if description.strip() else "Uncategorized"
        cat_clean = category.strip().capitalize() if category.strip() else "General"
        date_str = tx_date.strftime("%Y-%m-%d")

        transactions = load_transactions()
        next_id = max([t["ID"] for t in transactions], default=0) + 1

        try:
            with open(DATA_FILE, mode="a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([next_id, date_str, entry_type, cat_clean, desc_clean, f"{amount:.2f}"])
            st.success(f"Successfully recorded {entry_type}: **{desc_clean}** (${amount:.2f})")
        except Exception as e:
            st.error(f"Failed to save entry: {e}")

elif menu_option == "Budget Limits":
    st.header("🎯 Category Budget Limits")
    col1, col2 = st.columns([1, 1])
    with col1:
        st.subheader("Set or Update Budget")
        with st.form("budget_form"):
            category = st.text_input("Category", placeholder="e.g., Food, Shopping")
            limit = st.number_input("Monthly Budget Cap ($)", min_value=1.00, step=10.00, format="%.2f")
            budget_submit = st.form_submit_button("Save Budget Limit")

        if budget_submit:
            if not category.strip():
                st.error("Category cannot be empty.")
            else:
                cat_clean = category.strip().capitalize()
                budgets = load_budgets()
                budgets[cat_clean] = limit
                try:
                    with open(BUDGET_FILE, mode="w", newline="", encoding="utf-8") as f:
                        writer = csv.writer(f)
                        writer.writerow(["Category", "Monthly_Limit"])
                        for cat, lim in budgets.items():
                            writer.writerow([cat, f"{lim:.2f}"])
                    st.success(f"Budget set for **{cat_clean}**: ${limit:.2f}/month")
                except Exception as e:
                    st.error(f"Failed to update budget: {e}")

    with col2:
        st.subheader("Current Budgets")
        budgets = load_budgets()
        if budgets:
            budget_data = [{"Category": cat, "Monthly Limit ($)": f"${lim:.2f}"} for cat, lim in budgets.items()]
            st.table(budget_data)
        else:
            st.info("No budget caps defined yet.")

elif menu_option == "Monthly Analysis & Charts":
    st.header("📈 Monthly Analysis & Visuals")
    selected_month = st.text_input("Enter Month (YYYY-MM)", value=datetime.now().strftime("%Y-%m"))
    transactions = load_transactions()
    filtered = [t for t in transactions if t["Date"].startswith(selected_month)]

    if not filtered:
        st.warning(f"No transactions found for month: {selected_month}")
    else:
        total_income = sum(t["Amount"] for t in filtered if t["Type"] == "Income")
        total_expense = sum(t["Amount"] for t in filtered if t["Type"] == "Expense")
        net_cash_flow = total_income - total_expense
        savings_rate = (net_cash_flow / total_income * 100) if total_income > 0 else 0.0

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Monthly Income", f"${total_income:,.2f}")
        col2.metric("Monthly Expenses", f"${total_expense:,.2f}")
        col3.metric("Net Cash Flow", f"${net_cash_flow:,.2f}")
        col4.metric("Savings Rate", f"{savings_rate:.1f}%")

        st.divider()

        expense_txs = [t for t in filtered if t["Type"] == "Expense"]
        if expense_txs:
            categories = {}
            for t in expense_txs:
                cat = t["Category"]
                categories[cat] = categories.get(cat, 0.0) + t["Amount"]

            col_left, col_right = st.columns([1, 1])
            with col_left:
                st.subheader("Spending Breakdown")
                breakdown_data = [{"Category": cat, "Spent ($)": f"${spent:.2f}"} for cat, spent in categories.items()]
                st.dataframe(breakdown_data, use_container_width=True)

            with col_right:
                st.subheader("Expense Distribution")
                fig, ax = plt.subplots(figsize=(6, 6))
                ax.pie(list(categories.values()), labels=list(categories.keys()), autopct="%1.1f%%", startangle=140)
                st.pyplot(fig)
