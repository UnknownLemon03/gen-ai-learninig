# NovaPay Internal Engineering Handbook

## 1. Company & Architecture Overview
NovaPay is a payment-processing platform founded in 2021 and headquartered in Bengaluru, India.
The backend is split into three core services:
- **AuthGate**: Handles OAuth2 tokens and API key validation (written in Go 1.22).
- **LedgerCore**: Records double-entry transactions in PostgreSQL 16.
- **NotifyHub**: Sends webhooks and email alerts via RabbitMQ queues.

All internal microservices communicate over gRPC using mutual TLS (mTLS). Public client traffic enters through Envoy Proxy on port 443.

## 2. Local Development Setup
To run NovaPay locally, engineers must install Docker Desktop 4.28+ and Python 3.12 with `uv`.
Local databases run on non-standard ports to avoid conflicts:
- PostgreSQL: port `5439` (username: `novadev`, database: `ledger_local`)
- Redis Cache: port `6385`
- RabbitMQ Management UI: port `15678`

Never commit `.env.local` files to Git. Sample environment variables are stored in `.env.example` at the repository root.

## 3. Rate Limits & API Quotas
NovaPay enforces tiered rate limits per API key:
- **Sandbox Tier**: 60 requests per minute, max payload 512 KB.
- **Starter Tier**: 300 requests per minute, max payload 2 MB.
- **Enterprise Tier**: 5,000 requests per minute, max payload 10 MB.

**Important Exception:** Webhook retry callbacks from `/v2/webhooks/replay` do **not** count toward the Sandbox or Starter rate limits, but they are capped at 200 retries per hour per merchant.

If a client exceeds their rate limit, AuthGate returns HTTP `429 Too Many Requests` with a `Retry-After` header in seconds.

## 4. Deployment & Release Schedule
NovaPay uses trunk-based development on the `main` branch.
- **Staging Deployments**: Automatic on every merged PR into `main`.
- **Production Deployments**: Happen every **Tuesday and Thursday at 11:00 AM IST**.
- **Freeze Window**: No production deployments are allowed on Fridays after 2:00 PM IST or during the last 3 days of any quarter.

Hotfixes require approval from **two** Staff Engineers and must be tagged with `hotfix-v*` before CI/CD triggers an emergency rollout.

## 5. Incident Response & On-Call Policy
On-call rotations run weekly, starting Monday at 9:00 AM IST and ending the following Monday at 9:00 AM IST.
Incident severity levels:
- **SEV-1 (Critical)**: Complete payment outage or data loss. Response SLA: **5 minutes**. Escalate immediately in `#inc-sev1` and page the VP of Engineering if unresolved after 30 minutes.
- **SEV-2 (High)**: Partial degradation or webhook delays > 10 minutes. Response SLA: **15 minutes**.
- **SEV-3 (Low)**: Minor UI bug or non-blocking alert. Response SLA: **Next business day**.

Post-incident blameless postmortems (RCAs) are mandatory for all SEV-1 and SEV-2 incidents and must be published in Confluence within **48 hours** of resolution.

## 6. Security & Data Retention
All cardholder metadata is tokenized using AES-256-GCM before touching LedgerCore. Raw CVV codes are **never** stored in memory or disk after authorization completes.
Log retention policy:
- Application logs (Datadog): retained for **30 days**.
- Audit & financial transaction logs (S3 Glacier): retained for **7 years** to comply with RBI guidelines.

Access to production databases requires a temporary 2-hour JIT (Just-In-Time) token approved via Slack command `/jit-access prod-db`.

## 7. Team Contacts & Ownership
- **Platform & Infra**: `#help-platform` (Lead: Priya Nair)
- **Payments & Ledger**: `#help-ledger` (Lead: Arjun Mehta)
- **Security & Compliance**: `security@novapay.internal` (Lead: Elena Rostova)


## 8. Compensation, Job Roles & Salary Bands
NovaPay structures engineering and product compensation across transparent levels (L1 through L6). Salaries are benchmarked annually in March against Indian tier-1 fintech peers.

