# Standards Compliance

All code must conform to recognized international and industry standards. When a standard applies, follow it; when unsure which applies, state the assumption in the plan.

| Area | Standard |
|---|---|
| Software quality model | ISO/IEC 25010 (maintainability, reliability, security, performance, portability) |
| Information security | ISO/IEC 27001 / 27002 controls; NIST SSDF (SP 800-218) |
| Application security | OWASP ASVS (target Level 2 minimum), OWASP Top 10, CWE Top 25 |
| Testing | ISO/IEC/IEEE 29119 principles |
| Date / time | ISO 8601 / RFC 3339, store in UTC |
| Text encoding | UTF-8, Unicode normalization where comparing strings |
| Units / currency | SI units; ISO 4217 currency codes; never use floats for money |
| Country / language codes | ISO 3166, BCP 47 |
| HTTP / APIs | IETF RFCs (RFC 9110 semantics, RFC 9457 problem details for errors) |
| Accessibility (UI) | WCAG 2.2 AA |
| Versioning | Semantic Versioning 2.0.0 |
| Commits | Conventional Commits 1.0.0 |
| Language style | The official/community standard for the language (PEP 8, Effective Go, Rust API Guidelines, Airbnb/Standard JS, etc.) enforced by the project's linter/formatter |

## Rules

- Use the project's configured linter and formatter. Never disable a rule inline without a comment explaining why.
- Match existing conventions in the codebase before introducing new ones.
