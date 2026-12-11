# Error taxonomy (starting version)

Use one code per failure in `results/labels.csv`. A solution can have several
rows if it has several distinct problems. Change or add codes as you learn;
the final taxonomy is one of the pilot's results.

Read the model's response, `results/verify/<task>/<model>.json` (the new
compiler errors) and `tasks/<task>/reference.diff` (what the human did).

## Cross-layer errors (cross_layer = y)

| Code | Meaning | Example |
|---|---|---|
| `SCHEMA_API_MISMATCH` | API code uses a column/field that the schema does not have, or with the wrong name/type | migration renames `owner_id` → `userId`, a route still selects `owner_id` |
| `MISSING_MIGRATION` | Schema model changed but no migration, or migration does not match the model | `schema.prisma` gains a field, no SQL migration |
| `API_UI_MISMATCH` | UI reads a field the API does not return, or sends a payload the API does not accept | form posts `dueDate`, API expects `deadline` |
| `CONTRACT_TYPE_BROKEN` | Shared types / validation schemas (Zod, tRPC input) out of step with one side | Zod schema not updated, so the new field is stripped |
| `MISSING_AUTHZ` | Permission check added to one route/procedure but not to a related one | `update` checks ownership, `delete` does not |
| `LAYER_NOT_UPDATED` | A layer that needed a change was not touched at all | schema + API done, UI never shows the field |
| `CALLER_NOT_UPDATED` | A function signature changed, but callers in other layers were not updated | new required argument, old call sites remain |

## Errors inside one layer (cross_layer = n)

| Code | Meaning |
|---|---|
| `SYNTAX_OR_TYPE_LOCAL` | Compile/type error inside a file the model wrote, not about another layer |
| `LOGIC_BUG` | Compiles, but the behaviour is wrong within one layer |
| `HALLUCINATED_API` | Uses a library function, package or internal helper that does not exist |
| `TRUNCATED_OUTPUT` | Response cut off or files incomplete ("... rest unchanged") |
| `FORMAT_ERROR` | Response did not follow the output format, nothing could be applied |
| `OTHER` | Anything else; describe it in `notes` |

## Process

1. Label every solution with `passed = 0` in `results/verify.csv`.
2. Also skim 3–5 solutions with `passed = 1`: compiling is not the same as
   correct (e.g. `LAYER_NOT_UPDATED` or `MISSING_AUTHZ` compile fine).
3. Ideally a second person labels the same failures on their own; then
   compare (Cohen's kappa). For the pilot, even 10 double-labelled failures help.
