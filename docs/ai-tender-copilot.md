# AI Tender Brief and Eligibility Match

TenderPilot's first AI workflow runs from a tender detail page. It creates one private report per workspace and tender; it does not write AI output into the shared tender catalogue or mark a requirement as human verified.

## What it does

- Reads the tender catalogue description, locally attached tender PDFs and any operator-provided extracted text.
- Uses Groq Structured Outputs with a strict JSON Schema to create a tender summary, scope, important dates, source-referenced requirements and clauses to review.
- Compares those requirements with the selected workspace company profile and up to five selected company-evidence PDFs.
- Labels each requirement as evidence supports, potential gap, evidence missing or needs review.
- Validates source labels, page numbers and verbatim quotes against the supplied tender text before saving the report.
- Reuses the saved report without another provider call when the input fingerprint is unchanged.

## Data sharing and privacy

The user must explicitly confirm the data-sharing notice for every new analysis request. Tender text, selected company PDF text and a limited company profile are sent to the configured Groq API. Obvious PAN, GSTIN, Aadhaar-like 12-digit sequences, email addresses and phone numbers are masked where detected in tender text and selected company PDF text. This is best-effort redaction, not a guarantee that every sensitive value is removed. The PDF file itself is not uploaded as a file; extracted text is sent. Only selected PDFs are processed. Do not select evidence unless the user is authorised to share its contents with the configured provider.

Workspace owners/admins can verify or reopen company evidence from the bid workspace; the action records the reviewer and timestamp in the activity timeline. Expired or file-less evidence cannot be verified. The stored report contains structured findings, source quotes and selected evidence document IDs; it does not store the full extracted company PDF text. The report is scoped to the workspace and tender. External source URLs are not fetched by the server; attach tender PDFs or provide extracted text through the trusted curation process.

## Limitations and safeguards

- Scanned PDFs and image OCR are not supported in this first version.
- Each selected company PDF must be 10 MB or smaller; no more than five company PDFs can be selected.
- AI output is advisory, not legal advice or an eligibility guarantee.
- "Supported" means one or more selected, unexpired, workspace-admin-verified evidence PDFs appear to support the requirement. Self-reported company profile fields are context only and cannot produce a supported result. A workspace admin must still inspect original documents.
- AI never changes TenderRequirement.human_verified, ComplianceItem.human_verified, bid decisions or submission state.
- Source references must point to supplied text and the returned quote must be a verbatim match; unverified citations are rejected.
- A workspace-specific report does not replace the existing human-managed compliance checklist.

## Deployment

Set GROQ_API_KEY on the Render web service. The optional GROQ_MODEL defaults to openai/gpt-oss-20b, which supports Groq strict Structured Outputs. Keep the key server-side and never send it to browser code.


### AI usage protection

Each workspace is limited to 12 new provider analyses per rolling hour and 40 per rolling 24 hours. Each member is limited to 5 per rolling hour and 20 per rolling 24 hours across workspaces. Reusing an unchanged report does not consume a provider attempt. Reservations are recorded in PostgreSQL and serialized on the workspace and member rows to prevent concurrent requests bypassing the limits.