- **L1 (Junior Software Engineer)**: Base salary range ₹12,00,000 – ₹16,00,000 per annum, plus 5% annual performance bonus and standard ESOP grant (4-year vesting with 1-year cliff). Focuses on well-scoped feature tickets, unit tests, and bug fixes under mentorship.
- **L2 (Software Engineer)**: Base salary range ₹18,00,000 – ₹26,00,000 per annum, plus 10% performance bonus. Expected to own small services end-to-end, participate in on-call rotations after 90 days, and write clear technical design docs.
- **L3 (Senior Software Engineer)**: Base salary range ₹30,00,000 – ₹44,00,000 per annum, plus 15% performance bonus. Leads cross-service initiatives, mentors L1/L2 engineers, reviews production architecture, and acts as primary incident commander for SEV-2 issues.
- **L4 (Staff Software Engineer)**: Base salary range ₹48,00,000 – ₹68,00,000 per annum, plus 20% bonus and accelerated ESOP refreshers. Owns company-wide technical strategy across multiple teams, approves hotfix rollouts, and resolves systemic scalability bottlenecks.
- **L5 (Principal Engineer)**: Base salary range ₹72,00,000 – ₹95,00,000 per annum. Advises CTO and VP of Engineering on multi-year platform architecture, regulatory compliance engineering, and build-vs-buy decisions.

Payroll is processed on the last working day of every month. Salary slips and Form 16 tax documents are downloadable from the internal HR portal (`hr.novapay.internal`).

## 9. Employee Benefits, Leave & Remote Work Policy
NovaPay operates on a hybrid model: Bengaluru-based employees work from the Indiranagar office on Tuesdays, Wednesdays, and Thursdays, while Mondays and Fridays are remote-friendly. Fully remote exceptions require VP approval.

### Leave Entitlements
- **Privilege / Earned Leave**: 20 days per calendar year, accrued monthly. Up to 10 unused days carry forward into the next year; excess days are encashed in January payroll.
- **Sick & Wellness Leave**: 12 days per year, no doctor's certificate required for absences under 3 consecutive days.
- **Parental Leave**: 26 weeks of paid maternity leave and 6 weeks of paid paternity/secondary caregiver leave, usable within 12 months of birth or adoption.
- **Bereavement & Emergency Leave**: 7 paid days per occurrence.
- **Public Holidays**: 10 fixed national/regional holidays plus 2 optional floating holidays chosen by the employee.

### Perks & Reimbursements
- **Home Office Stipend**: One-time reimbursement of ₹45,000 upon joining for ergonomic chair, desk, monitor, or noise-canceling headphones.
- **Learning & Certification Budget**: ₹60,000 per year for conferences, online courses, books, and cloud/AI certifications.
- **Health Insurance**: Comprehensive family floater coverage of ₹10,00,000 covering employee, spouse, up to two children, and parents, with zero co-pay for network hospitals.
- **Meal & Commute Allowance**: Daily catered lunch in the Indiranagar office and ₹3,500/month cab/metro reimbursement for hybrid days.

## 10. Detailed Microservice Architecture & Data Flows
NovaPay processes over 4.2 million daily payment authorizations with a p99 end-to-end latency budget of 180 milliseconds.

### AuthGate (Go 1.22)
AuthGate sits immediately behind Envoy Proxy and terminates internal service authentication.
- **Token Format**: Uses asymmetric EdDSA (`Ed25519`) signed JWTs with a 15-minute access TTL and 14-day rotating refresh tokens stored in Redis cluster (`db=0`).
- **API Key Format**: Live merchant keys begin with `np_live_` followed by 32 base62 characters; sandbox keys begin with `np_test_`. Only the SHA-256 hash and last 4 characters are stored in PostgreSQL.
- **Circuit Breaker**: If Redis latency exceeds 12 ms for 30 consecutive seconds, AuthGate falls back to an in-memory LRU cache (max 50,000 active keys, 60-second TTL) to avoid blocking merchant checkouts.

