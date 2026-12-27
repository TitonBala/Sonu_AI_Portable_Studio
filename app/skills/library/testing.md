---
name: testing
description: Find and run the project's real tests, read failures, and report only verified results.
roles: testing, developer, debugging
---
# Testing

1. Detect the test framework from the project files: pytest (pytest.ini, tests/), npm test (package.json), PHP (phpunit.xml), Flutter/Android (gradle).
2. Run the tests with the project's own command. Never invent a pass.
3. Read every failure. Fix the code, not the test, unless the test is wrong, and say which one you changed.
4. Re-run the full suite after changes.
5. Report the exact command, the pass/fail counts, and the exit code. If no test exists, say so and offer to write one.
