# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting: **Security** tab -> **Report a vulnerability** on
https://github.com/SenjuWoo/MonsterHunter-Forge. Please do not open a public issue for a security problem, and do not
include personal paths, Steam account data or credentials in a report.

## Scope

Monster Hunter Forge runs locally, opens no network connections and needs no credentials. It scaffolds, validates and
packages game mods, reads the game install read-only, and writes only inside the project folder you give it. Only
`mhforge install` writes into a game folder. External tools are started with argument lists (never a shell string).
