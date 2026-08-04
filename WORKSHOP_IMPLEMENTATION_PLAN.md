# Smart Parking Workshop — Implementation Plan

## Implementation progress

Status as of 2026-07-27:

- Phases 0 and 1 are complete for the local workshop scope. The FastAPI/PostgreSQL state machine, time-range availability, simulated booking hold/refund, sessions, gate events, observations, reviews, audit logs, revenue reports and Alembic migrations are implemented.
- Phase 2 infrastructure source is cost-optimized for the 100 USD credit balance: CDK defines S3, VPC with one NAT and a free S3 gateway endpoint, direct RDS PostgreSQL, Secrets Manager, Cognito, API Gateway, concurrency-limited FastAPI Lambda, a Rekognition worker for slot occupancy only, IAM grants, short-retention CloudWatch logs and CloudFront. RDS Proxy was removed. CDK synth/diff passed and account `039293892409` was bootstrapped in `ap-southeast-1`; the application stack remains pending.
- Phases 3 through 6 are complete for the required Workshop UI. The Next.js + Fluent UI application has guarded User/Admin routes, Cognito registration/confirmation/password reset, real booking UX, QR display/scanning, browser webcam capture, local/S3 image upload, mandatory manual plate entry backed by separate check-in and check-out photos, normalized plate matching, QR-based Admin checkout confirmation, monitored-slot occupancy detection with YOLO/Rekognition, current-session camera and estimated-fee status, parking-lot/slot management, session timelines, filtered history, a dedicated audit-log page, per-service AWS connection checks and fee-level CSV export.
- Phase 7 local validation is complete for the implemented UI: 38 backend tests, production frontend build, six browser E2E tests with deterministic API fixtures, Docker PostgreSQL/API smoke tests, migration-at-head verification and idempotent workshop seeding. Admin can persist the active storage provider, AWS Region, S3 bucket, Cognito IDs/activation, AI Lambda name and RDS connection references in PostgreSQL without editing source files. Secret values remain outside the application. Error tests cover camera denial, API network failure, Cognito errors, Rekognition timeout and S3 presign failure. The remaining work is the automatic no-show schedule, Cognito token refresh, application-stack deployment, Cognito Admin provisioning, frontend upload and post-deploy AWS integration testing.

## 1. Goal and target architecture

Build the Smart Parking Workshop MVP from `Workshop.docx` while preserving the existing backend stack:

- Backend: Python + FastAPI.
- Database: PostgreSQL, deployed on Amazon RDS in AWS environments.
- ORM/migrations: SQLAlchemy + Alembic.
- No real payment gateway. Hold, final fee, refund, and extra charge are simulated in PostgreSQL.

Target architecture:

```text
Next.js User/Admin Web
        ↓
Amazon Cognito
        ↓
API Gateway
        ↓
FastAPI on AWS Lambda via Mangum
        ↓
Direct private connection → Amazon RDS PostgreSQL
        ↓
S3 → Lambda AI → Rekognition
        ↓
CloudWatch
```

Decisions:

- One Next.js app with separate User and Admin areas.
- FastAPI runs on Lambda through Mangum; PostgreSQL remains the system of record.
- Cognito becomes the production authentication provider.
- AWS CDK v2 in Python provisions infrastructure.
- S3 stores QR, plate, and parking-slot images.
- Rekognition DetectLabels is used only for AWS slot-occupancy detection; YOLOv8 is the local fallback. Plate OCR is intentionally excluded by the project owner's decision, and gate staff enter plates from captured images.
- The workshop demo uses one entry gate, one exit gate, and one or two monitored slots.

## 2. Existing source: reuse and repair

Reuse:

- FastAPI routers, services, repositories, schemas, and SQLAlchemy setup.
- PostgreSQL, Alembic, parking lots, slots, bookings, QR codes, and vehicle models.
- Basic booking, cancellation, QR generation, QR validation, local camera capture, manual plate entry, and YOLOv8 slot detection.
- Docker Compose PostgreSQL for local development.

Repair before feature work:

- Move all database URLs, secrets, and AWS settings to environment variables.
- Remove duplicate auth-router inclusion.
- Fix the public parking-lot creation service/repository argument mismatch.
- Add the missing `vehicles.image_path` migration.
- Prevent self-registration as `ADMIN`.
- Replace local relative image paths with a storage-provider abstraction.
- Make booking, slot, QR, and status updates transactional.
- Add baseline tests before refactoring the current behavior.

## 3. Domain model and business states

### Tables

