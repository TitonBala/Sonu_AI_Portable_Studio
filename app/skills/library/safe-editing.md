---
name: safe-editing
description: Make small, reviewable edits to project files and keep a way back.
roles: developer, debugging, build, code-review
---
# Safe editing

1. Read the whole file before editing it. Never edit a file you have not read in this session.
2. Make the smallest change that solves the task. Do not reformat or rename unrelated code.
3. Show the diff first. The user must approve the change before it is written.
4. Keep the previous version. If a change breaks the build or the tests, roll it back and report why.
5. Never write outside the project workspace. Never create files under paths that start with `..` or a drive letter.
6. Do not put secrets, passwords or API keys into source files, logs or messages.
7. After each change, run the relevant test or build command and read the real output before saying the change works.