### LedgerCore (Python 3.12 / FastAPI + PostgreSQL 16)
LedgerCore is the system of record for every rupee moved on NovaPay. It enforces strict double-entry bookkeeping where every transaction creates at least two balanced `ledger_entries` rows (one debit, one credit) whose sum equals zero per currency.
- **Idempotency**: Every `POST /v2/charges` and `POST /v2/payouts` request must include an `Idempotency-Key` UUIDv4 header. Keys are cached for 24 hours; duplicate requests with identical payloads return the original HTTP response without re-executing database writes. Mismatched payloads with an existing key return `409 Conflict`.
- **Partitioning**: The `ledger_entries` table is range-partitioned monthly by `created_at` (`ledger_entries_2026_12`, etc.). Queries spanning more than 90 days are routed automatically to a read-only ClickHouse analytics replica to protect transactional IOPS.
- **Settlement Batches**: Merchant settlements run nightly at 1:30 AM IST via NEFT/IMPS/RTGS banking rails. Failed payouts automatically retry at 6:00 AM IST and 2:00 PM IST before transitioning to `MANUAL_REVIEW`.

### NotifyHub (Node.js 22 / TypeScript + RabbitMQ)
NotifyHub consumes domain events (`payment.succeeded`, `payment.failed`, `refund.processed`, `dispute.opened`) from RabbitMQ topic exchanges.
- **Webhook Delivery**: Signs every outbound HTTP POST payload with HMAC-SHA256 in the `X-NovaPay-Signature` header. Merchants must respond with `2xx` within 5 seconds.
- **Exponential Backoff**: Failed deliveries retry at 1m, 5m, 15m, 1h, 4h, and 12h intervals. After 6 consecutive failures, the webhook endpoint is marked `DEGRADED` and an email alert is sent to the merchant's technical contact.
- **Dead Letter Queue (DLQ)**: Messages exhausting all retries move to `notifyhub.dlq` and trigger a PagerDuty/Slack warning if queue depth exceeds 500 messages.

## 11. Database Schema & Indexing Standards
All PostgreSQL schema migrations are managed using **Alembic** in Python services and **Atlas** in Go services. Direct `ALTER TABLE` commands in production are strictly prohibited.

1. **Primary Keys**: Use UUIDv7 (time-ordered UUIDs) for all transactional tables (`transactions`, `merchants`, `payouts`, `disputes`) to prevent B-tree index fragmentation during high-volume inserts.
2. **Timestamps**: Every table must include `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()` and `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`. All timestamps are stored in UTC; timezone conversion to IST happens only in frontend dashboards or scheduled batch reports.
3. **Zero-Downtime Migrations**:
   - Never add a `NOT NULL` column without a default value in a single migration on tables exceeding 1 million rows.
   - Always create indexes using `CREATE INDEX CONCURRENTLY` outside transaction blocks so table writes are never locked.
   - Column drops require a two-release cycle: first remove all application references and deploy, then drop the column in the following week's release.
4. **Connection Pooling**: Services connect through PgBouncer in `transaction` pooling mode with `max_client_conn=2000` and `default_pool_size=40` per service pod.

## 12. Caching, Queues & Performance Tuning
NovaPay relies on Redis 7.2 (clustered mode) and RabbitMQ 3.13 for low-latency state and asynchronous workloads.

### Redis Key Conventions & TTLs
All Redis keys follow the pattern `{service}:{env}:{entity}:{id}` (for example, `authgate:prod:ratelimit:merch_98a1`).
- **Rate Limit Buckets**: Sliding-window counters stored as sorted sets or Lua-scripted token buckets with 60-second TTLs.
- **Idempotency Locks**: Short-lived distributed locks (`SET key val NX PX 10000`) prevent race conditions when two identical checkout requests arrive within milliseconds.
- **Merchant Config Cache**: Cached for 5 minutes; invalidated immediately via pub/sub channel `config.invalidated` whenever an admin updates fee rules or webhook URLs.