- `users`: add `cognito_sub`, role, account state, and booking-block information.
- `parking_lots` and `parking_slots`: slot state is `AVAILABLE`, `RESERVED`, `OCCUPIED`, or `OUT_OF_SERVICE`.
- `bookings`: reservation times and lifecycle state.
- `qr_codes`: opaque token hash, booking relationship, expiry, lifecycle state, and optimistic-lock version.
- `parking_sessions`: manually entered plates and separate S3 image keys at entry/exit, normalized plate-match result, Admin review state, timestamps, and fee result.
- `vehicles`: vehicle data bound at check-in.
- `slot_observations`: image key, occupied/empty detection result, confidence, and observation time.
- `fee_summaries`: simulated hold, final fee, refund, additional amount, and simulated payment state.
- `gate_events`: unique event IDs for idempotent gate processing.
- `audit_logs`: state transitions and Admin checkout approval/denial actions.

### State machines

```text
Booking/QR: PENDING → ACTIVE → CLOSED
                    ↘ CANCELLED
                    ↘ EXPIRED

Slot: AVAILABLE → RESERVED → OCCUPIED → AVAILABLE
```

- A booking creates a `PENDING` QR without a plate number.
- Check-in binds the plate, opens an `ACTIVE` session, and makes the slot `OCCUPIED`.
- Check-out validates the same plate, closes the session, and releases the slot.
- At exit, Admin scans the same QR, reviews the check-in image, captures/uploads a new exit image, enters the observed exit plate, and then confirms or denies vehicle exit.

### Concurrency and anti-hoarding

- Add a PostgreSQL exclusion constraint so overlapping valid reservations cannot use the same slot.
- Use database transactions plus `UPDATE ... WHERE status = expected` for state transitions.
- Require unique gate `event_id` values to make repeated scans idempotent.
- Allow at most two `PENDING` bookings per user.
- Expire a no-show 30 minutes after its booking start time.
- Block parking reservations for 24 hours after three expirations in one day.

### Simulated fee defaults

- Hold amount: `20,000 VND`.
- Hourly rate: `10,000 VND`, rounded up by started hour.
- Cancel at least 60 minutes before start: simulated 100% refund.
- Cancel under 60 minutes before start: simulated 20% refund.
- No-show: capture 50% of hold and refund the remainder.
- Final fee below hold: record `refund_amount`.
- Final fee above hold: record `additional_amount` only; never call a real payment provider.

All fee values must be configuration variables, not hard-coded business logic.

## 4. API and AI contracts

### Authentication

- Cognito handles registration, login, refresh tokens, and User/Admin groups.
- FastAPI validates Cognito JWTs using JWKS.
- `/users/me` synchronizes the authenticated Cognito user with PostgreSQL.
- Existing local-password endpoints become local-development compatibility paths only, then are removed from production.

### Core APIs

- `GET /parking/lots`
- `GET /parking/lots/{lot_id}/slots`
- `POST /bookings`
- `GET /bookings`
- `GET /bookings/{booking_id}`
- `POST /bookings/{booking_id}/cancel`
- `POST /uploads/presign`
- `POST /gate/check-in`
- `GET /gate/check-out-preview`
- `POST /gate/check-out`
- `POST /slot-observations`
- `GET /admin/dashboard`
- `GET /admin/sessions`
- `GET /admin/slots`
- `POST /admin/sessions/{session_id}/override`

Admin routes require Cognito group `ADMIN`.

### QR and gate flow

1. User creates a booking and receives an opaque QR token in `PENDING` state.
2. Camera simulator scans the QR; the client captures and uploads the plate image to S3 through a presigned URL.
3. Client calls check-in with QR token, S3 key, camera ID, and unique event ID.
4. Admin enters the plate visible in the captured image; backend validates booking/QR, binds the normalized plate, opens the parking session, and marks the slot `OCCUPIED`.
5. At exit, scanning the same QR loads the check-in image, plate, entry time and assigned slot.
6. Backend validates `ACTIVE`, matches normalized manual entries, calculates simulated fee, closes the session, and releases the slot.
7. Admin chooses **Confirm vehicle exit** to close the session or **Do not confirm** to keep it active and record a denied gate event.

### Lambda AI contract

Input:

```json
{
  "request_id": "uuid",
  "image_bucket": "bucket-name",
  "image_key": "plates/check-in/example.jpg",
  "task": "SLOT_OCCUPANCY"
}
```

Output:

```json
{
  "request_id": "uuid",
  "success": true,
  "plate_number": "51A12345",
  "occupied": null,
  "confidence": 0.94,
  "provider": "REKOGNITION"
}
```

