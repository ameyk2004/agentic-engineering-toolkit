# Standards

Check every design against the standards it actually touches. Each one gets a row in the
artifact's Standards table, with a Checked or To verify status.

## Where standards come from

- **Repo rules:** CLAUDE.md, `.claude/rules/`, CONTRIBUTING.md, ADRs and design docs. Always
  check these first. They are the team's own standards.
- **Protocol RFCs**, for example:
  - OAuth 2.0: RFC 6749
  - PKCE: RFC 7636
  - OAuth security BCP: RFC 9700
  - JWT: RFC 7519
  - HTTP semantics: RFC 9110
  - Problem details for HTTP APIs: RFC 9457
- **OpenID Connect** specs, for sign-in
- **OWASP:** ASVS, the Top 10, and the cheat sheets (for example Authentication, Session
  Management, Password Storage, Forgot Password)
- **The domain's own standards**, where the feature touches them: MQTT, Matter, TLS and so on
- **Vendor documentation.** Label it as vendor documentation, not as a standard.

## Verify before marking "Checked"

1. Open the source with WebFetch, for example `rfc-editor.org/rfc/rfcNNNN` or
   `datatracker.ietf.org`.
2. Confirm that the section number and what it says match how you use it.
3. If you could not open it, mark the row **To verify** and tell the developer.

Never cite a section number from memory as Checked. Section numbers are easy to misremember.

## Table row format

| Standard | Section | How we follow it | Checked |
|---|---|---|---|
| RFC 6749 OAuth 2.0 | §10.12 Cross-site request forgery | Random `state`, bound to the browser by cookie | Checked |
