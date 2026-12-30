# Minimum quantity requests: spec

Source: Alantech Flow & Requirements, Section 2.1, step 2 "Auto Material Request".
Status: built on `anakha_dev`, **awaiting client confirmation**.

## Purpose

When stock of an item falls to its minimum quantity, the system raises a Material Request and tells the purchase team.

## Inputs

| Input | Field or setting |
|---|---|
| Item | `Item` (stock item, not disabled, not past end of life) |
| Warehouse | `Item Reorder.warehouse` |
| Warehouse group to check (optional) | `Item Reorder.warehouse_group` |
| Current stock (on hand) | `Bin.actual_qty` |
| Minimum level | `Item Reorder.warehouse_reorder_level` |
| Reorder quantity | `Item Reorder.warehouse_reorder_qty` |
| Request type | `Item Reorder.material_request_type` = Purchase |
| Open requests | `Material Request` and `Material Request Item` |
| On/off switch | Stock Settings `auto_indent` ("Raise Material Request when stock reaches re-order level") |

## Rules

1. The check runs hourly: `alantech_erp.purchase.min_qty.create_requests`. It does nothing when `auto_indent` is off.
2. When stock on hand is at or below the minimum, and no request is open for the item and warehouse, one Material Request is created for the reorder quantity.
3. With a warehouse group set, stock is the total of the group and the warehouses under it.
4. A request is **open** when it is draft or submitted, is not Stopped, Cancelled, Received, Issued or Transferred, is not fully received, and is not rejected.
5. The quantity is converted to the item's purchase unit, and rounded up if that unit needs whole numbers.
6. Required By is today plus the item's lead time.
7. ERPNext's own daily reorder job is stopped, so only this check creates requests.

## Outputs

- **Material Request:** type Purchase, saved as **draft**, with `auto_created_via_reorder` ticked. The purchase user reviews it, submits it and creates the RFQ.
- **Notification:** in-app and email to **Purchase Manager**.

## Error and skip cases

| Case | Behaviour |
|---|---|
| Minimum is zero or blank | Row skipped |
| Reorder quantity is zero or blank | Row skipped |
| Item disabled or past end of life | Item skipped |
| Request type is not Purchase | Row skipped |
| Request cannot be created | Logged in Error Log; other items continue |
| No outgoing email account | Request is still created; the email failure is logged |

## Access

- Purchase Manager and Purchase Executive can submit Material Requests and read addresses (needed for the RFQ).
- Purchase Manager receives notifications for automatically created requests, although Material Request belongs to the Stock module.

## To be confirmed by the client

1. Is the minimum set per item and warehouse? (Built this way.)
2. Is the reorder quantity fixed, or the gap to the minimum? (Built as fixed.)
3. Who is notified, and by which channel? (Built: Purchase Manager, in-app and email. WhatsApp is not built.)
4. How often should the check run? (Built: hourly.)
5. Should the request be a draft for review, or submitted automatically? (Built as draft.)