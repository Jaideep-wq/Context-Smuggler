# Cloud Scheduler preview

The Phase 5 preview accepts an authenticated `POST /internal/reconcile`. One tick checks the next 24 hours of Calendar events for active connections and queues newly eligible or changed events for background preparation. An unchanged event with a saved briefing requires no retrieval or synthesis.

The preview keeps connections and running jobs in one app process. For a synthetic-account smoke test, run a single persistent instance and sign in once after it starts. Keeping a Cloud Run instance available with CPU outside requests can incur idle costs. Durable connections and Cloud Tasks delivery are required before enabling the schedule for a deployment that scales to zero or runs multiple instances.

## Configure the test job

Enable Cloud Scheduler in the test project. Choose a dedicated scheduler service account in that project. For an IAM-protected Cloud Run service, give that account Cloud Run Invoker on the service and use the Cloud Run service URL as the token audience. See the [Google Cloud HTTP target authentication guide](https://docs.cloud.google.com/scheduler/docs/http-target-auth).

Set `FIRESTORE_BRIEFINGS_ENABLED=true`, `SCHEDULER_SERVICE_ACCOUNT_EMAIL`, and `SCHEDULER_OIDC_AUDIENCE` in the test app. Use the same service account and exact audience in the job. In PowerShell, substitute your project and service values.

```powershell
$project = 'YOUR_TEST_PROJECT'
$region = 'YOUR_SCHEDULER_REGION'
$serviceUrl = 'https://YOUR_SERVICE.run.app'
$schedulerIdentity = "calendar-reconciler@$project.iam.gserviceaccount.com"
$audience = $serviceUrl

gcloud scheduler jobs create http context-smuggler-reconcile `
  --project=$project `
  --location=$region `
  --schedule='*/5 * * * *' `
  --time-zone=Etc/UTC `
  --http-method=POST `
  --uri="$serviceUrl/internal/reconcile" `
  --oidc-service-account-email=$schedulerIdentity `
  --oidc-token-audience=$audience
```

After connecting the synthetic account, leave the app closed and use **Force run** in Cloud Scheduler with a fictional event in the next 24 hours. Check Scheduler execution logs for a successful request, then confirm that Firestore contains the new briefing version before reopening the app. The endpoint reports only aggregate counts for scanned, reconnect-required, and temporarily unavailable connections. Pause the test job when finished.