There is no plate-recognition Lambda. Entry and exit photos are retained as evidence, while Admin enters the visible plate manually. The slot-occupancy Lambda uses Rekognition labels for the MVP.

## 5. Implementation phases

### Phase 0 — Stabilize the current backend

- Apply all repair items from section 2.
- Establish local `.env` configuration and a test PostgreSQL database.
- Ensure the API starts without requiring a real webcam or downloaded AI model.
- Add baseline tests for auth, parking, booking, QR, and the existing check-in route.

### Phase 1 — Database and state machine

- Add migrations for sessions, fees, events, observations, and audit logs.
- Implement `PENDING → ACTIVE → CLOSED` behavior.
- Implement transaction boundaries, exclusion constraints, QR expiry, cancellation, no-show, and anti-hoarding rules.
- Create seeded demo lots, slots, users, and configurations.

### Phase 2 — AWS infrastructure

- Set AWS budget alarms before provisioning resources.
- Create VPC, direct RDS PostgreSQL, Secrets Manager, Cognito, S3, API Gateway, FastAPI Lambda, AI Lambdas, and CloudWatch through CDK. Do not add RDS Proxy for the workshop deployment.
- Configure IAM with least-privilege policies.
- Create separate local and staging configurations.
- Verify a Cognito-protected health API reaches RDS from AWS.

### Phase 3 — Cognito, booking, and QR

- Integrate Cognito in FastAPI and Next.js.
- Build booking reservation/QR generation with simulated hold amount.
- Store QR images in S3 or generate them client-side from the server-issued opaque token.
- Build User web pages for authentication, lots/slots, booking, QR, cancellation, and history.

### Phase 4 — AWS image pipeline

- Add presigned S3 uploads for plate and slot images.
- Implement synchronous invocation of the slot-occupancy Lambda from FastAPI.
- Add Rekognition slot-result normalization, confidence thresholds, retries, and CloudWatch metrics.
- Keep YOLOv8 behind a development-only slot-occupancy provider interface.

### Phase 5 — Check-in, check-out, and slot monitoring

- Build entry/exit camera simulation UI: QR scan frame plus plate-image upload frame.
- Implement idempotent check-in and check-out APIs.
- Bind entry plate to QR/session on first scan.
- Match exit plate, calculate simulated fee, close session, and free slot.
- Implement slot observations, expected-slot validation, and parking violations.
- Implement Admin checkout confirmation/denial and complete audit logging.

### Phase 6 — Admin web

- Build dashboard for vehicles currently in the lot.
- Show slot state, active sessions, violations, plate-mismatch review queue, entry/exit history, and simulated revenue totals.
- Poll dashboard data every five seconds for the MVP.

### Phase 7 — Test, secure, and demo

- Unit-test state transitions, fees, cancellation, no-show, plate normalization, and authorization.
- Integration-test PostgreSQL constraints, concurrent bookings, duplicate gate scans, and duplicate checkout requests.
- Test S3 failure, invalid file types, expired presigned URLs, slot-detection Rekognition timeouts, checkout approval, and checkout denial.
- Run complete end-to-end demo flows with multiple vehicles.
- Prepare demo data, presentation diagrams, cost explanation, known camera limitations, and future scaling notes.

## 6. Team ownership

- Gate #1: capture both entry and exit plate photos, normalize both manual entries, compare them, and retain both images as Admin evidence.
- AI #2: slot occupancy, violation logic, test images, and dashboard metrics.
- AI #3: S3 integration, the two AI Lambdas, JSON contract, and CloudWatch AI metrics.
- Dev #1: FastAPI, PostgreSQL schema, booking/QR/session/fee logic, API Gateway/Lambda integration, and AWS CDK backend resources.
- Dev #2: Next.js User/Admin web, Cognito UI integration, dashboard, and camera simulators.

All members must agree in week one on API schemas, state enums, S3 key naming, AWS environment names, and demo fixtures.

## 7. Acceptance checklist

- User can sign in, select a slot, create a booking, and receive a `PENDING` QR.
- First QR scan plus plate image binds the plate and starts an `ACTIVE` parking session.
- Slot monitoring reports expected parking or a violation for the demo slots.
- Second scan plus matching plate closes the session and releases the slot.
- Simulated hold/final/refund/additional fee values are correct.
- A denied checkout keeps the parking session active and creates an auditable gate event.
- Concurrent requests cannot create duplicate bookings or sessions.
- PostgreSQL stores business data; S3 stores images; Rekognition detects slot occupancy only; Cognito authenticates users; CloudWatch contains application and AI logs.
- No real payment provider is called.