### RabbitMQ Queue Policies
- **Quorum Queues**: All financial event queues (`settlement.commands`, `ledger.reconcile`) must use Quorum Queues (`x-queue-type: quorum`) across 3 availability zones for durability.
- **Prefetch Limits**: Workers must set `prefetch_count` between `10` and `25` so a single slow consumer does not starve other pods.
- **Message Size Limit**: Payloads larger than 128 KB must be uploaded to an encrypted S3 bucket, passing only the S3 object URI inside the RabbitMQ message.

## 13. Feature Flags, Experimentation & Testing Standards
NovaPay uses an internal feature-flag service called **ToggleBox** backed by Redis and a PostgreSQL audit log.

- **Flag Types**:
  - *Release Flags*: Short-lived toggles wrapping unfinished features merged to `main`. Must be removed within 30 days of 100% rollout.
  - *Kill Switches*: Permanent circuit-breaker flags (e.g., `disable_upi_autopay`, `fallback_sms_provider_b`) allowing on-call engineers to shed load or switch vendors in under 10 seconds without a code deploy.
- **Testing Pyramid**:
  - **Unit Tests**: Minimum 80% line coverage on business logic; mocked external HTTP/DB boundaries.
  - **Integration Tests**: Run against real ephemeral Docker containers (`testcontainers`) for PostgreSQL, Redis, and RabbitMQ in GitHub Actions.
  - **Load Tests**: Executed weekly in staging using **k6** simulating 2,500 requests/second for 15 minutes before major bank-partner integrations.
  - **Contract Tests**: Protobuf breaking-change checks run automatically via `buf breaking` on every PR touching `.proto` files.

## 14. Disaster Recovery, Backups & Business Continuity
NovaPay maintains a multi-AZ active-active deployment in AWS `ap-south-1` (Mumbai) with a warm standby disaster-recovery region in `ap-south-2` (Hyderabad).

- **RPO & RTO Targets**:
  - **LedgerCore (Tier-0)**: Recovery Point Objective (RPO) = **0 seconds** (synchronous WAL replication within region, < 5 seconds async cross-region); Recovery Time Objective (RTO) = **15 minutes**.
  - **AuthGate & NotifyHub (Tier-1)**: RPO = **1 minute**; RTO = **30 minutes**.
- **Backup Schedule**:
  - Automated PostgreSQL physical snapshots run every 6 hours and are encrypted with AWS KMS customer-managed keys.
  - Continuous WAL archiving to S3 allows Point-In-Time Recovery (PITR) to any second within the past 35 days.
- **GameDays**: Every quarter, the Platform & Infra team runs a scheduled Chaos Engineering "GameDay" where a primary database node or availability zone is intentionally terminated in staging (and once per half-year in controlled production) to verify automated failover and runbook accuracy.

## 15. Compliance, Fraud Detection & Risk Rules
As a regulated Indian payment aggregator, NovaPay adheres to **PCI-DSS v4.0**, **RBI Payment Aggregator Guidelines**, and **ISO 27001**.

### Automated Fraud Engine (RiskShield)
Before LedgerCore commits a transaction, RiskShield scores it in under 25 ms using rule heuristics plus a gradient-boosted model:
- **Velocity Checks**: Flags cards or UPI VPAs attempting more than 5 transactions in 60 seconds or exceeding ₹2,00,000 across unrelated merchants within 10 minutes.
- **Geo-IP Mismatch**: Adds +35 risk points when the BIN issuing country differs from the client IP country and device fingerprint is unseen.
- **Action Thresholds**:
  - Score `0 – 49`: Auto-approve.
  - Score `50 – 79`: Trigger 3DS2 / OTP step-up challenge.
  - Score `80 – 100`: Hard decline (`RISK_BLOCKED`) and log to `#fraud-alerts`.

### Chargebacks & Disputes
When a cardholder raises a dispute, NotifyHub alerts the merchant within 60 seconds. Merchants have **5 calendar days** to upload compelling evidence (delivery receipt, IP logs, signed invoice) via the Merchant Dashboard or `POST /v2/disputes/{id}/evidence`. Unanswered disputes auto-resolve in the customer's favor and debit the merchant's reserve balance.

