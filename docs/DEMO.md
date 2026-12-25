# Demo guide

## Five-minute walkthrough

1. Start the backend and frontend using the README instructions. Open the dashboard and show the default OLake repository.
2. Open Repository Intelligence. Show the README, contribution guide, file tree, language breakdown, and setup sections. Follow a GitHub source link.
3. Open Issue Explorer. Search an issue title or description, filter by label and state, and expand the suitability explanation. Save an issue.
4. Open Contribution Planner with a real issue number. With a configured Gemini key, generate a plan and show the evidence links, excerpts, proposed steps, and tests. Save the plan. Without a key, show the unavailable message and explain the setup requirement.
5. Open PR Readiness. Paste a public GitHub PR URL, inspect the metadata checks, and point out that tests were not executed. A description alone can be checked offline.
6. Open My Workspace, change progress, and remove a saved entry.

The included screenshots were captured from the local UI. The issue explorer screenshot uses a clearly marked saved snapshot after GitHub rate limiting. Live results and availability may vary.

## Short recording script

For a 60–90 second recording, show the overview, search an issue, open the suitability explanation, demonstrate a real generated plan if credentials are configured, and run a PR readiness check. Finish by showing the saved workspace. Explain when data is cached or a result is unavailable. Avoid displaying environment files or credentials.

A silent screenshot preview is provided separately when available. It demonstrates the captured screens and does not establish live Gemini operation.

## SWoC submission draft

**Project** OpenSource IQ

**Description** OpenSource IQ helps new open-source contributors explore public GitHub repositories, discover issues using transparent suitability signals, and prepare contribution plans grounded in retrieved source excerpts. Its FastAPI backend integrates Gemini when configured, while a React dashboard presents source links, PR readiness checks, and a local SQLite workspace. The PR checker reports available metadata and clearly identifies checks it cannot verify.

**Project repository** [OpenSource IQ on GitHub](https://github.com/Tejas-Shivaji/opensource-iq)

The repository link refers to the existing remote. Publish the reviewed local changes after approval before submitting it as the completed version. Add a verified deployment URL only after deployment.

## Submission checklist

- Review and publish the local source changes with the owner's approval.
- Configure a Gemini key privately and verify one real plan.
- Deploy behind access control, then verify the public URL if the challenge requires it.
- Attach the product screenshots and a screenshot showing Codex usage. Capture the latter from the Codex interface with private details hidden.
- Record the live workflow if a video is required. Use the preview only as a visual aid.
- Submit the description and verified links through the official challenge form.
