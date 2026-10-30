# Testing Standards

- Every bug fix includes a test that fails before the fix and passes after.
- Every new feature includes tests for: happy path, edge cases, invalid input, and error handling.
- Tests are deterministic: no reliance on wall-clock time, random seeds without fixing, or external network.
- Test names describe behavior: `rejects_expired_token`, not `test1`.
- Never delete or weaken a failing test to make a build pass. Fix the code or document why the test was wrong.