## 16. Merchant Onboarding, Pricing & Fee Structure
New merchants undergo automated KYC/KYB verification before receiving `np_live_` API credentials.
- **Required KYC Documents**: PAN card, GST registration certificate, Certificate of Incorporation (for Pvt Ltd/LLP), cancelled cheque for settlement bank account, and authorized signatory Aadhaar/Passport.
- **Standard Transaction Fees**:
  - **UPI**: 0% (zero MDR for standard P2M transactions under regulatory guidelines; platform fee ₹0.50 per payout).
  - **Debit Cards (RuPay)**: 0.40% per transaction.
  - **Credit Cards (Visa / Mastercard)**: 1.95% + GST per transaction.
  - **NetBanking**: 1.50% per transaction.
  - **International Cards**: 3.25% + ₹5.00 currency conversion fee.
- **Settlement Cycle**: `T+1` business days for verified low-risk merchants; `T+3` business days during the first 30 days for newly onboarded merchants.

## 17. Customer Support Escalation & SLAs
NovaPay's Merchant Support team operates 24x7 in three shifts from Bengaluru and Pune.
- **Tier 1 (Frontline Support)**: Handles dashboard navigation, API key resets, webhook log lookups, and standard settlement status queries. First-response SLA: **30 minutes** for Enterprise, **4 hours** for Starter.
- **Tier 2 (Technical Integration Engineers)**: Debugs SDK errors, signature mismatch (`401 Invalid HMAC`), idempotency conflicts, and bank-rail timeouts using Datadog traces. Escalation SLA: **1 hour**.
- **Tier 3 (Backend On-Call Engineers)**: Engaged only when Tier 2 confirms a platform bug, stuck settlement batch, or bank gateway outage.

Support tickets are tracked in Jira Service Management (`SUP-*`) and automatically linked to Slack threads in `#support-escalations`.

## 18. Travel, Expense & Procurement Guidelines
Employees traveling for client meetings, bank partner audits, or engineering conferences follow standard reimbursement limits:
- **Flights**: Economy class booked at least 7 days in advance via the corporate travel portal.
- **Hotels**: Up to ₹7,500/night in metro cities (Bengaluru, Mumbai, Delhi NCR) and ₹5,000/night in non-metro cities.
- **Meals**: Up to ₹1,800/day per person (alcohol is non-reimbursable).
- **Software & SaaS Procurement**: Any new paid SaaS tool or cloud vendor exceeding ₹25,000/month requires security review by Elena Rostova (`security@novapay.internal`) and budget sign-off from Finance before signing a contract. Expense claims must be submitted within 15 days of travel completion with GST invoices attached.

## 19. Glossary of Internal NovaPay Terms
- **BIN**: Bank Identification Number (first 6–8 digits of a payment card identifying the issuing bank).
- **Dead Letter Queue (DLQ)**: A quarantine queue holding RabbitMQ messages that failed all retry attempts.
- **Idempotency Key**: A client-generated UUIDv4 preventing duplicate charges when network retries occur.
- **JIT Token**: Just-In-Time temporary database credential valid for 2 hours.
- **MDR**: Merchant Discount Rate (percentage fee charged on card/payment processing).
- **mTLS**: Mutual TLS, where both client and server microservices verify each other's X.509 certificates.
- **PITR**: Point-In-Time Recovery, restoring a PostgreSQL database to an exact second using WAL logs.
- **Settlement Cycle (`T+1`)**: Funds captured on day `T` are transferred to the merchant's bank account on the next business day.
- **3DS2**: 3-D Secure 2.0 authentication protocol used for cardholder OTP/biometric verification.

## 20. Frequently Asked Questions (Engineering & Operations)
**Q: Why did my local Docker Compose fail to connect to Postgres on port 5432?**
A: NovaPay runs local PostgreSQL on port `5439` (not `5432`) to avoid colliding with system-installed Postgres instances. Update your `DATABASE_URL` in `.env.local` to `postgresql://novadev:novadev@localhost:5439/ledger_local`.

