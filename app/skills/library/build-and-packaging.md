---
name: build-and-packaging
description: Run a project's real build, detect missing toolchains, and verify the produced artifact.
roles: build, developer
---
# Build and packaging

1. Identify the build from the project: `build_windows.bat`, `pyproject.toml`, `package.json` scripts, `composer.json`, `gradlew`.
2. Check the toolchain first (python, node, php, java/gradle, Android SDK). If something is missing, say exactly what and how to install it. Do not fake a build.
3. Run the build. Keep the log.
4. Verify the artifact: the file exists, has a sensible size, and runs its smoke test if one exists.
5. Never claim an EXE, APK or bundle was built unless the file exists and was checked.
