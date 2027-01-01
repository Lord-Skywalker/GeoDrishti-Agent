# GeoDrishti | Flood reporting and response coordination

**A mobile-first pilot for Majuli, Assam, India.** Residents can document flooding from a phone. Reviewers can verify the evidence, assign a team and leave a clear next action for the incoming shift.

[Open GeoDrishti](https://geodrishti-majuli-production.up.railway.app/) · [View pilot source](https://github.com/Lord-Skywalker/GeoDrishti-Agent/tree/deploy-majuli) · [Monitoring runs](https://github.com/Lord-Skywalker/GeoDrishti-Agent/actions/workflows/pilot.yml)

> **Pilot status** — GeoDrishti has been tested with simulated reports. A receipt confirms submission only. The app does not dispatch emergency teams or issue official flood warnings. For official alerts, see [NDMA Sachet](https://sachet.ndma.gov.in/).

## From a phone to the next shift

1. **Report.** A resident supplies GPS or manual coordinates, observation time, water depth and a site photograph. After consenting to private storage and review, they submit without an account and receive a unique receipt.
2. **Verify.** A signed-in reviewer checks the photograph, location and timing. If the location is unclear or the report looks like a duplicate, the reviewer can leave a note explaining what needs confirmation.
3. **Assign.** Once verified, the incident can be assigned to a team directly from the queue. The reviewer records the next action and coordinates with the team outside the app.
4. **Hand over.** The incoming reviewer sees how long each report has waited, who owns it and what needs to happen next. Closed follow-ups leave the active queue.

### Example shift handover

These examples use fictional rehearsal reports.

| Queue | Location | What the incoming reviewer sees |
| --- | --- | --- |
| Needs verification | North Landing | Confirm whether the pin refers to the north or south landing. |
| Needs assignment | School Lane | Water across the entrance. Verified and awaiting a team. |
| In progress | West Footbridge | Practice Team West owes an inspection update. Call back in 15 minutes. |

[Open the reviewer queue](https://geodrishti-majuli-production.up.railway.app/admin/api/floodreport/handover/) · Staff sign-in required

## How it works

```mermaid
flowchart LR
    A[Resident on a phone] --> B[React report form]
    B -->|HTTPS POST| C[Django REST Framework]
    C -->|Validated report| D[(Supabase PostgreSQL)]
    E[Authorized reviewer] --> F[Django handover queue]
    F <-->|Review and follow-up| D
```

Railway hosts the web application. Supabase stores reports and photographs independently of the application server.

- **Submission safety.** The public endpoint accepts submissions without exposing a list of reports. The backend validates inputs, processes images with Pillow and uses SHA-256 fingerprints to detect exact duplicate processed photographs. Different photos of the same event still require human review.
- **Concurrent updates.** A revision check prevents a reviewer working from an outdated queue from silently overwriting another reviewer's changes.
- **Monitoring.** GitHub Actions runs three times daily. It checks database connectivity with a restricted login and monitors Railway during the trial transition. After the transition window, it checks application health and the reviewer sign-in redirect. Failed checks can open a GitHub issue. Actual trial-expiry recovery remains unverified.

## Explore the code

The deployed pilot and the research prototype live on separate branches. **Choose [`deploy-majuli`](https://github.com/Lord-Skywalker/GeoDrishti-Agent/tree/deploy-majuli) for the mobile reporting app.** A default clone opens `main`.

| Component | Source |
| --- | --- |
| React form and GPS capture | [Report.jsx](https://github.com/Lord-Skywalker/GeoDrishti-Agent/blob/deploy-majuli/frontend/src/Report.jsx) |
| Validation, photo processing and duplicate detection | [intake.py](https://github.com/Lord-Skywalker/GeoDrishti-Agent/blob/deploy-majuli/backend/api/intake.py) |
| Report storage and review state | [models.py](https://github.com/Lord-Skywalker/GeoDrishti-Agent/blob/deploy-majuli/backend/api/models.py) |
| Assignment and handover | [admin.py](https://github.com/Lord-Skywalker/GeoDrishti-Agent/blob/deploy-majuli/backend/api/admin.py) · [Queue template](https://github.com/Lord-Skywalker/GeoDrishti-Agent/blob/deploy-majuli/backend/api/templates/admin/handover.html) |
| Scheduled monitoring on `main` | [Workflow](.github/workflows/pilot.yml) · [Checks](.github/operations/pilot.py) · [Tests](.github/operations/test_pilot.py) |

## Why the project changed direction

GeoDrishti began as a research prototype under **NIT Silchar Research**. It combined Google Earth Engine, satellite imagery and a multi-agent assistant to explore erosion and flooding in Majuli.

Satellite observations can show water expansion without establishing whether a particular road, school or home flooded. Limited verified local observations made village-level predictions difficult to validate. The pilot focuses on collecting evidence and tracking follow-up. Verified observations could support future research, but the pilot makes no village-level prediction claims.

[Original research documentation and setup instructions](https://github.com/Lord-Skywalker/GeoDrishti-Agent/blob/168911b609b0be7dafb4232601265cb945debe81/README.md)

**Authors** · Anubhav and Subhasish Dey
