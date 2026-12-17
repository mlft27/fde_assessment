# Requirements

This is the reference source for the implementation.

## Background

Ridgeline Industrial Supply (fictional) is a US distributor of industrial parts: about $800M in annual revenue, 40,000 products, 3 warehouses. About 400 requests for quotes (RFQs) arrive each week by email, as email text, PDFs, Excel files, and sometimes photos.

## First release

Discovery is done. The team agreed on this first release:

- Discount approvals will be fixed with rules (handled by another team).
- **Your job:** turn incoming RFQs into structured, validated line items and match each line to a Ridgeline part number, so a quote specialist reviews a draft instead of re-typing it.

## Current process

Today, specialists spend about 35 minutes per RFQ re-typing part numbers and about 40 minutes matching competitor part numbers from memory, using a half-maintained cross-reference sheet.

## Constraints

- A person approves every quote. Nothing is sent to a customer automatically.
- Pricing and stock come from existing systems. The model must not invent prices.
- Data must stay in the US.
- A previous automation (an RPA bot) failed when RFQ formats changed.
