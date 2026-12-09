# CourtEdge Props v1

Isolated NBA PTS/REB/AST service. It never imports, updates, or ranks CourtEdge Winners.

Safety gates:
- `PROPS_ENABLED=false` by default.
- A failed source health check publishes nothing and returns `Props unavailable: data source stale`.
- Slates and backups are database-enforced immutable.
- Lifecycle changes are append-only outcome events.
- ESPN game and athlete IDs are the only grading keys.

Run the supplied proof with the 2025–2027 parquet files before enabling production.
