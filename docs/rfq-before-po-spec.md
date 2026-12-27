# Spec: RFQ check on Purchase Order

Status: **Draft, awaiting client confirmation**
Parent task: RFQ mandatory before PO (block PO without RFQ)

## Inputs

| Input | Field |
|---|---|
| Company setting | `Company.alt_require_rfq_before_po` (on by default) |
| Item is stock-maintained | `Item.is_stock_item` |
| Item is exempt | `Item.alt_rfq_exempt` |
| PO company and supplier | `Purchase Order.company`, `supplier` |
| PO row item | `Purchase Order Item.item_code` |
| RFQ link (per row) | `Purchase Order Item.supplier_quotation_item` → `Supplier Quotation Item.request_for_quotation` |

## Rules

1. If the company setting is off, nothing is checked.
2. Services (non-stock items) and exempt items are skipped.
3. Every other row must link to a quotation row that:
   - is for the same item,
   - belongs to a submitted Supplier Quotation from the same supplier,
   - was raised against a submitted Request for Quotation.
4. Each row is checked separately.
5. The check runs on the server, on save and on updates after submit.
6. Rejecting a PO in the approval workflow is always allowed.

## Outputs

- All rows pass: the PO saves.
- Any row fails: the save stops, and every failing row is listed.

## Error message

Title: **RFQ Required**

> Row {row}: RFQ is required for item {item} before a Purchase Order can be created. Create an RFQ, submit the supplier quotation, then create the Purchase Order from it.

## Error cases

| Case | Behaviour |
|---|---|
| RFQ cancelled after the PO was drafted | The next save or approval of the PO is blocked |
| Item changed from exempt to non-exempt stock item after the RFQ | No effect if the row has a valid RFQ link; otherwise the next save or approval is blocked |
| Either change after the PO is submitted | Not rechecked until the PO is updated |

## Client confirmation

1. Which items are exempt?
2. Can a PO be raised without an RFQ in an emergency? If yes, who approves it?
3. Can one RFQ cover several items, with each PO row checked separately?
4. Can existing draft and pending POs without an RFQ be blocked?

Confirmed by: ______  Date: ______