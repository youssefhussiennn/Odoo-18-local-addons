"""v1 kept its own purchase orders / payments / suppliers (egct.po, egct.payment, egct.supplier). From 2.0 these
come from Purchase, Accounting and Contacts, and shipments / documents point to purchase.order. v1 shipment and
document rows reference egct_po ids, so they can not be carried over: drop the obsolete tables here (re-import the
shipment sheet afterwards - it is matched to the real purchase orders by PO number). Odoo removes the leftover
model / view / menu records itself at the end of the upgrade."""


def migrate(cr, version):
    cr.execute("DROP TABLE IF EXISTS egct_document, egct_shipment, egct_payment, egct_po_line, egct_po, egct_supplier CASCADE")