**Q: Can I deploy a hotfix on Friday at 4:00 PM IST?**
A: Standard production deployments are frozen on Fridays after 2:00 PM IST. An emergency hotfix is only allowed if tagged `hotfix-v*` and approved by **two** Staff Engineers.

**Q: How long are card CVV codes stored?**
A: Raw CVV codes are **never** stored in memory or on disk after authorization completes. Cardholder metadata is tokenized with AES-256-GCM.

**Q: What happens if a merchant's webhook server is down?**
A: NotifyHub retries with exponential backoff (1m, 5m, 15m, 1h, 4h, 12h). After 6 failures, the endpoint is marked `DEGRADED`, the merchant receives an email alert, and failed events move to `notifyhub.dlq`.

**Q: Who do I contact if I suspect a production data leak or security vulnerability?**
A: Immediately email `security@novapay.internal` (Lead: Elena Rostova) and post in `#inc-sev1` if active exploitation is suspected. Do not share sensitive payloads or customer PII in public Slack channels.

**Q: How do I request temporary production database read access?**
A: Run `/jit-access prod-db` in Slack. Once approved by your team lead or on-call Staff Engineer, you receive a 2-hour read-only credential. All queries executed during a JIT session are logged to the immutable S3 Glacier audit trail for 7 years.


## 21. Kubernetes, Observability & Alerting Stack
NovaPay runs all production microservices on Amazon EKS (Kubernetes 1.30) across three availability zones in `ap-south-1`. Every service uses Helm charts stored in the `novapay-infra` monorepo.

### Pod Resource & Scaling Rules
- **Horizontal Pod Autoscaler (HPA)**: AuthGate and LedgerCore scale on CPU utilization (target 65%) and custom Prometheus metrics (`http_requests_per_second` > 400 per pod). Minimum replicas: 4 for Tier-0 services, 2 for Tier-1 services.
- **Pod Disruption Budgets (PDB)**: Every critical deployment defines `minAvailable: 75%` so cluster node upgrades never take down merchant traffic.
- **Graceful Shutdown**: Services listen for `SIGTERM`, stop accepting new Envoy connections immediately, and drain in-flight gRPC/database requests for up to 25 seconds before exiting.

### Metrics, Logs & Distributed Tracing
- **Prometheus & Grafana**: Scrapes `/metrics` every 15 seconds. Key dashboards include *Checkout Golden Signals* (RPS, p50/p95/p99 latency, 5xx error rate) and *PgBouncer Saturation*.
- **OpenTelemetry (OTel)**: Every incoming request at Envoy receives a `traceparent` W3C header. Traces propagate across Go (AuthGate), Python (LedgerCore), and RabbitMQ headers (NotifyHub) into Grafana Tempo with a 10% tail-based sampling rate (100% sampling for any request with `status >= 500` or latency > 500 ms).
- **Datadog Log Pipelines**: Application logs must be structured JSON (`timestamp`, `level`, `service`, `trace_id`, `merchant_id`, `message`). Logging raw PANs, CVVs, Aadhaar numbers, or JWT strings is automatically flagged by CI lint rules and masked at ingestion.

## 22. Public API Error Codes & Troubleshooting Guide
Merchants integrating with NovaPay v2 APIs receive standardized JSON error payloads containing `error.code`, `error.message`, `error.doc_url`, and `request_id`.

