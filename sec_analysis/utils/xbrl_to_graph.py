"""Parse SEC XBRL Company Facts JSON into financial statement graph nodes."""

import json
import os
from typing import Optional


# XBRL tag → property name mapping per statement type
INCOME_STATEMENT_TAGS = {
    "Revenues": "revenue",
    "RevenueFromContractWithCustomerExcludingAssessedTax": "revenue",
    "SalesRevenueNet": "revenue",
    "CostOfRevenue": "cost_of_revenue",
    "CostOfGoodsAndServicesSold": "cost_of_revenue",
    "GrossProfit": "gross_profit",
    "ResearchAndDevelopmentExpense": "rd_expense",
    "SellingGeneralAndAdministrativeExpense": "sga_expense",
    "OperatingIncomeLoss": "operating_income",
    "OperatingExpenses": "operating_expenses",
    "InterestExpense": "interest_expense",
    "IncomeTaxExpenseBenefit": "income_tax",
    "NetIncomeLoss": "net_income",
    "EarningsPerShareBasic": "eps_basic",
    "EarningsPerShareDiluted": "eps_diluted",
}

BALANCE_SHEET_TAGS = {
    "Assets": "total_assets",
    "AssetsCurrent": "current_assets",
    "CashAndCashEquivalentsAtCarryingValue": "cash_and_equivalents",
    "ShortTermInvestments": "short_term_investments",
    "AccountsReceivableNetCurrent": "accounts_receivable",
    "InventoryNet": "inventory",
    "PropertyPlantAndEquipmentNet": "ppe_net",
    "Goodwill": "goodwill",
    "Liabilities": "total_liabilities",
    "LiabilitiesCurrent": "current_liabilities",
    "LongTermDebt": "long_term_debt",
    "LongTermDebtNoncurrent": "long_term_debt",
    "AccountsPayableCurrent": "accounts_payable",
    "StockholdersEquity": "stockholders_equity",
    "RetainedEarningsAccumulatedDeficit": "retained_earnings",
    "CommonStockSharesOutstanding": "shares_outstanding",
}

CASH_FLOW_TAGS = {
    "NetCashProvidedByUsedInOperatingActivities": "operating_cash_flow",
    "NetCashProvidedByUsedInInvestingActivities": "investing_cash_flow",
    "NetCashProvidedByUsedInFinancingActivities": "financing_cash_flow",
    "PaymentsToAcquirePropertyPlantAndEquipment": "capex",
    "DepreciationDepletionAndAmortization": "depreciation",
    "PaymentsOfDividends": "dividends_paid",
    "PaymentsForRepurchaseOfCommonStock": "share_repurchases",
}

COMPANY_NAMES = {
    "AAPL": "appleinc",
    "NVDA": "nvidiacorporation",
    "TSLA": "teslainc",
    "MU": "microntechnology",
    "GOOGL": "alphabetinc",
    "META": "metaplatformsinc",
}


def _get_fact_value(facts: dict, tag: str, frame: str) -> Optional[float]:
    """Get a specific fact value from XBRL data by tag and frame."""
    concept = facts.get("us-gaap", {}).get(tag)
    if not concept:
        return None

    # Try USD first, then shares, then USD/shares
    for unit_type in ["USD", "shares", "USD/shares"]:
        entries = concept.get("units", {}).get(unit_type, [])
        for entry in entries:
            if entry.get("frame") == frame:
                return entry["val"]

    return None


def _find_available_frames(facts: dict) -> list[dict]:
    """Find all available quarterly frames from the data."""
    frames = set()
    for tag_data in facts.get("us-gaap", {}).values():
        for unit_type, entries in tag_data.get("units", {}).items():
            for entry in entries:
                frame = entry.get("frame", "")
                if frame and "Q" in frame and not frame.endswith("I"):
                    # Duration quarterly frame (e.g., CY2024Q4, CY2025Q1)
                    frames.add(frame)

    return sorted(frames)


def _find_available_instant_frames(facts: dict) -> list[str]:
    """Find all available instant frames (balance sheet dates)."""
    frames = set()
    for tag_data in facts.get("us-gaap", {}).values():
        for unit_type, entries in tag_data.get("units", {}).items():
            for entry in entries:
                frame = entry.get("frame", "")
                if frame and frame.endswith("I"):
                    frames.add(frame)

    return sorted(frames)


def _frame_to_period(frame: str) -> dict:
    """Convert frame string to period info."""
    # CY2025Q1 → {"year": 2025, "quarter": 1, "label": "Q1 2025"}
    # CY2025Q1I → instant as of end of Q1 2025
    frame_clean = frame.rstrip("I")
    is_instant = frame.endswith("I")

    year = int(frame_clean[2:6])
    quarter = int(frame_clean[7]) if len(frame_clean) > 6 else 0

    quarter_end_months = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}
    quarter_start_months = {1: "01-01", 2: "04-01", 3: "07-01", 4: "10-01"}

    return {
        "year": year,
        "quarter": quarter,
        "label": f"Q{quarter} {year}" if quarter else str(year),
        "period_end": f"{year}-{quarter_end_months.get(quarter, '12-31')}",
        "period_start": f"{year}-{quarter_start_months.get(quarter, '01-01')}",
        "is_instant": is_instant,
    }


