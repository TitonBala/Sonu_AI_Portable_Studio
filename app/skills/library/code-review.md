---
name: code-review
description: Review a change for correctness, security, and maintainability before it is accepted.
roles: code-review, architect
---
# Code review

Check, in this order:
1. Correctness: does the code do what the task asked? Are edge cases handled (empty input, missing files, errors)?
2. Security: path traversal, command injection, unsafe deserialization, secrets in code or logs, unvalidated uploads.
3. Tests: are there tests for the new behaviour, and were they actually run?
4. Maintainability: clear names, no dead code, no duplicated logic, comments only where the code cannot speak for itself.
Report findings with file and line. Separate blockers from suggestions.
