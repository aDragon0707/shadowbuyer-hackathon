"""Neo4j Cypher dry-run helper.

The tool runs Cypher inside an explicit transaction and always rolls it back.
Read queries use read access. Potential write/schema queries use write access
only inside the rollback transaction, so the main database is not polluted.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from neo4j import GraphDatabase, READ_ACCESS, WRITE_ACCESS

from shadowbuyer.config import get_settings


WRITE_KEYWORDS = {
    "CREATE",
    "MERGE",
    "DELETE",
    "DETACH",
    "SET",
    "REMOVE",
    "DROP",
    "LOAD",
    "CALL DB.CREATE",
    "CALL APOC.CREATE",
}


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""

    parser = argparse.ArgumentParser(description="Dry-run Cypher against local Neo4j.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cypher", help="Cypher query to validate.")
    group.add_argument("--file", help="Path to a .cql file to validate.")
    parser.add_argument(
        "--limit",
        type=int,
        default=25,
        help="Maximum records to print.",
    )
    return parser.parse_args()


def default_schema_query() -> str:
    """Return a read-only schema overview query."""

    return """
    CALL db.labels() YIELD label
    RETURN 'label' AS kind, label AS name
    UNION ALL
    CALL db.relationshipTypes() YIELD relationshipType
    RETURN 'relationship' AS kind, relationshipType AS name
    ORDER BY kind, name
    """


def load_cypher(args: argparse.Namespace) -> str:
    """Load Cypher from command line, file, or default schema query."""

    if args.cypher:
        return args.cypher
    if args.file:
        return Path(args.file).read_text(encoding="utf-8")
    return default_schema_query()


def looks_like_write(cypher: str) -> bool:
    """Heuristically classify whether Cypher may write or alter schema."""

    normalized = " ".join(cypher.upper().split())
    return any(keyword in normalized for keyword in WRITE_KEYWORDS)


def serialize_value(value: Any) -> Any:
    """Convert Neo4j values into JSON-friendly diagnostics."""

    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): serialize_value(item) for key, item in value.items()}
    return repr(value)


def run_dry(cypher: str, limit: int) -> list[dict[str, Any]]:
    """Run Cypher in a transaction and always rollback."""

    settings = get_settings()
    if not settings.neo4j_password:
        raise RuntimeError("NEO4J_PASSWORD is required for neo4j_dry_run.py")

    access_mode = WRITE_ACCESS if looks_like_write(cypher) else READ_ACCESS
    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )
    try:
        with driver.session(
            database=settings.neo4j_database,
            default_access_mode=access_mode,
        ) as session:
            tx = session.begin_transaction()
            try:
                result = tx.run(cypher)
                records: list[dict[str, Any]] = []
                for index, record in enumerate(result):
                    if index >= limit:
                        break
                    records.append(
                        {key: serialize_value(record.get(key)) for key in record.keys()}
                    )
                summary = result.consume()
                print(f"access_mode: {'WRITE_ROLLBACK' if access_mode == WRITE_ACCESS else 'READ_ROLLBACK'}")
                print(f"query_type: {summary.query_type}")
                print(f"counters: {summary.counters}")
                return records
            finally:
                tx.rollback()
                print("transaction: rolled back")
    finally:
        driver.close()


def main() -> None:
    """Execute the Neo4j dry run."""

    args = parse_args()
    cypher = load_cypher(args)
    records = run_dry(cypher, args.limit)
    print("records:")
    print(json.dumps(records, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