def parse_company_facts(json_path: str, ticker: str) -> list[dict]:
    """Parse XBRL Company Facts JSON into financial statement nodes.

    Returns list of dicts, each representing a financial statement node:
    {
        "ticker": "TSLA",
        "company_name": "tesla, inc.",
        "statement_type": "income_statement",
        "statement_name": "Tesla Q1 2025 Income Statement",
        "node_id": "tsla_income_statement_2025q1",
        "period": {"year": 2025, "quarter": 1, ...},
        "properties": {"revenue": 19335000000, "net_income": 409000000, ...}
    }
    """
    with open(json_path) as f:
        data = json.load(f)

    facts = data.get("facts", {})
    entity_name = data.get("entityName", ticker)
    company_name = COMPANY_NAMES.get(ticker, entity_name.lower())
    results = []

    # Duration frames → Income Statement + Cash Flow
    duration_frames = _find_available_frames(facts)
    # Filter to recent frames (2023+)
    duration_frames = [f for f in duration_frames if int(f[2:6]) >= 2023]

    for frame in duration_frames:
        period = _frame_to_period(frame)

        # Income Statement
        is_props = {}
        for xbrl_tag, prop_name in INCOME_STATEMENT_TAGS.items():
            val = _get_fact_value(facts, xbrl_tag, frame)
            if val is not None and prop_name not in is_props:
                is_props[prop_name] = val

        if is_props and ("revenue" in is_props or "net_income" in is_props):
            results.append({
                "ticker": ticker,
                "company_name": company_name,
                "statement_type": "income_statement",
                "statement_name": f"{entity_name} {period['label']} Income Statement",
                "node_id": f"{ticker.lower()}_income_statement_{period['year']}q{period['quarter']}",
                "period": period,
                "properties": is_props,
            })

        # Cash Flow Statement
        cf_props = {}
        for xbrl_tag, prop_name in CASH_FLOW_TAGS.items():
            val = _get_fact_value(facts, xbrl_tag, frame)
            if val is not None and prop_name not in cf_props:
                cf_props[prop_name] = val

        if cf_props and "operating_cash_flow" in cf_props:
            results.append({
                "ticker": ticker,
                "company_name": company_name,
                "statement_type": "cash_flow_statement",
                "statement_name": f"{entity_name} {period['label']} Cash Flow Statement",
                "node_id": f"{ticker.lower()}_cash_flow_{period['year']}q{period['quarter']}",
                "period": period,
                "properties": cf_props,
            })

    # Instant frames → Balance Sheet
    instant_frames = _find_available_instant_frames(facts)
    instant_frames = [f for f in instant_frames if int(f[2:6]) >= 2023]

    for frame in instant_frames:
        period = _frame_to_period(frame)

        bs_props = {}
        for xbrl_tag, prop_name in BALANCE_SHEET_TAGS.items():
            val = _get_fact_value(facts, xbrl_tag, frame)
            if val is not None and prop_name not in bs_props:
                bs_props[prop_name] = val

        if bs_props and "total_assets" in bs_props:
            results.append({
                "ticker": ticker,
                "company_name": company_name,
                "statement_type": "balance_sheet",
                "statement_name": f"{entity_name} {period['label']} Balance Sheet",
                "node_id": f"{ticker.lower()}_balance_sheet_{period['year']}q{period['quarter']}",
                "period": period,
                "properties": bs_props,
            })

    return results


def parse_all_companies(xbrl_dir: str) -> list[dict]:
    """Parse all XBRL JSON files in directory."""
    all_statements = []
    for ticker in COMPANY_NAMES:
        json_path = os.path.join(xbrl_dir, f"{ticker}.json")
        if os.path.exists(json_path):
            statements = parse_company_facts(json_path, ticker)
            all_statements.extend(statements)
            print(f"  {ticker}: {len(statements)} financial statements parsed")
        else:
            print(f"  {ticker}: XBRL file not found at {json_path}")

    return all_statements


if __name__ == "__main__":
    xbrl_dir = os.path.join(os.path.dirname(__file__), "..", "..", "xbrl_data")
    statements = parse_all_companies(xbrl_dir)

    print(f"\nTotal: {len(statements)} financial statement nodes")

    # Show sample
    for s in statements[:3]:
        print(f"\n  {s['statement_name']}")
        print(f"  type: {s['statement_type']}, period: {s['period']['label']}")
        for k, v in list(s["properties"].items())[:5]:
            print(f"    {k}: {v:,.0f}" if isinstance(v, (int, float)) else f"    {k}: {v}")
