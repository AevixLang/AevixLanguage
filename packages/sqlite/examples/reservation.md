# Durable SQLite reservation receipts

This development example requires an Aevix build configured with the
optional SQLite provider. In a separate directory, place `reservation.aev`
beside the package module `sqlite.aev`. With a project build entry
`reservation.aev`, build the program and run:

```sh
./reservation init inventory.db
./reservation reserve inventory.db order_42 3
./reservation reserve inventory.db order_42 3
```

Both reservations print `accepted 7`. The stock change and its receipt are
committed together. On retry with the same ID and quantity, the original
receipt is returned even if current stock has since changed. Reusing the ID
with a different quantity fails. Insufficient stock does not record a
successful receipt. Initialization does not reset an existing inventory.

The app never retries database contention automatically. A database error
aborts the transaction; a retry uses the same request ID. This is a local CLI
example, not an HTTP endpoint or a production database migration tool.
