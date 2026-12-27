---
name: web-stack
description: Work safely with HTML, CSS, JavaScript, React, Node.js, PHP/Laravel and MySQL projects.
roles: developer, architect
---
# Web stack

- Read the project's README and config (package.json, composer.json, .env.example) before changing anything.
- Never commit real `.env` values. Use `.env.example` for variable names only.
- Laravel/PHP: validate input in requests, use parameter binding or query builders for MySQL, and run `php artisan test` or `phpunit` for verification.
- Node/React: install with the lockfile (`npm ci`), run `npm test` and `npm run build`, and read the output.
- Validate PHP syntax with `php -l` when PHP is installed; otherwise report that PHP is missing.
