# Deploying Hanuman for $0/month (Firebase Hosting + Cloud Run + Neon)

This guide migrates Hanuman off UpCloud onto Google Firebase Hosting (CDN), Google Cloud Run (`australia-southeast1` Sydney), and Neon Free PostgreSQL—keeping all features working while paying **$0/month** under free-tier limits.

---

## 1. Create a Free PostgreSQL Database (Neon)

1. Sign up at [neon.tech](https://neon.tech) (no credit card required).
2. Create a project (choose **Sydney / ap-southeast-2** for Australian data sovereignty) and database named `hanuman`.
3. Copy the pooled connection string (`postgresql://...?sslmode=require`) — this is your new `DATABASE_URL`.
4. *(Optional — migrate existing leads/subscribers from UpCloud before shutting it down)*:
   ```bash
   # Export from UpCloud Managed PostgreSQL
   pg_dump "$OLD_UPCLOUD_DATABASE_URL" --no-owner --no-acl -f hanuman_backup.sql

   # Import into Neon
   psql "$NEW_NEON_DATABASE_URL" -f hanuman_backup.sql
   ```
   *(If you don't have data to migrate, `lead-service` automatically creates all 5 tables on first startup via `db.create_all()`.)*

---

## 2. Create a Firebase / GCP Project

1. Go to [console.firebase.google.com](https://console.firebase.google.com) → **Create project** (e.g. `traintrack-hanuman`).
2. Upgrade the project to the **Blaze (pay-as-you-go)** plan (required for Cloud Run; free tier covers **2M requests/mo**, 180k vCPU-sec, 360k GiB-sec).
3. In Google Cloud Console → **Billing → Budgets & alerts**, create a **$1/month budget alert** so you're notified immediately if usage ever approaches paid territory.
4. Put your project ID into `.firebaserc`:
   ```json
   {
     "projects": {
       "default": "your-actual-firebase-project-id"
     }
   }
   ```
5. Install & log in to CLIs:
   ```bash
   npm install -g firebase-tools
   firebase login
   gcloud auth login
   gcloud config set project your-actual-firebase-project-id
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
   ```

---

## 3. Deploy the Two Cloud Run Backends

### A. `hanuman-lead` (Lead Service)
```bash
gcloud run deploy hanuman-lead \
  --source ./services/lead-service \
  --region australia-southeast1 \
  --allow-unauthenticated \
  --min-instances 0 \
  --max-instances 3 \
  --memory 256Mi \
  --set-env-vars "FLASK_ENV=production,FLASK_DEBUG=0,CORS_ORIGINS=https://traintrack.work;https://www.traintrack.work,DATABASE_URL=YOUR_NEON_DATABASE_URL,SMTP_HOST=YOUR_SMTP_HOST,SMTP_PORT=587,SMTP_USER=YOUR_SMTP_USER,SMTP_PASSWORD=YOUR_SMTP_PASSWORD,SMTP_FROM_EMAIL=noreply@traintrack.work,SMTP_FROM_NAME=TrainTrack,SMTP_TLS=true,SALES_NOTIFY_EMAIL=sales@traintrack.work,UNSUB_EXPORT_KEY=YOUR_UNSUB_KEY,ADMIN_API_KEY=YOUR_ADMIN_KEY"
```
*(Tip: because `CORS_ORIGINS` contains a comma, pass env vars via an `--env-vars-file lead-env.yaml` file instead of `--set-env-vars` so commas don't split the flag.)*

### B. `hanuman-gateway` (Gateway Service)
```bash
gcloud run deploy hanuman-gateway \
  --source ./services/gateway-service \
  --region australia-southeast1 \
  --allow-unauthenticated \
  --min-instances 0 \
  --max-instances 3 \
  --memory 256Mi \
  --env-vars-file gateway-env.yaml
```
Where `gateway-env.yaml` (keep untracked / outside git!) contains:
```yaml
TRAINTRACK_AUTH_URL: "https://app.traintrack.work"
TRAINTRACK_FRONTEND_URL: "https://app.traintrack.work"
TRAINTRACK_DB_URL: "postgresql://..."
PORTAL_URL: "https://traintrack.work"
SSO_COOKIE_DOMAIN: ".traintrack.work"
SSO_COOKIE_SECURE: "true"
CORS_ORIGINS: "https://traintrack.work,https://www.traintrack.work"
SMTP_HOST: "smtp.your-provider.com"
SMTP_PORT: "587"
SMTP_USER: "..."
SMTP_PASSWORD: "..."
SMTP_FROM_EMAIL: "noreply@traintrack.work"
SMTP_FROM_NAME: "TrainTrack"
SMTP_TLS: "true"
```

---

## 4. Build & Deploy Frontend to Firebase Hosting

```bash
cd frontend
npm ci
npm run build
cd ..
firebase deploy --only hosting
```

Test everything on the temporary `https://<project-id>.web.app` URL first:
- Homepage loads & routes work (including 404 fallback)
- `GET /health` returns `{"status":"healthy","service":"lead-service"}`
- `GET /api/leads` returns `401` without `X-Admin-Key` and `200` with it
- Submit a test audit booking & contact form
- Test `/unsubscribe?email=test@example.com`
- Test `/manage` login (if TrainTrack is running)

---

## 5. Connect Custom Domain (`traintrack.work`)

1. In Firebase Console → **Hosting → Add custom domain** → enter `traintrack.work` (and `www.traintrack.work` redirecting to `traintrack.work`).
2. Update the `A` / `TXT` DNS records at your domain registrar to point from your **UpCloud IP** to the **Firebase Hosting IPs**.
3. Wait for Firebase to provision the free SSL certificate (usually 15–60 minutes) and verify `https://traintrack.work` works end-to-end.

---

## 6. Shutting Down UpCloud (Stop Getting Charged)

Once `https://traintrack.work` is verified working on Firebase Hosting + Cloud Run for 24 hours:

1. **Back up everything first** (if not already done):
   - Export the UpCloud Hanuman PostgreSQL database (`pg_dump`) and save a local copy.
   - Save `/opt/hanuman/.env` locally (securely) so you keep your SMTP, `ADMIN_API_KEY`, and `UNSUB_EXPORT_KEY` values.
2. **Disable the UpCloud GitHub Actions workflow**:
   - Delete or disable `.github/workflows/deploy.yml` (so future pushes to `master` don't try to SSH into the deleted UpCloud server and fail CI).
3. **Check if TrainTrack LMS (`app.traintrack.work`) shares anything on UpCloud**:
   - **Important:** Only delete the **Hanuman** server and **Hanuman** Managed PostgreSQL instance! If your TrainTrack LMS (`app.traintrack.work`) runs on a separate UpCloud server/DB, leave those untouched (or shut them down too if you're pausing TrainTrack until you sign a client).
4. **Delete billable UpCloud resources** (stopping a server is NOT enough—UpCloud still bills for storage/IPs until deleted!):
   - **Servers** → Stop and **Delete** the Hanuman server (including its attached storage volume).
   - **Databases** → **Delete** the Hanuman Managed PostgreSQL service (after verifying Neon has your data).
   - **Network / Public IPs** → Release any detached floating/public IP addresses.
   - **Backups / Snapshots** → Delete any old server snapshots or storage backups so they don't keep accruing storage charges.
5. **Verify in UpCloud Billing**:
   - Check **Account → Billing / Current usage** the next day to confirm hourly charges for Hanuman have dropped to `$0.00`.
