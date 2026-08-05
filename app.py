import csv
import os
import io
import shutil
from datetime import datetime, timedelta

import matplotlib.pyplot as plt
import streamlit as st

# ==========================================
# CONSTANTS & FILE PATHS
# ==========================================
DATA_FILE = "finance_data.csv"
BUDGET_FILE = "budgets.csv"
RECURRING_FILE = "recurring.csv"
SETTINGS_FILE = "settings.csv"

CURRENCY_SYMBOLS = {
    "USD": "$", "INR": "₹", "EUR": "€", "GBP": "£",
    "JPY": "¥", "AUD": "A$", "CAD": "C$",
}

DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

st.set_page_config(page_title="Personal Finance Tracker", layout="wide")


# ==========================================
# LOW-LEVEL FILE HELPERS (atomic writes)
# ==========================================
def atomic_write_csv(filepath, header, rows):
    """Write a CSV atomically (temp file + rename) so a crash mid-write can't corrupt data."""
    tmp_path = filepath + ".tmp"
    with open(tmp_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    shutil.move(tmp_path, filepath)


def is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year, month):
    if month == 2 and is_leap(year):
        return 29
    return DAYS_IN_MONTH[month - 1]


def add_interval(date_obj, frequency):
    """Advance a date by one recurrence interval, handling month/year edge cases."""
    if frequency == "Weekly":
        return date_obj + timedelta(weeks=1)
    if frequency == "Monthly":
        month = date_obj.month + 1
        year = date_obj.year + (month - 1) // 12
        month = ((month - 1) % 12) + 1
        day = min(date_obj.day, days_in_month(year, month))
        return date_obj.replace(year=year, month=month, day=day)
    if frequency == "Yearly":
        try:
            return date_obj.replace(year=date_obj.year + 1)
        except ValueError:  # Feb 29 on a non-leap year
            return date_obj.replace(year=date_obj.year + 1, day=28)
    return date_obj


def parse_date_safe(date_str):
    """Never let a malformed date crash the app."""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


# ==========================================
# FILE INITIALIZATION
# ==========================================
def initialize_files():
    if not os.path.exists(DATA_FILE):
        atomic_write_csv(DATA_FILE, ["ID", "Date", "Type", "Category", "Description", "Amount"], [])

    if not os.path.exists(BUDGET_FILE):
        atomic_write_csv(BUDGET_FILE, ["Category", "Monthly_Limit"], [])

    if not os.path.exists(RECURRING_FILE):
        atomic_write_csv(
            RECURRING_FILE,
            ["RuleID", "Category", "Description", "Amount", "Type", "Frequency", "NextDueDate"],
            [],
        )

    if not os.path.exists(SETTINGS_FILE):
        atomic_write_csv(
            SETTINGS_FILE,
            ["Currency", "StartingBalance", "Theme", "BudgetRollover"],
            [["USD", "0.00", "Light", "Off"]],
        )


