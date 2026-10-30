# Security, Optimization & Architecture

## Security hardening (non-negotiable)

- **Never** hardcode secrets, keys, tokens, or credentials. Use environment variables or a secrets manager. Never print secrets in logs or docs.
- Validate all input at trust boundaries (allowlists over denylists). Encode all output for its context.
- Parameterized queries only. No string-built SQL, shell commands, or file paths from user input.
- Principle of least privilege for services, tokens, DB users, and file permissions.
- Secure defaults: deny by default, fail closed, TLS everywhere, secure cookie flags, strict CORS, security headers (CSP, HSTS).
- Use vetted crypto libraries only. Never implement custom cryptography.
- Pin dependency versions; use lockfiles; check for known vulnerabilities before adding a dependency. Prefer fewer dependencies.
- Errors returned to users must not leak stack traces, internals, or data.
- Log security-relevant events (auth, permission changes, failures) without logging sensitive data.

## Optimization

- Measure first. No optimization without a profile, benchmark, or clear complexity argument.
- State time/space complexity for any non-trivial algorithm.
- Avoid N+1 queries, unbounded loops, unbounded memory growth, and unpaginated results.
- Correctness and readability beat micro-optimizations. Optimize the bottleneck, not everything.

## Architecture

- Clear separation of concerns: domain logic independent of frameworks, I/O, and UI.
- Single responsibility per module/function. Small, cohesive units with explicit interfaces.
- Depend on abstractions at boundaries; keep the core pure and testable.
- Make illegal states unrepresentable (types, enums, validation at construction).
- Significant structural decisions get an ADR (see [documentation-system.md](documentation-system.md) and [doc-templates.md](doc-templates.md)).
