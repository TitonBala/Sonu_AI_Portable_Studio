---
name: debugging
description: Reproduce a failure, find its cause from real output, fix it, and prove the fix.
roles: debugging, developer
---
# Debugging

1. Reproduce first. Run the failing command and copy the exact error text.
2. Read the first error, not the last. Note the file and line it points to.
3. Form one hypothesis, test it with the smallest possible change or a print/log statement, and read the result.
4. Fix the cause, not the symptom. Do not hide errors with broad try/except blocks.
5. Re-run the same command. Report success only when the real output shows it.
6. If three attempts fail, stop and explain what you tried and what you saw. Do not guess further.