# ==========================================
# LOADERS (cached, with validation warnings returned rather than side-effected)
# ==========================================
@st.cache_data
def load_transactions():
    initialize_files()
    transactions = []
    skipped = 0
    with open(DATA_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                row["ID"] = int(row["ID"])
                row["Amount"] = float(row["Amount"])
                if parse_date_safe(row["Date"]) is None:
                    skipped += 1
                    continue
                if row["Type"] not in ("Income", "Expense"):
                    skipped += 1
                    continue
                transactions.append(row)
            except (ValueError, KeyError, TypeError):
                skipped += 1
                continue
    return transactions, skipped


@st.cache_data
def load_budgets():
    initialize_files()
    budgets = {}
    with open(BUDGET_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                budgets[row["Category"].strip().title()] = float(row["Monthly_Limit"])
            except (ValueError, KeyError, TypeError):
                continue
    return budgets


@st.cache_data
def load_recurring():
    initialize_files()
    rules = []
    with open(RECURRING_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                row["RuleID"] = int(row["RuleID"])
                row["Amount"] = float(row["Amount"])
                rules.append(row)
            except (ValueError, KeyError, TypeError):
                continue
    return rules


@st.cache_data
def load_settings():
    initialize_files()
    with open(SETTINGS_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                return {
                    "Currency": row.get("Currency", "USD"),
                    "StartingBalance": float(row.get("StartingBalance", 0.0)),
                    "Theme": row.get("Theme", "Light"),
                    "BudgetRollover": row.get("BudgetRollover", "Off"),
                }
            except (ValueError, TypeError):
                continue
    return {"Currency": "USD", "StartingBalance": 0.0, "Theme": "Light", "BudgetRollover": "Off"}


def save_settings(settings):
    atomic_write_csv(
        SETTINGS_FILE,
        ["Currency", "StartingBalance", "Theme", "BudgetRollover"],
        [[settings["Currency"], f'{settings["StartingBalance"]:.2f}', settings["Theme"], settings["BudgetRollover"]]],
    )
    st.cache_data.clear()


def save_transactions(transactions):
    rows = [[t["ID"], t["Date"], t["Type"], t["Category"], t["Description"], f'{t["Amount"]:.2f}'] for t in transactions]
    atomic_write_csv(DATA_FILE, ["ID", "Date", "Type", "Category", "Description", "Amount"], rows)
    st.cache_data.clear()


def save_budgets(budgets):
    rows = [[cat, f"{lim:.2f}"] for cat, lim in budgets.items()]
    atomic_write_csv(BUDGET_FILE, ["Category", "Monthly_Limit"], rows)
    st.cache_data.clear()


def save_recurring(rules):
    rows = [
        [r["RuleID"], r["Category"], r["Description"], f'{r["Amount"]:.2f}', r["Type"], r["Frequency"], r["NextDueDate"]]
        for r in rules
    ]
    atomic_write_csv(RECURRING_FILE, ["RuleID", "Category", "Description", "Amount", "Type", "Frequency", "NextDueDate"], rows)
    st.cache_data.clear()


def next_transaction_id(transactions):
    return max([t["ID"] for t in transactions], default=0) + 1


# ==========================================
# RECURRING TRANSACTIONS: AUTO-PROCESSING
# ==========================================
def process_due_recurring_transactions():
    """Generate any recurring transactions that have come due, once per session."""
    if st.session_state.get("recurring_processed"):
        return

    transactions, _ = load_transactions()
    rules = load_recurring()
    today = datetime.now().date()
    changed = False
    next_id = next_transaction_id(transactions)

    for rule in rules:
        due_date = parse_date_safe(rule["NextDueDate"])
        if due_date is None:
            continue
        # Catch up on any missed periods, safety-capped to avoid runaway loops
        guard = 0
        while due_date <= today and guard < 500:
            transactions.append({
                "ID": next_id,
                "Date": due_date.strftime("%Y-%m-%d"),
                "Type": rule["Type"],
                "Category": rule["Category"],
                "Description": f'{rule["Description"]} (auto-recurring)',
                "Amount": rule["Amount"],
            })
            next_id += 1
            due_date = add_interval(due_date, rule["Frequency"])
            changed = True
            guard += 1
        rule["NextDueDate"] = due_date.strftime("%Y-%m-%d")

    if changed:
        save_transactions(transactions)
        save_recurring(rules)

    st.session_state["recurring_processed"] = True


# ==========================================
# BUDGET ROLLOVER
# ==========================================
def month_key(date_obj):
    return date_obj.strftime("%Y-%m")


def month_range(start_month, end_month):
    """Inclusive list of 'YYYY-MM' strings from start to end."""
    months = []
    y, m = int(start_month[:4]), int(start_month[5:7])
    end_y, end_m = int(end_month[:4]), int(end_month[5:7])
    while (y, m) <= (end_y, end_m):
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return months


def get_effective_budget(category, target_month, base_cap, transactions, rollover_enabled):
    """Base cap, optionally increased by unused budget carried over from prior months."""
    if base_cap is None:
        return None
    if not rollover_enabled:
        return base_cap

    valid_dates = [parse_date_safe(t["Date"]) for t in transactions if parse_date_safe(t["Date"])]
    if not valid_dates:
        return base_cap

    first_month = month_key(min(valid_dates))
    if first_month >= target_month:
        return base_cap

    months_before_target = month_range(first_month, target_month)[:-1]
    rollover_balance = 0.0
    for m in months_before_target:
        spent = sum(
            t["Amount"] for t in transactions
            if t["Type"] == "Expense" and t["Category"] == category and t["Date"].startswith(m)
        )
        effective_cap = base_cap + rollover_balance
        unused = effective_cap - spent
        rollover_balance = max(unused, 0.0)  # overspending doesn't create negative carry-forward debt

    return base_cap + rollover_balance


# ==========================================
# FORMATTING HELPERS
# ==========================================
def fmt(amount, currency_symbol):
    return f"{currency_symbol}{amount:,.2f}"


def apply_theme(theme):
    if theme == "Dark":
        st.markdown(
            """
            <style>
            .stApp { background-color: #0e1117; color: #e6e6e6; }
            [data-testid="stSidebar"] { background-color: #161a23; }
            .stMetric { background-color: #1c212c; border-radius: 8px; padding: 8px; }
            </style>
            """,
            unsafe_allow_html=True,
        )


# ==========================================
# APP START
# ==========================================
initialize_files()
settings = load_settings()
apply_theme(settings["Theme"])
process_due_recurring_transactions()

currency_symbol = CURRENCY_SYMBOLS.get(settings["Currency"], "$")
rollover_enabled = settings["BudgetRollover"] == "On"

st.title("Personal Finance & Expense Tracker")
st.markdown("Track income, manage category budgets, filter and search, and analyze spending patterns over time.")

st.sidebar.title("Navigation")
menu_option = st.sidebar.radio(
    "Go to",
    [
        "Dashboard & Ledger",
        "Add Transaction shreya is very deserving",
        "Recurring Transactions",
        "Budget Limits",
        "Monthly Analysis & Charts",
        "Trends & Net Worth",
        "Settings",
    ],
)


# ==========================================
# OPTION 1: DASHBOARD & LEDGER
# ==========================================
if menu_option == "Dashboard & Ledger":
    st.header("Financial Dashboard")

    transactions, skipped = load_transactions()
    if skipped:
        st.warning(f"{skipped} row(s) in the data file were skipped due to invalid or missing values.")

    if not transactions:
        st.info("No financial records found. Add a transaction from the sidebar to get started.")
    else:
        valid_dated_tx = [t for t in transactions if parse_date_safe(t["Date"])]
        all_dates = [parse_date_safe(t["Date"]) for t in valid_dated_tx]
        min_date, max_date = min(all_dates), max(all_dates)

        st.subheader("Filter & Search")
        col_date1, col_date2, col_type, col_search = st.columns([1, 1, 1, 2])
        with col_date1:
            start_date = st.date_input("Start Date", value=min_date)
        with col_date2:
            end_date = st.date_input("End Date", value=max_date)
        with col_type:
            type_filter = st.selectbox("Type", ["All", "Income", "Expense"])
        with col_search:
            search_term = st.text_input("Search description or category", placeholder="e.g., groceries")

        categories_available = sorted({t["Category"] for t in transactions})
        category_filter = st.multiselect("Filter by category", categories_available)

        if start_date > end_date:
            st.error("Start Date must be on or before End Date.")
            filtered_tx = []
        else:
            filtered_tx = [t for t in valid_dated_tx if start_date <= parse_date_safe(t["Date"]) <= end_date]
            if type_filter != "All":
                filtered_tx = [t for t in filtered_tx if t["Type"] == type_filter]
            if category_filter:
                filtered_tx = [t for t in filtered_tx if t["Category"] in category_filter]
            if search_term.strip():
                term = search_term.strip().lower()
                filtered_tx = [
                    t for t in filtered_tx
                    if term in t["Description"].lower() or term in t["Category"].lower()
                ]

        st.divider()

        if not filtered_tx:
            st.warning("No transactions match the current filters.")
        else:
            total_income = sum(t["Amount"] for t in filtered_tx if t["Type"] == "Income")
            total_expense = sum(t["Amount"] for t in filtered_tx if t["Type"] == "Expense")
            net_savings = total_income - total_expense
            savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0.0

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total Income", fmt(total_income, currency_symbol))
            col2.metric("Total Expenses", fmt(total_expense, currency_symbol))
            col3.metric("Net Balance", fmt(net_savings, currency_symbol))
            col4.metric("Savings Rate", f"{savings_rate:.1f}%")

            st.subheader("Transaction History")
            sorted_tx = sorted(filtered_tx, key=lambda x: x["Date"], reverse=True)

            # Export filtered results
            export_buffer = io.StringIO()
            writer = csv.writer(export_buffer)
            writer.writerow(["ID", "Date", "Type", "Category", "Description", "Amount"])
            for t in sorted_tx:
                writer.writerow([t["ID"], t["Date"], t["Type"], t["Category"], t["Description"], f'{t["Amount"]:.2f}'])
            st.download_button(
                "Download filtered results as CSV",
                data=export_buffer.getvalue(),
                file_name=f"transactions_{start_date}_{end_date}.csv",
                mime="text/csv",
            )

            st.dataframe(sorted_tx, use_container_width=True)

            st.divider()
            st.subheader("Edit or Delete a Transaction")
            edit_id = st.selectbox(
                "Select a transaction (by ID)",
                options=[t["ID"] for t in sorted_tx],
                format_func=lambda i: f'ID {i}: {next(t["Description"] for t in sorted_tx if t["ID"] == i)}',
            )
            target = next(t for t in transactions if t["ID"] == edit_id)

            with st.form("edit_form"):
                col1, col2 = st.columns(2)
                with col1:
                    e_type = st.selectbox("Type", ["Expense", "Income"], index=0 if target["Type"] == "Expense" else 1)
                    e_desc = st.text_input("Description", value=target["Description"])
                    e_cat = st.text_input("Category", value=target["Category"])
                with col2:
                    e_amount = st.number_input("Amount", min_value=0.01, value=float(target["Amount"]), step=1.00, format="%.2f")
                    e_date = st.date_input("Date", value=parse_date_safe(target["Date"]) or datetime.now().date())

                col_save, col_delete = st.columns(2)
                save_click = col_save.form_submit_button("Save Changes")
                delete_click = col_delete.form_submit_button("Delete Transaction", type="secondary")

            if save_click:
                target["Type"] = e_type
                target["Description"] = e_desc.strip() or "Uncategorized"
                target["Category"] = e_cat.strip().title() or "General"
                target["Amount"] = e_amount
                target["Date"] = e_date.strftime("%Y-%m-%d")
                save_transactions(transactions)
                st.success("Transaction updated.")
                st.rerun()

            if delete_click:
                remaining = [t for t in transactions if t["ID"] != edit_id]
                save_transactions(remaining)
                st.success("Transaction deleted.")
                st.rerun()


# ==========================================
# OPTION 2: ADD TRANSACTION
# ==========================================
elif menu_option == "Add Transaction":
    st.header("Log Income or Expense")

    with st.form("transaction_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            entry_type = st.selectbox("Type", ["Expense", "Income"])
            description = st.text_input("Description", placeholder="e.g., Groceries, Monthly Salary")
            category = st.text_input("Category", placeholder="e.g., Food, Rent, Salary, Transport")
        with col2:
            amount = st.number_input(f"Amount ({currency_symbol})", min_value=0.01, step=1.00, format="%.2f")
            tx_date = st.date_input("Date", value=datetime.now())

        submit = st.form_submit_button("Save Transaction")

    if submit:
        desc_clean = description.strip() if description.strip() else "Uncategorized"
        cat_clean = category.strip().title() if category.strip() else "General"
        date_str = tx_date.strftime("%Y-%m-%d")

        transactions, _ = load_transactions()
        new_id = next_transaction_id(transactions)
        transactions.append({
            "ID": new_id, "Date": date_str, "Type": entry_type,
            "Category": cat_clean, "Description": desc_clean, "Amount": amount,
        })
        save_transactions(transactions)
        st.success(f"Successfully recorded {entry_type}: **{desc_clean}** ({fmt(amount, currency_symbol)}) on {date_str}")


# ==========================================
# OPTION 3: RECURRING TRANSACTIONS
# ==========================================
elif menu_option == "Recurring Transactions":
    st.header("Recurring Transactions")
    st.caption("Rules here auto-generate transactions once their due date arrives (checked each time you open the app).")

    rules = load_recurring()

    st.subheader("Add a Recurring Rule")
    with st.form("recurring_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        with col1:
            r_type = st.selectbox("Type", ["Expense", "Income"])
            r_desc = st.text_input("Description", placeholder="e.g., Rent, Netflix, Salary")
            r_cat = st.text_input("Category", placeholder="e.g., Housing, Subscriptions")
        with col2:
            r_amount = st.number_input(f"Amount ({currency_symbol})", min_value=0.01, step=1.00, format="%.2f")
            r_freq = st.selectbox("Frequency", ["Weekly", "Monthly", "Yearly"])
            r_start = st.date_input("First Due Date", value=datetime.now())

        r_submit = st.form_submit_button("Save Recurring Rule")

    if r_submit:
        new_rule_id = max([r["RuleID"] for r in rules], default=0) + 1
        rules.append({
            "RuleID": new_rule_id,
            "Category": r_cat.strip().title() or "General",
            "Description": r_desc.strip() or "Uncategorized",
            "Amount": r_amount,
            "Type": r_type,
            "Frequency": r_freq,
            "NextDueDate": r_start.strftime("%Y-%m-%d"),
        })
        save_recurring(rules)
        st.success("Recurring rule saved. It will be applied automatically once due.")
        st.rerun()

    st.divider()
    st.subheader("Existing Rules")
    if not rules:
        st.info("No recurring rules set up yet.")
    else:
        for r in rules:
            col1, col2, col3, col4, col5, col6 = st.columns([2, 2, 1, 1, 1, 1])
            col1.write(f'**{r["Description"]}**')
            col2.write(r["Category"])
            col3.write(f'{r["Type"]}')
            col4.write(fmt(r["Amount"], currency_symbol))
            col5.write(f'{r["Frequency"]} — next: {r["NextDueDate"]}')
            if col6.button("Delete", key=f'del_rule_{r["RuleID"]}'):
                rules = [x for x in rules if x["RuleID"] != r["RuleID"]]
                save_recurring(rules)
                st.rerun()


# ==========================================
# OPTION 4: BUDGET LIMITS
# ==========================================
elif menu_option == "Budget Limits":
    st.header("Category Budget Limits")
    if rollover_enabled:
        st.caption("Budget rollover is ON — unused budget from prior months carries forward (see Settings to change).")

    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("Set or Update Budget")
        with st.form("budget_form"):
            category = st.text_input("Category", placeholder="e.g., Food, Shopping")
            limit = st.number_input(f"Monthly Budget Cap ({currency_symbol})", min_value=1.00, step=10.00, format="%.2f")
            budget_submit = st.form_submit_button("Save Budget Limit")

        if budget_submit:
            if not category.strip():
                st.error("Category cannot be empty.")
            else:
                cat_clean = category.strip().title()
                budgets = load_budgets()
                budgets[cat_clean] = limit
                save_budgets(budgets)
                st.success(f"Budget set for **{cat_clean}**: {fmt(limit, currency_symbol)}/month")
                st.rerun()

    with col2:
        st.subheader("Current Budgets")
        budgets = load_budgets()
        if budgets:
            budget_data = [{"Category": cat, "Monthly Limit": fmt(lim, currency_symbol)} for cat, lim in budgets.items()]
            st.table(budget_data)

            del_cat = st.selectbox("Remove a budget", ["-- select --"] + list(budgets.keys()))
            if del_cat != "-- select --" and st.button("Delete Selected Budget"):
                del budgets[del_cat]
                save_budgets(budgets)
                st.rerun()
        else:
            st.info("No budget caps defined yet.")


# ==========================================
# OPTION 5: MONTHLY ANALYSIS & CHARTS
# ==========================================
elif menu_option == "Monthly Analysis & Charts":
    st.header("Monthly Analysis & Visuals")

    selected_month = st.text_input(
        "Enter Month (YYYY-MM)",
        value=datetime.now().strftime("%Y-%m"),
        help="Format: YYYY-MM (e.g., 2026-08)",
    )

    valid_month = len(selected_month) == 7 and selected_month[4] == "-" and selected_month[:4].isdigit() and selected_month[5:].isdigit()
    if not valid_month:
        st.error("Please enter the month in YYYY-MM format.")
    else:
        transactions, skipped = load_transactions()
        if skipped:
            st.warning(f"{skipped} row(s) in the data file were skipped due to invalid or missing values.")

        filtered = [t for t in transactions if t["Date"].startswith(selected_month)]

        if not filtered:
            st.warning(f"No transactions found for month: {selected_month}")
        else:
            total_income = sum(t["Amount"] for t in filtered if t["Type"] == "Income")
            total_expense = sum(t["Amount"] for t in filtered if t["Type"] == "Expense")
            net_cash_flow = total_income - total_expense
            savings_rate = (net_cash_flow / total_income * 100) if total_income > 0 else 0.0

            st.subheader(f"Summary for {selected_month}")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Monthly Income", fmt(total_income, currency_symbol))
            col2.metric("Monthly Expenses", fmt(total_expense, currency_symbol))
            col3.metric("Net Cash Flow", fmt(net_cash_flow, currency_symbol))
            col4.metric("Savings Rate", f"{savings_rate:.1f}%")

            st.divider()

            expense_txs = [t for t in filtered if t["Type"] == "Expense"]

            if not expense_txs:
                st.info("No expenses recorded for this month.")
            else:
                categories = {}
                for t in expense_txs:
                    cat = t["Category"]
                    categories[cat] = categories.get(cat, 0.0) + t["Amount"]

                budgets = load_budgets()

                col_left, col_right = st.columns([1, 1])

                with col_left:
                    st.subheader("Budget Exhaustion Tracker")
                    for cat, spent in categories.items():
                        base_cap = budgets.get(cat)
                        cap = get_effective_budget(cat, selected_month, base_cap, transactions, rollover_enabled)
                        if cap is not None:
                            pct = min(spent / cap, 1.0) if cap > 0 else 1.0
                            actual_pct = (spent / cap * 100) if cap > 0 else 0.0

                            rollover_note = " (incl. rollover)" if rollover_enabled and base_cap is not None and cap != base_cap else ""
                            st.write(f"**{cat}**: {fmt(spent, currency_symbol)} of {fmt(cap, currency_symbol)}{rollover_note} ({actual_pct:.1f}%)")
                            st.progress(pct)

                            if spent > cap:
                                st.caption(f"Status: EXCEEDED by {fmt(spent - cap, currency_symbol)}")
                            elif actual_pct >= 85.0:
                                st.caption("Status: WARNING (Nearing budget limit)")
                            else:
                                st.caption("Status: OK")
                            st.write("")
                        else:
                            st.write(f"**{cat}**: {fmt(spent, currency_symbol)} (No budget cap set)")
                            st.write("")

                with col_right:
                    st.subheader("Expense Distribution")
                    labels = list(categories.keys())
                    amounts = list(categories.values())

                    fig, ax = plt.subplots(figsize=(6, 6))
                    ax.pie(amounts, labels=labels, autopct="%1.1f%%", startangle=140)
                    ax.set_title(f"Expenses for {selected_month}")
                    st.pyplot(fig)


# ==========================================
# OPTION 6: TRENDS & NET WORTH
# ==========================================
elif menu_option == "Trends & Net Worth":
    st.header("Trends & Net Worth")

    transactions, skipped = load_transactions()
    if skipped:
        st.warning(f"{skipped} row(s) in the data file were skipped due to invalid or missing values.")

    valid_tx = [t for t in transactions if parse_date_safe(t["Date"])]

    if not valid_tx:
        st.info("Add some transactions first to see trends.")
    else:
        all_months = sorted({t["Date"][:7] for t in valid_tx})
        monthly_income = []
        monthly_expense = []
        for m in all_months:
            monthly_income.append(sum(t["Amount"] for t in valid_tx if t["Type"] == "Income" and t["Date"].startswith(m)))
            monthly_expense.append(sum(t["Amount"] for t in valid_tx if t["Type"] == "Expense" and t["Date"].startswith(m)))

        st.subheader("Monthly Income vs. Expenses")
        fig1, ax1 = plt.subplots(figsize=(10, 4))
        x = range(len(all_months))
        ax1.bar([i - 0.2 for i in x], monthly_income, width=0.4, label="Income", color="#4CAF50")
        ax1.bar([i + 0.2 for i in x], monthly_expense, width=0.4, label="Expense", color="#E53935")
        ax1.set_xticks(list(x))
        ax1.set_xticklabels(all_months, rotation=45, ha="right")
        ax1.set_ylabel(f"Amount ({currency_symbol})")
        ax1.legend()
        fig1.tight_layout()
        st.pyplot(fig1)

        st.subheader("Net Worth Over Time")
        st.caption("Starting balance plus cumulative net cash flow month by month (set your starting balance in Settings).")
        cumulative = settings["StartingBalance"]
        net_worth_series = []
        for inc, exp in zip(monthly_income, monthly_expense):
            cumulative += (inc - exp)
            net_worth_series.append(cumulative)

        fig2, ax2 = plt.subplots(figsize=(10, 4))
        ax2.plot(all_months, net_worth_series, marker="o", color="#1E88E5")
        ax2.fill_between(all_months, net_worth_series, alpha=0.15, color="#1E88E5")
        ax2.set_xticks(range(len(all_months)))
        ax2.set_xticklabels(all_months, rotation=45, ha="right")
        ax2.set_ylabel(f"Net Worth ({currency_symbol})")
        ax2.axhline(0, color="gray", linewidth=0.8, linestyle="--")
        fig2.tight_layout()
        st.pyplot(fig2)

        st.metric("Current Net Worth", fmt(net_worth_series[-1], currency_symbol))


# ==========================================
# OPTION 7: SETTINGS
# ==========================================
elif menu_option == "Settings":
    st.header("Settings")

    with st.form("settings_form"):
        currency = st.selectbox(
            "Currency",
            list(CURRENCY_SYMBOLS.keys()),
            index=list(CURRENCY_SYMBOLS.keys()).index(settings["Currency"]) if settings["Currency"] in CURRENCY_SYMBOLS else 0,
        )
        starting_balance = st.number_input(
            "Starting Balance (used for Net Worth calculation)",
            value=float(settings["StartingBalance"]),
            step=100.00,
            format="%.2f",
        )
        theme = st.radio("Theme", ["Light", "Dark"], index=0 if settings["Theme"] == "Light" else 1)
        rollover_toggle = st.radio(
            "Budget Rollover (unused budget carries into next month)",
            ["Off", "On"],
            index=0 if settings["BudgetRollover"] == "Off" else 1,
        )

        settings_submit = st.form_submit_button("Save Settings")

    if settings_submit:
        save_settings({
            "Currency": currency,
            "StartingBalance": starting_balance,
            "Theme": theme,
            "BudgetRollover": rollover_toggle,
        })
        st.success("Settings saved.")
        st.rerun()
