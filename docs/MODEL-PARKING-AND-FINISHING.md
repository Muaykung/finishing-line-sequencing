# Model-based parking and finishing lookup

Trolley Studio now uses the saved load description for two advisory functions: finding a nearby free parking space and locating already parked work for finishing. These functions do not change the production schedule, company workbook format, SQL schema or existing release checks.

## Model identification

The current Station 1 profile reads `Scan Mould`: work order E, material C, quantity D and model/SAP NAME F. The saved description remains unchanged in SQL. The website derives a model for display and filtering:

- Numeric-only SAP names such as `1728` remain `1728`, labelled SAP NAME in the filter.
- Explicit descriptions such as `SET DB1728 GCT-AD-MS` identify `DB1728`.
- `TDB1728` remains distinct from `DB1728`.
- Missing, ambiguous or unsupported descriptions remain unidentified. The full original description is still displayed.

Numeric SAP shorthand and explicit DB names are separate model groups until the process owner supplies an authoritative alias rule. Finding some historical examples is not sufficient to assume every numeric name has a DB prefix. No production rows or mappings are embedded in the source code.

## Incoming parking suggestion

The reservation form fetches the current server availability and a fresh parking snapshot. It ranks only positions supplied as free by the server:

1. Near an active load with the same nonblank material code.
2. Otherwise near an active load with the same recognized model key.
3. Otherwise retain the server's existing confirmed-free ordering.

Proximity uses lane/position grid distance: each number difference and lane crossing counts as one step. It is a layout heuristic, not a measured travel distance or guaranteed physically adjacent space. Ties preserve server order. Occupied and reserved loads may act as nearby anchors, but are never offered as free destinations. Positions missing from the fresh snapshot or with conflicting versions receive no proximity claim. The worker can choose another offered space.

The visible reason explains same material, same model or the fallback. Suggestions do not combine loads or establish finishing compatibility. Reservation and placement still use the existing API checks, expected versions and physical worker confirmations. Column M still receives only the chosen position after confirmed placement.

## Finishing lookup

Use **Find work for finishing / ค้นหางานส่งไลน์ Finishing** in the header:

1. Choose the model requested by the production plan.
2. Inspect separate parked loads: position, model, material, complete description, work order, quantity and placement time.
3. The list orders by oldest placement first; missing timestamps go last and are labelled.
4. Matching occupied spaces are outlined on the map. **Show position on map** closes the list and focuses that space.
5. Physically verify the exact product variant before collecting it. Continue the existing Station 2 scan and worker-confirmed departure flow to free the space.

Reserved carts do not appear as parked picks. A selected model stays selected when its last load leaves and shows no matches, rather than silently switching to a different model. Failed parking reads remove the list and highlights. Refresh is read-only.

This feature does not claim a picking task, approve a production sequence, prove a load is ready for a particular process or release a space. Production decides which model to process next. Model-level grouping must not be treated as permission to mix material variants.

## Verification and acceptance

Seven model workflow unit tests cover family separation, unknown names, exact-material preference, model proximity, stale evidence and occupied-only oldest-first lookup. Three additional browser checks cover desktop/phone filtering, map location, disconnect handling, read-only behavior and nearby incoming suggestions. Existing parking, Excel, SQL and release checks remain in the complete verification suite.

The process owner still needs to approve model aliases and finishing compatibility rules. Confirm initial physical inventory and complete the existing supervised real-workbook trial before operational acceptance.

## Information for every slot

The map now shows a compact recognized model on reserved/occupied slots. An unidentified load displays `?`, with its full saved description still available. The slot tooltip and accessible name include state, work order, material, full description, quantity and placement time when available. Clicking any slot shows its existing detail panel.

**All slot details / รายละเอียดทุกช่อง** above the map opens all 50 slots in lane/number order. Search by position, model, work order, material or state. An exact slot ID selects only that slot (B1 does not also match B10). Each load stays separate; reservations explicitly await physical confirmation, available places have no assigned load, and unchecked places are not assumed empty. Map-location buttons focus the matching slot. The list is read-only, refreshes with the parking snapshot and removes previous load details if parking reads fail. Two additional browser checks cover desktop/phone search, all 50 states, safe text rendering and offline clearing with no writes.
