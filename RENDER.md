# Dedicated Render PostgreSQL

Keep the public sample site separate. `render.yaml` is the free demo. The optional `render-persistent.yaml` creates two new resources under different names. Applying it incurs charges. Committing the file alone does not provision them.

1. Confirm pricing and region with the school. The template selects Singapore, PostgreSQL 17, 0.1 CPU, 256 MB RAM, 1 GB storage and a free web instance. Check [Render pricing](https://render.com/pricing) before approval. This is an entry-level test configuration. The free web service sleeps; choose an always-on plan and size load capacity before operational use.
2. In Render choose **New → Blueprint**, connect `thanoj44/digipay` (previously `23f3001167/digipay`), select branch `render-pilot` and set **Blueprint Path** to `render-persistent.yaml`. Pick a new Blueprint name. Verify the review says **Create** for `digipay-durable` and `digipay-durable-db`. Stop if it proposes changing another service.
3. After budget approval deploy. Render injects private database credentials. External access to PostgreSQL is disabled. The service runs migrations automatically; no public sample accounts are installed. This database starts empty.
4. Save `FIELD_SEED` and `SIGNING_SEED` in a secrets manager outside Git and outside the database. Restores and replacement services require the same field seed. Never paste these values into chat.
5. Check `/health/` and migration logs. Create a fictional test school, redeploy the web service, and sign back in to verify the records survived. Confirm backup retention and test restoring into a separate isolated environment.
6. Limit database privileges, protect privileged accounts, arrange monitoring and recovery, and complete the security, payment and child-privacy reviews in `PILOT.md`. Persistence alone does not authorize payments.

If retaining the existing URL is essential, plan a separate cutover. Provision a new isolated database, attach its four `PG*` references to the existing service and explicitly set `TEMPORARY_PREVIEW` to `"0"` in the active Blueprint. Keep the existing seeds. Schedule downtime, warn users about loss of temporary records and invalidate existing sessions. Do not attach a database belonging to another application.