- **`AUTH_401_INVALID_KEY`**: The `Authorization: Bearer np_live_...` header is missing, malformed, or revoked.
- **`AUTH_401_INVALID_HMAC`**: Webhook or signed request signature failed HMAC-SHA256 verification. Usually caused by modifying the raw request body (e.g., re-serializing JSON whitespace) before computing the signature.
- **`AUTH_429_RATE_LIMITED`**: Merchant exceeded their tier RPM limit. Check the `Retry-After` response header before retrying.
- **`TXN_400_INVALID_AMOUNT`**: Amount must be an integer in the smallest currency unit (paise for INR, cents for USD). Passing floats like `199.50` instead of `19950` triggers this error.
- **`TXN_402_INSUFFICIENT_FUNDS`**: Issuing bank declined the debit/UPI mandate due to insufficient balance.
- **`TXN_409_IDEMPOTENCY_CONFLICT`**: The same `Idempotency-Key` was reused with a different amount, currency, or destination account.
- **`RISK_403_BLOCKED`**: RiskShield scored the transaction >= 80. Do not auto-retry; ask the customer to use an alternate payment method.
- **`BANK_504_GATEWAY_TIMEOUT`**: Upstream NPCI/UPI switch or card network did not respond within 8 seconds. Safe to query `GET /v2/charges/{id}` after 5 seconds before assuming failure.

## 23. Analytics Warehouse & ClickHouse Architecture
To keep PostgreSQL fast for real-time payments, analytical queries, merchant dashboard charts, and daily reconciliation reports run on **ClickHouse 24.8**.

- **CDC Pipeline**: Debezium captures row-level changes from LedgerCore's PostgreSQL WAL stream and publishes them to Kafka topics (`cdc.ledger.transactions`, `cdc.ledger.payouts`). ClickHouse ingests directly via the Kafka engine into `ReplacingMergeTree` tables.
- **Data Freshness**: End-to-end replication lag from PostgreSQL commit to ClickHouse query visibility is typically **2 to 5 seconds**.
- **Materialized Views**: Pre-aggregated hourly and daily merchant volume rollups (`mv_merchant_daily_gmv`) power the Merchant Dashboard so 90-day revenue charts load in under 80 ms.
- **Retention**: Raw analytical events remain in hot NVMe storage for 18 months before tiering to S3 cold storage.

## 24. Partner Bank & NPCI Integrations
NovaPay connects to multiple acquiring banks and payment rails to maintain > 99.95% payment success rates via smart routing.

- **Smart Payment Router**: If Primary Acquirer A's UPI success rate drops below 92% over a rolling 3-minute window, the router automatically shifts 80% of new UPI intent traffic to Backup Acquirer B.
- **UPI AutoPay**: Supports recurring mandates up to ₹15,000 without additional factor authentication (AFA), and up to ₹1,00,000 with pre-debit notification sent 24 hours in advance.
- **Reconciliation Engine (ReconBot)**: Runs every morning at 7:00 AM IST, matching NovaPay's `ledger_entries` against NPCI/bank MIS settlement files (CSV/SFTP). Any discrepancy exceeding ₹1.00 creates an automatic Jira ticket in `#reconciliation-alerts` assigned to the Payments & Ledger team.

## 25. Internal Developer CLI (`npctl`) Reference
Engineers use the internal CLI tool `npctl` (installed via `uv tool install npctl`) for daily workflows:
- `npctl env check`: Verifies local Docker, Python 3.12, Go 1.22, and port availability (`5439`, `6385`, `15678`).
- `npctl db seed --merchants 20`: Populates local `ledger_local` Postgres with synthetic merchants, API keys, and 5,000 sample transactions.
- `npctl webhook replay --event evt_12345 --target http://localhost:3000/hook`: Replays a recorded staging webhook payload with a fresh HMAC signature to your local server.
- `npctl trace <request_id>`: Fetches the OpenTelemetry span waterfall and Datadog logs for any staging or production `request_id` directly in the terminal.
- `npctl flag list`: Displays all active ToggleBox feature flags and their current percentage rollouts across environments.

## 26. Engineering Onboarding (First 30 Days)
Every new engineer is paired with an onboarding buddy and follows a structured 30-day ramp-up plan:
- **Week 1**: Complete laptop setup, VPN & AWS SSO access, run `npctl env check`, read the NovaPay Handbook, and ship a first small PR (often fixing a minor bug or adding a test) to staging.
- **Week 2**: Shadow an on-call engineer during incident triage, complete the mandatory PCI-DSS & Secure Coding training module, and review 3 recent postmortems in Confluence.
- **Week 3**: Pick up a scoped feature ticket in your home service (AuthGate, LedgerCore, or NotifyHub) and write a 1-page mini design doc reviewed by your tech lead.
- **Week 4**: Present your design or shipped feature at the Friday Engineering Demo, and complete your 30-day check-in with your Engineering Manager.

