# Delivery surfaces (ranked by admin click likelihood)

1. **Identity/KYC review images** — the admin must open them to approve withdrawals. Submit an application with an absolute same-origin SVG URL in every image field; the thumbnail may be `<img>`, but the edit form / "view original" is a navigation.
2. **Feedback/ticket content** — plain text; use the `site`/`url` field when the panel renders it as a link. Tags are usually stripped.
3. **User messages / notes to admin** — `title`+`content`; plain URL only.
4. **User avatar** — rendered as `<img>`; clicking may open the full image in a new tab.
5. **Attachment manager** — uploaded files are listed; the file-name link opens the object.
6. **Dashboard widgets** — plain text previews.

Rules:
- Absolute same-origin URL, not the CDN.
- Submit multiple entries; the admin only needs to open one.
- Confirm the stored URL loads from the panel origin with 200 `image/svg+xml`.
- These are likelihood rankings, not guarantees: inspect how the panel renders the field (img vs anchor) before choosing the surface.