## 8. AWS account access and deployment checklist

Do not share AWS root-account credentials, Console passwords, secret keys, or database passwords in chat or commit them to the repository.

Before AWS provisioning:

- Use region `ap-southeast-1` (Singapore) for the workshop unless the team explicitly selects another region.
- Enable AWS Billing alerts and create a workshop budget before creating billable resources.
- Enable MFA for the AWS root account; do not use the root account for development or deployment.
- Create an IAM Identity Center user or deploy role for the project.
- Use AWS SSO/temporary credentials locally; do not store long-lived access keys in `.env` or source control.
- Grant the deploy role only the required services: CloudFormation/CDK, Lambda, API Gateway, S3, Cognito, RDS, Secrets Manager, CloudWatch, VPC/EC2 networking, IAM role passing, and ECR if Lambda container packaging is used.
- Store RDS credentials and application secrets in AWS Secrets Manager; application configuration only references secret identifiers.
- Create separate local and staging AWS configurations. Production is out of workshop scope unless explicitly requested.

Deployment procedure after implementation:

1. Confirm the local test suite and end-to-end Docker flow pass.
2. Run `aws sso login` or assume the approved deploy role on the deployment machine.
3. Run CDK diff and review every resource before applying it.
4. Deploy staging infrastructure first; never deploy directly from unreviewed local changes.
5. Apply Alembic migrations to the staging RDS database through the approved migration command.
6. Deploy FastAPI, AI Lambdas, and frontend; inject only secret references and non-secret environment values.
7. Run the staging smoke test: Cognito login, booking, QR, S3 upload, manual entry plate, check-in, QR checkout, exit-image upload, normalized plate comparison, mismatch review, and checkout denial.
8. Check CloudWatch logs, alarms, RDS connectivity, S3 permissions, and actual AWS billing after the demo.

Reminder for the project owner before the first deployment: create the AWS account access role, enable MFA and Budget Alert, then sign in through SSO or run the approved deployment command. Do not send account credentials to the implementation agent.

## 9. Ghi chú triển khai AWS, VPS và domain

### 9.1 Kiến trúc mặc định đã chốt cho Workshop

Mặc định triển khai toàn bộ hệ thống bằng AWS:

- Frontend tĩnh: Amazon S3 và CloudFront.
- Backend FastAPI: AWS Lambda và API Gateway.
- Database: Amazon RDS PostgreSQL.
- Ảnh QR, biển số và camera vị trí: Amazon S3.
- Xác thực: Amazon Cognito.
- AI camera vị trí demo: Lambda và Rekognition.
- Log và giám sát: CloudWatch.

Với kiến trúc này không cần mua VPS riêng. Sau khi deploy thành công, máy local có thể tắt và hệ thống AWS vẫn hoạt động.

### 9.2 Nếu sau này chọn VPS Siêu Tốc

- Frontend và FastAPI chỉ deploy lên VPS; không deploy trùng cùng backend lên Lambda/API Gateway.
- Các tài nguyên AWS như S3, Cognito hoặc RDS chỉ cần tạo một lần. Sửa source trên VPS không yêu cầu deploy lại AWS nếu hạ tầng AWS không thay đổi.
- IAM profile trên máy local không tự chuyển sang VPS. Credential dành cho ứng dụng phải được cấu hình bằng secret/environment của VPS, tuyệt đối không lưu trong frontend, PostgreSQL, trang Admin hoặc Git.
- RDS trong CDK hiện nằm trong private VPC và không cho VPS bên ngoài kết nối trực tiếp. Muốn chuyển sang VPS phải thiết kế lại đường kết nối an toàn hoặc dùng PostgreSQL trên VPS.
- Không vận hành đồng thời hai bản FastAPI trên VPS và Lambda vì sẽ trùng API, khó đồng bộ cấu hình và phát sinh phí.

Trước khi chuyển sang VPS phải cập nhật lại kế hoạch hạ tầng; không sử dụng nguyên stack AWS đầy đủ rồi tiếp tục mua thêm VPS.

### 9.3 Khi nào phải deploy lại

| Thay đổi | Việc cần làm |
|---|---|
| Sửa giao diện | Build frontend, đồng bộ thư mục `out` lên S3 và invalidation CloudFront |
| Sửa FastAPI | Chạy CDK deploy để build/push image và cập nhật Lambda |
| Sửa CDK, IAM, RDS, Cognito, S3 hoặc API Gateway | Chạy CDK diff, kiểm tra rồi CDK deploy |
| Chỉ gắn hoặc đổi domain | Cập nhật Route 53/CloudFront/ACM; không cần build lại source |
| Sửa source đang chạy trên VPS | Build/restart ứng dụng VPS; không deploy lại AWS nếu AWS resources không đổi |

