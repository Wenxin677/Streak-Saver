# Workflow: Plan → Simulate → Stress Test → Implement → Verify

No non-trivial change goes straight to code.

1. **Understand.** Restate the task in one or two sentences. List assumptions and open questions. Ask if anything blocking is ambiguous.
2. **Plan.** Outline the approach, affected files, and at least one alternative considered with why it was rejected.
3. **Simulate.** Walk through the plan with concrete inputs: happy path, empty/null, boundary values, malformed input, concurrent access, failure of each dependency.
4. **Stress test.** Ask: what breaks at 10× and 100× load? What if the network drops mid-operation? What does an attacker try? What happens on partial failure — is state left consistent?
5. **Implement.** Smallest change that satisfies the plan. Write or update tests alongside the code.
6. **Verify.** Run the linter, type checker, and full relevant test suite. Never claim something works without having run it. If something can't be run, say so explicitly.
7. **Document.** Record the outcome in `/docs` (see [documentation-system.md](documentation-system.md)).

For trivial changes (typos, one-line fixes), steps 1–4 can be a single sentence.

Related: [simplicity.md](simplicity.md), [definition-of-done.md](definition-of-done.md).
