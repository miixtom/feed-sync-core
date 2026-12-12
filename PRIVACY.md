# Public/private project boundary

| Public (this repository) | Private (outside this repository) |
| --- | --- |
| Generic collector code and synthetic tests | Full personal operating instructions and private preferences |
| Public-safe agent instructions, technical plans and checkpoints | User-specific plans, private decisions, agent prompts containing confidential context |
| Sanitized aggregate counts, commit/run references and source health | Raw offers, detailed private diagnostic reports, recipient information and credentials |
| Authenticated opaque state where necessary and already authorized | Any raw observation state or link/price/title mappings |

Use the user's private agent configuration or a separate access-controlled workspace for private materials. Do not create a public issue or PR containing private material. Never embed credentials in a prompt, commit, test fixture, cache or log. Do not automatically grant the public workflow access to private repositories. GitHub Secrets may hold required runtime credentials, never the full instruction document. Keep public workflow privileges minimal.

## Before publishing
Review the complete diff, issue/PR text and generated output; check that it contains no confidential details. Use synthetic fixtures. Public paths reserved for local-only files are ignored and checked by regression tests. Those checks cannot detect every confidential value or prevent a leak that was already pushed. Do not rely on deleting a public file to erase Git history. Stop and report a suspected exposure privately without repeating its contents.

## Working with agents
AGENTS.md is the shared public operating protocol; CLAUDE.md refers to it. Private global instructions are supplied separately by the user or an authorized private environment. Agents must distinguish loaded private instructions from missing or inaccessible ones and preserve the stricter project-specific constraints. No automatic synchronization of private material to this repository.

## Optional external trigger
A separate authorized scheduler may use a fine-grained GitHub token restricted to this public repository with Actions write and metadata read. This permission covers Actions operations for the repository, not a single workflow, so treat it as sensitive, set an expiry and revoke it when no longer needed. No private repository access, Contents write, Telegram secret, or full-scope token is needed. The scheduler uses only fixed public workflow metadata and invokes observe mode, with no public HTTP trigger and no token or response body in logs. The token must be stored as a secret outside GitHub source control. Native schedule and externally triggered scans are distinct evidence; do not claim five-minute monitoring until actual recurring runs are observed.