### 9.4 Checklist triển khai đầy đủ lần đầu

1. Chạy toàn bộ test backend, frontend build và E2E local.
2. Xác minh Docker, AWS CLI, CDK và IAM deploy profile trên máy triển khai.
3. Kiểm tra đúng account, region `ap-southeast-1`, AWS Budget và MFA.
4. Chạy CDK synth/diff và kiểm tra tài nguyên có tính phí.
5. Chạy CDK deploy để tạo RDS, S3, Cognito, Lambda, API Gateway và CloudFront.
6. Lấy CloudFormation outputs; không sao chép database secret ra source.
7. Chạy migration/seed dữ liệu Workshop và tạo tài khoản Cognito Admin/User.
8. Build frontend production, đồng bộ lên website bucket và invalidation CloudFront.
9. Kiểm tra URL CloudFront trước khi mua/gắn domain.
10. Test đầy đủ User booking → Admin check-in → lưu ảnh S3 → check-out → phí và lịch sử.
11. Kiểm tra CloudWatch, S3, Cognito, RDS, Lambda/API Gateway và chi phí thực tế.
12. Khi có domain: tạo/chọn SSL certificate ACM, cấu hình CloudFront và DNS.

AWS CLI, Docker và CDK chỉ cần trên máy thực hiện deploy. Website, Lambda và người dùng cuối không cần cài các công cụ này.

### 9.5 Quy trình nếu source chạy trên VPS/hosting

Quy trình này chỉ áp dụng khi chủ dự án quyết định dùng VPS thay cho Lambda/API Gateway và S3/CloudFront để chạy ứng dụng.

**Bước A — tạo AWS services từ máy local (một lần):**

1. Cài và cấu hình AWS CLI/CDK/Docker trên máy local.
2. Dùng IAM profile `car-parking-deployer` và region `ap-southeast-1`.
3. Điều chỉnh CDK sang chế độ “AWS services only”, không tạo bản FastAPI Lambda/website CloudFront trùng với VPS.
4. Chạy CDK synth, diff và deploy từ máy local.
5. Ghi lại các output cần thiết như S3 bucket, Cognito User Pool/Client và thông tin kết nối database được phép sử dụng.
6. Chỉ chạy lại CDK khi thay đổi tài nguyên hoặc cấu hình AWS.

**Bước B — triển khai source lên VPS:**

1. Cài Docker và Docker Compose trên VPS. Không bắt buộc cài AWS CLI hoặc CDK.
2. Đưa source lên VPS qua Git hoặc gói release.
3. Tạo production environment/secret trực tiếp trên VPS; không commit file chứa secret.
4. Cấu hình domain, HTTPS và reverse proxy cho frontend/API.
5. Build và chạy frontend/FastAPI trên VPS.
6. FastAPI sử dụng cấu hình server-side để gọi các AWS services đã tạo ở Bước A.
7. Chạy migration database và kiểm tra health endpoint.
8. Test đăng nhập, booking, upload ảnh S3, check-in và check-out qua domain thật.

**Mỗi lần cập nhật source trên VPS:**

1. Pull hoặc upload bản release mới.
2. Build lại container/application và restart dịch vụ.
3. Chạy migration nếu source có migration mới.
4. Smoke test domain và API.
5. Không chạy lại CDK nếu AWS services không thay đổi.

IAM key/profile đã cấu hình trên máy local không tự xuất hiện trên VPS. Nếu VPS cần gọi AWS, credential hoặc cơ chế xác thực dành cho workload phải được cấu hình riêng trong secret/environment của VPS. Không nhập credential AWS vào giao diện Admin.

### 9.6 Quy trình nếu dùng kiến trúc AWS mặc định

1. Chạy CDK deploy từ máy local để tạo/cập nhật hạ tầng và backend Lambda.
2. Build frontend local rồi upload thư mục `frontend/out` lên website S3 bucket.
3. Invalidate CloudFront và kiểm tra URL AWS.
4. Gắn domain/SSL sau khi URL AWS đã chạy ổn định.
5. Không upload source lên VPS và không mua thêm hosting.

Hai quy trình 9.5 và 9.6 là hai lựa chọn thay thế nhau; không deploy trùng cùng một backend theo cả hai cách.
