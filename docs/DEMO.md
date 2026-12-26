# Demo guide

## Five-minute walkthrough

1. Open the public demo once deployed, or start the backend and frontend using the README instructions. Open the dashboard and show the default OLake repository.
2. Open Repository Intelligence. Show the README, contribution guide, file tree, language breakdown, and setup sections. Follow a GitHub source link.
3. Open Issue Explorer. Search an issue title or description, filter by label and state, and expand the suitability explanation. In the local version, save an issue.
4. Open Contribution Planner to explain the evidence-backed planning workflow. Public demo mode disables generation. Only demonstrate a generated plan if it has been verified in an eligible, privately configured local environment.
5. Open PR Readiness. Paste a public GitHub PR URL, inspect the metadata checks, and point out that tests were not executed. A description alone can be checked offline.
6. In the local version, open My Workspace, change progress, and remove a saved entry. The public demo disables workspace access.

The included screenshots were captured from the local UI. The issue explorer screenshot uses a clearly marked saved snapshot after GitHub rate limiting. Live results and availability may vary.

## Short recording script

For a 60–90 second recording, show the overview, search an issue, open the suitability explanation, and run a PR readiness check. Explain the local planning and workspace features and the public demo limitations. Explain when data is cached or a result is unavailable. Avoid displaying environment files or credentials.

A silent screenshot preview is provided separately when available. It demonstrates the captured screens and does not establish live Gemini operation.

## SWoC submission draft

**Project** OpenSource IQ

**Description** OpenSource IQ helps new open-source contributors explore public GitHub repositories, discover issues using transparent suitability signals, and prepare contribution plans grounded in retrieved source excerpts. Its FastAPI backend integrates Gemini when configured, while a React dashboard presents source links, PR readiness checks, and a local SQLite workspace. The PR checker reports available metadata and clearly identifies checks it cannot verify.

**Project repository** [OpenSource IQ on GitHub](https://github.com/Tejas-Shivaji/opensource-iq)

The repository contains the reviewed source. Add a deployment URL only after verifying it.

## Submission checklist

- Verify the repository link and latest commit.
- Deploy the read-only demo and verify the public URL and health endpoint.
- Attach the product screenshots and a screenshot showing Codex usage. Capture the latter from the Codex interface with private details hidden.
- Record the live workflow if a video is required. Use the preview only as a visual aid.
- Submit the description and verified links through the official challenge form.