## 27. Performance Reviews & Career Growth
Formal performance and promotion cycles run twice a year: **April (Annual)** and **October (Mid-Year)**.
- **Evaluation Criteria**: Impact & Delivery (40%), Technical Craft & Code Quality (25%), Ownership & Reliability (20%), Collaboration & Mentorship (15%).
- **360-Degree Feedback**: Engineers nominate 3–5 peers across engineering, product, and design for written feedback ahead of calibration.
- **Promotion Process**: Moving from L2 to L3 or L3 to L4 requires a written promotion packet documenting 2–3 high-impact projects, architecture docs authored, and consistent performance at the next level for at least two consecutive quarters.

## 28. Office Locations, IT Security & Hardware Policy
- **Bengaluru HQ (Indiranagar, 100 Feet Road)**: Seats 180 employees across 3 floors; houses Engineering, Product, Design, and Executive teams.
- **Pune Hub (Baner)**: Seats 65 employees; houses Merchant Support, Risk Operations, and Reconciliation analysts.
- **Hardware Refresh**: Engineers receive a MacBook Pro (M3/M4 Pro, 36 GB RAM) or equivalent Linux workstation, refreshed every 3 years.
- **Endpoint Security**: Full-disk encryption (FileVault/LUKS), hardware security keys (YubiKey) for AWS/GitHub/production access, and automatic screen lock after 5 minutes of inactivity are mandatory. Lost or stolen devices must be reported to `security@novapay.internal` within 1 hour so remote wipe and token revocation can be triggered immediately.

## 29. Sample Incident Runbook: High `429` or `5xx` Spike on AuthGate
1. **Verify Scope**: Open the *Checkout Golden Signals* Grafana dashboard and check whether errors are isolated to one `merchant_id` (possible traffic spike or abuse) or global across all merchants.
2. **Check Redis Health**: Inspect Redis cluster latency (`authgate:prod:ratelimit:*`). If Redis p99 > 12 ms, verify whether AuthGate's in-memory fallback circuit breaker activated.
3. **Inspect Recent Deploys**: Check `#deployments` for any PR merged to `main` or production rollout in the last 2 hours.
4. **Mitigate**:
   - If a bad deploy is suspected, roll back immediately via Helm (`helm rollback authgate <rev>`).
   - If a single merchant is flooding traffic, apply a temporary edge rate cap in Envoy or raise their tier limit if it is a legitimate flash sale approved by Account Management.
5. **Communicate**: Post status updates every 15 minutes in `#inc-sev1` (or `#inc-sev2`) until metrics return to baseline for 10 consecutive minutes.

## 30. Quick Reference Summary Table
- **Founded**: 2021 in Bengaluru, India
- **Core Services**: AuthGate (Go 1.22), LedgerCore (Python 3.12 / FastAPI / Postgres 16), NotifyHub (Node.js 22 / RabbitMQ)
- **Local Ports**: Postgres `5439`, Redis `6385`, RabbitMQ UI `15678`
- **Production Deploys**: Tuesday & Thursday at 11:00 AM IST (Friday freeze after 2:00 PM IST)
- **On-Call Rotation**: Weekly, Monday 9:00 AM IST to Monday 9:00 AM IST
- **SLAs**: SEV-1 = 5 min, SEV-2 = 15 min, SEV-3 = Next business day
- **Salaries**: L1 (₹12–16L), L2 (₹18–26L), L3 (₹30–44L), L4 (₹48–68L), L5 (₹72–95L)
- **Key Contacts**: Platform (`#help-platform`, Priya Nair), Ledger (`#help-ledger`, Arjun Mehta), Security (`security@novapay.internal`, Elena Rostova)
