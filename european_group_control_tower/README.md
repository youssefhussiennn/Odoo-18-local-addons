# European Group Control Tower (Odoo 18)

A shipment-tracking **dashboard** on top of Odoo Purchase, Accounting and Contacts. Same React UI as the
original standalone app, rendered inside Odoo (Shadow DOM, no CSS clashes).

## What comes from where
| Control Tower | Source in Odoo |
|---|---|
| Purchase orders (dates, lines, totals, currency, buyer) | `purchase.order` (confirmed/locked only; RFQs and cancelled orders are hidden) |
| Suppliers | Contacts (`res.partner`, the order's commercial partner) |
| Payments (billed, paid, due date, bills, payments) | Vendor bills (`account.move`, posted) and the payments reconciled with them |
| Shipment tracking + shipping documents | Entered here, stored in `egct.shipment` / `egct.document` |

* **POs can't be created, edited or deleted here.** Create and confirm them in Purchase; a shipment record is created
  automatically on confirmation (and for existing confirmed orders on install/upgrade).
* "Open in Odoo" links jump to the PO, bill, payment or contact (shown only if the user can read them).
* Purchase orders get a **Shipment** smart button, optional *Shipment stage / ETA* list columns and an *At sea* filter.

## Install
1. Copy `european_group_control_tower` to your addons path, update apps list, install (depends: `purchase`, `account`).
2. Give users the group **Control Tower / User** (enter tracking data) or **Manager** (also delete shipments, reset data).
3. Optional: Settings page of the app -> *Import tracking* to load an Excel/CSV of shipment data matched by PO number
   (unmatched/unconfirmed PO numbers are listed and nothing is created). Empty cells never erase data.

## Security
* All RPC runs as the logged-in user. Purchase/accounting/contact data is read with `sudo()` but limited to the user's
  allowed companies and a fixed field list; writes only touch `egct.*` models with the user's own rights.
* Multi-company rules on shipments and documents.

## Notes / limitations
* Payments: only posted vendor bills count; prepayments not reconciled to a bill and credit notes are not included.
  A bill covering several POs is split proportionally to each PO's amount.
* The Suppliers page "order value" adds amounts in different currencies.
* Upgrading from 18.0.1.0.0 drops the v1 standalone tables (supplier/PO/payment/shipment copies); re-import tracking data.

## Frontend
Source in `frontend/` (Vite + React). `npm install && npm run build` writes `static/dist/egct.iife.js`.
Tests: `odoo-bin -d DB -i european_group_control_tower --test-enable --test-tags /european_group_control_tower`.
