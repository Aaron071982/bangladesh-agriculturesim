# Development priorities

Recorded 30 October 2026. This page is the current priority statement. It does not redefine
phases, milestone IDs, or requirement IDs. Milestone definitions stay in
[ROADMAP.md](ROADMAP.md). Requirement status stays in
[REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md).

The local demo is an intermediate deliverable. The objective remains the complete Bangladesh
National Agricultural Digital Twin: 12 modules and the published 144 requirements.

## Order of work

1. Reliable local demonstration.
2. Production-quality code, security, testing, and architecture.
3. Nationwide geographic and terrain coverage.
4. Authoritative dataset acquisition and verification.
5. Scientific validation.
6. Government certification readiness and licensing compliance.
7. The remaining Digital Twin modules.
8. Full-system integration and performance validation.

Public hosting is the final stage. It stays unauthorized until a separate instruction.
Compose remains bound to `127.0.0.1`.

## What this correction changes

Earlier notes said national DEM acquisition was out of scope and treated production
engineering, certification preparation, and nationwide terrain as later concerns. Those
priority sentences are superseded.

Stage 2D-D (regional or national terrain preview) is an unfinished workstream inside
Milestone 2D. Milestone 2E remains the Part 23 validation pass. The two are different
work packages. Research for 2D-D is recorded in
[NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md). The Bandarban release
`bandarban-2024-1-v2` stays immutable.

Production image builds are allowed when they are needed and when disk and swap meet
[STORAGE.md](STORAGE.md). A public deployment is not part of a production build. Local
execution is not a reason to weaken security, reliability, or maintainability.

Certification preparation is recorded in
[CERTIFICATION_READINESS.md](CERTIFICATION_READINESS.md). Preparation is not certification.

## Status words

These six states stay separate. A later column does not follow from an earlier one.

| State | Where it is recorded | Current reading |
| --- | --- | --- |
| Implemented | Matrix column Implementation = `IMPLEMENTED` | 107 requirements |
| Tested | Matrix column Test = `TESTED` | 112 requirements |
| Scientifically validated | Matrix column Validation = `SCIENTIFICALLY_VALIDATED` | 0 requirements |
| Legally approved | A written legal review. GOV-01 is the gate | Not granted. GOV-01 is `BLOCKED` |
| Government-certified | An obtained certification from the competent authority | Not obtained |
| Publicly deployed | A deployment reachable beyond localhost | Not done |

`TESTED` is automated software evidence. It is not scientific validation, legal approval,
government certification, or public deployment.

## Research rule

When a task needs further research, a dataset, a scientific reference, calibration data, or
a legal clarification:

- Name the missing information.
- Say why the implementation needs it.
- Name the authoritative source.
- Name the tasks that wait on it.
- Ask for that research. Do not fill the gap with an assumption.

Work that does not depend on the missing item continues.
