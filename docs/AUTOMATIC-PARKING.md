# Automatic shared parking workflow

Current workflow, 19 November 2026. The host PC runs Python, SQL Server, native desktop Excel and the saved-file observers. The mini PC/TV only displays the website. Workers keep their existing installed Excel process; they do not need to click placement or departure confirmation on the website.

## Operating sequence

1. A supervisor physically checks starting spaces and records genuine empty/occupied inventory. Unknown spaces stay unavailable. Agree a new live start covering original **02.Scan_WO_Moulding_2026.xlsx / Scan Mould** and **04.Scan_WO_PAINT_2026.xlsx / PAINT IAM**. Older rows remain history.
2. The worker completes and saves a new Moulding row. **One completed row is one complete cart load.** The program reserves one recorded-free space and queues its exact original **column M** cell together in SQL. It prefers nearby same material, then confidently identified model, otherwise first free. It never combines loads into one slot.
3. The native writer saves A1/B1/etc. in M and independently reads it back. The worker must see that destination in the factory PC's original Excel before moving the cart. Local saved status alone does not prove SharePoint/factory refresh.
4. The worker moves the cart to that destination. The dashboard shows **Assigned**; it cannot observe physical arrival. Pending/review instructions are not a direction to move.
5. At Station 2 the worker scans/saves the complete load in **PAINT IAM**. A later unambiguous scan matching work order, material, whole quantity and unit automatically closes the linked assignment and frees only its space. Checked starting inventory can also release through a later exact whole-load scan. Manual unconfirmed reservations cannot.
6. The dashboard labels availability as based on **PAINT IAM scan** when appropriate. It does not claim someone physically checked the empty space. Original M retains the historical assigned destination; the release does not edit either workbook.

## Guards and exceptions

- Both observers must be fresh and belong to the same supervised live start. A Paint read failure/review pauses new allocation in the running coordinator; existing M jobs retain their original destination.
- Each allocation and release locks both locally synced workbook snapshots against writes/deletes through the SQL commit, and checks their exact hashes against the observed generations inside that same transaction. Busy or unavailable files wait; no file lock or permission is forced. Keep the source workbooks closed in desktop Excel on the server; workers continue using installed Excel on their normal station PCs.
- Automatic assigned loads require a valid saved M instruction. Both the Paint observation and captured Paint-file save timestamp must be at or after the instruction was ready. Missing/older timestamp evidence holds the load. Previously confirmed occupied loads use their recorded placement/inventory-check time.
- File modification time alone does not prove when a Paint row was scanned. A preceding successful image must show that row absent/incomplete **after** M/check readiness and in the same live epoch. The image's read-start time is stored separately from SQL apply time. A post-save Paint read establishes this evidence promptly. Old rows revealed by a later unrelated save, missing witnesses and very fast scans without that evidence stay held for supervisor review.
- Repeated active work orders are not guessed, even if one material appears to match. Partial quantities, mismatching units/material, repeated scans, changed/missing rows and source reviews stay held. Notes alone do not authorize movement or clear flags.
- Raw Paint A:L identity and incoming/M evidence are rechecked before release. A consumed Paint row cannot release another load after restart or position reuse. SQL locks and unique keys prevent concurrent double release. Assignment/claim closure, release use, position version and audit commit together.
- A later correction to the Paint evidence revokes its derived availability **if that space is still free at the same release version**. It becomes Needs check; no newer assignment is overwritten. Existing review/start procedures remain required.
- A scan-derived free space is not a physical inventory check for another supervised start. Select **Check this space** on the host and perform a genuine physical recheck before using it to satisfy that gate. The display's evidence is joined to the exact position version; concurrent reuse cannot turn scan evidence into a physical-check claim.
- If the area is full, wait for a genuine available space. Do not fake starting inventory, clear guards with ad hoc SQL or overwrite conflicting Excel cells.

## Software checks versus factory acceptance

Synthetic workbook tests and generated isolated SQL databases cover the automatic cycle and failure cases. They do not prove production SharePoint merging, factory Excel refresh, actual worker movement or physical emptiness. Perform one real whole-cart cycle with the supervisor before everyday acceptance. Record the original row, M write/readback, factory display refresh, physical parking, later PAINT IAM scan and correct space release privately.

Also verify the actual mini-PC display and sign-in launcher, stable company network addressing, a real host restart/recovery and the overnight monitor. Code updates on GitHub main do not replace older release ZIPs automatically.

Legacy manual controls remain for previously confirmed workflows and supervisor reconciliation; current routine operators follow the automatic sequence above. The TV gateway stays GET-only and has no supervisor or movement commands.
