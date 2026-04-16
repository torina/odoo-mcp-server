# Domain DSL Reference

The Odoo MCP server accepts search filters in two formats:

## Native Odoo Domain

Standard Odoo domain syntax — a list of tuples with Polish-notation prefix operators:

```json
[["state", "=", "sale"], ["amount_total", ">", 1000]]
```

With logical operators:

```json
["|", ["state", "=", "draft"], ["state", "=", "sent"]]
```

## Simplified JSON DSL

A dictionary-based syntax that is more natural for LLMs:

### Simple equality

```json
{"state": "sale"}
```

Compiles to: `[("state", "=", "sale")]`

### Comparison operators

```json
{"amount_total": {"$gt": 1000}, "state": {"$in": ["sale", "done"]}}
```

Compiles to: `[("amount_total", ">", 1000), ("state", "in", ["sale", "done"])]`

### Logical operators

```json
{
  "$or": [
    {"state": "draft"},
    {"state": "sent"}
  ]
}
```

Compiles to: `["|", ("state", "=", "draft"), ("state", "=", "sent")]`

### Negation

```json
{"$not": {"active": false}}
```

Compiles to: `["!", ("active", "=", false)]`

### Nested logic

```json
{
  "$or": [
    {"state": "draft"},
    {"$and": [
      {"amount_total": {"$gt": 1000}},
      {"partner_id.name": {"$ilike": "Acme"}}
    ]}
  ]
}
```

## Operator Reference

| DSL Operator | Odoo Operator | Example |
|-------------|---------------|---------|
| `$eq` | `=` | `{"state": {"$eq": "draft"}}` |
| `$ne` | `!=` | `{"state": {"$ne": "cancel"}}` |
| `$gt` | `>` | `{"amount": {"$gt": 1000}}` |
| `$gte` | `>=` | `{"amount": {"$gte": 1000}}` |
| `$lt` | `<` | `{"amount": {"$lt": 500}}` |
| `$lte` | `<=` | `{"amount": {"$lte": 500}}` |
| `$like` | `like` | `{"name": {"$like": "Acme%"}}` |
| `$ilike` | `ilike` | `{"name": {"$ilike": "acme"}}` |
| `$not_like` | `not like` | `{"name": {"$not_like": "test%"}}` |
| `$not_ilike` | `not ilike` | `{"name": {"$not_ilike": "test"}}` |
| `$in` | `in` | `{"state": {"$in": ["draft", "sent"]}}` |
| `$nin` | `not in` | `{"state": {"$nin": ["cancel"]}}` |
| `$child_of` | `child_of` | `{"parent_id": {"$child_of": 1}}` |
| `$parent_of` | `parent_of` | `{"child_id": {"$parent_of": 1}}` |

## Learning the native syntax

Every search response includes a `compiled_domain` field showing the native Odoo domain that was generated from your DSL input. Over time, you can learn the native syntax directly.
