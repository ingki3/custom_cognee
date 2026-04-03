"""Load XBRL financial statement nodes into cognee's FalkorDB graph."""

import asyncio
import os
import sys

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

from cognee.infrastructure.databases.graph import get_graph_engine
from cognee.context_global_variables import set_database_global_context_variables
from cognee.modules.users.methods import get_default_user
from cognee.infrastructure.databases.relational import get_relational_engine
from cognee.modules.data.models import Dataset
from sqlalchemy import select

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "utils"))
from xbrl_to_graph import parse_all_companies


STATEMENT_TYPE_TO_RELATIONSHIP = {
    "income_statement": "filed_income_statement",
    "balance_sheet": "filed_balance_sheet",
    "cash_flow_statement": "filed_cash_flow_statement",
}


async def set_dataset_context(dataset_name: str):
    """Set the database context to the specified dataset."""
    db = get_relational_engine()
    async with db.get_async_session() as session:
        result = await session.execute(
            select(Dataset).where(Dataset.name == dataset_name)
        )
        ds = result.scalars().first()
        if not ds:
            raise ValueError(f"Dataset '{dataset_name}' not found. Run load_with_ontology.py first.")
        await set_database_global_context_variables(ds.id, ds.owner_id)
        return ds


def build_cypher_for_statement(statement: dict) -> list[tuple[str, dict]]:
    """Build Cypher queries to insert a financial statement node and link to company."""
    queries = []
    node_id = statement["node_id"]
    company_name = statement["company_name"]
    statement_name = statement["statement_name"]
    statement_type = statement["statement_type"]
    period = statement["period"]
    props = statement["properties"]
    relationship = STATEMENT_TYPE_TO_RELATIONSHIP[statement_type]

    # Build properties string for the financial statement node
    node_props = {
        "id": node_id,
        "name": statement_name,
        "type": "FinancialStatement",
        "statement_type": statement_type,
        "period_label": period["label"],
        "period_start": period["period_start"],
        "period_end": period["period_end"],
        "unit": "USD",
    }

    # Add financial data as properties
    for prop_name, value in props.items():
        if isinstance(value, (int, float)):
            node_props[prop_name] = value

    # Create/update financial statement node
    # Build SET clause dynamically for numeric properties
    set_parts = []
    params = {"node_id": node_id, "company_name": company_name}

    for key, value in node_props.items():
        param_key = f"p_{key}"
        set_parts.append(f"s.{key} = ${param_key}")
        params[param_key] = value

    set_clause = ", ".join(set_parts)

    # Add source_node_id and target_node_id to relationship properties
    # (required by FalkorDB adapter's get_graph_data)
    query = f"""
        MERGE (s:FinancialStatement {{id: $node_id}})
        SET {set_clause}
        WITH s
        MATCH (c:Entity {{name: $company_name}})
        MERGE (c)-[r:{relationship}]->(s)
        SET r.source_node_id = c.id, r.target_node_id = s.id, r.relationship_name = '{relationship}'
    """

    queries.append((query, params))

    return queries


async def load_xbrl_statements(xbrl_dir: str, dataset_name: str = "sec_filings"):
    """Load all XBRL financial statements into cognee's graph."""
    # Set dataset context
    await set_dataset_context(dataset_name)
    engine = await get_graph_engine()

    # Parse XBRL data
    print("Parsing XBRL data...")
    statements = parse_all_companies(xbrl_dir)
    print(f"\n{len(statements)} financial statement nodes to insert")

    # Insert into graph
    inserted = 0
    errors = 0
    for statement in statements:
        queries = build_cypher_for_statement(statement)
        for query, params in queries:
            try:
                await engine.query(query, params)
                inserted += 1
            except Exception as e:
                errors += 1
                if errors <= 5:
                    print(f"  Error inserting {statement['node_id']}: {e}")

    print(f"\nInserted: {inserted}, Errors: {errors}")

    # Verify
    r = await engine.query(
        "MATCH (c:Entity)-[r]->(s:FinancialStatement) "
        "RETURN c.name, type(r), s.name, s.revenue "
        "ORDER BY s.revenue DESC LIMIT 10"
    )
    print("\n=== Top 10 Financial Statements by Revenue ===")
    for row in r.result_set:
        rev = f"${row[3]:,.0f}M" if row[3] else "N/A"
        print(f"  {row[0]} --[{row[1]}]--> {row[2]} (revenue: {rev})")


async def main():
    xbrl_dir = os.path.join(os.path.dirname(__file__), "..", "..", "xbrl_data")
    await load_xbrl_statements(xbrl_dir)


if __name__ == "__main__":
    asyncio.run(main())
