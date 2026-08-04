import { expect, test, type Page } from "@playwright/test";

const lot = { id: 1, name: "Bãi xe Workshop", location: "Cổng chính", total_slots: 4, status: "ACTIVE" };
const slots = [
  { id: 1, lot_id: 1, slot_number: "A1", status: "AVAILABLE", slot_type: "CAR", monitored: true, available_for_period: true },
  { id: 2, lot_id: 1, slot_number: "A2", status: "RESERVED", slot_type: "CAR", monitored: true, available_for_period: false },
  { id: 3, lot_id: 1, slot_number: "B1", status: "OCCUPIED", slot_type: "CAR", monitored: false, available_for_period: false },
  { id: 4, lot_id: 1, slot_number: "B2", status: "OUT_OF_SERVICE", slot_type: "CAR", monitored: false, available_for_period: false },
];
const activeSession = { id: 11, booking_id: 21, user_id: 2, slot_id: 3, entry_plate_number: "51A12345", status: "ACTIVE", match_result: "PENDING_EXIT", entry_at: "2026-07-27T08:00:00Z", latest_slot_observation: { occupied: false, confidence: .91, observed_at: "2026-07-27T08:10:00Z" } };
const reviewSession = { id: 12, booking_id: 22, user_id: 2, slot_id: 3, entry_plate_number: "51A12345", exit_plate_number: "30F99999", status: "REVIEW_REQUIRED", match_result: "MISMATCH", entry_at: "2026-07-27T07:00:00Z", entry_confidence: .96, exit_confidence: .82 };
const userBookings = [{ id: 21, slot_id: 3, slot: { id: 3, lot_id: 1, slot_number: "B1" }, start_time: "2026-07-27T08:00:00Z", end_time: "2026-07-27T10:00:00Z", status: "ACTIVE", hold_amount: 20_000, refund_amount: 0, payment_status: "HELD", parking_session: activeSession }];

async function installApiMock(page: Page) {
  await page.route("http://localhost:8000/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    let body: unknown = {};

    if (path === "/auth/login") {
      const data = request.postDataJSON() as { email: string };
      const role = data.email.startsWith("admin") ? "ADMIN" : "USER";
      body = { access_token: `mock-${role.toLowerCase()}-token`, token_type: "bearer", role };
    } else if (path === "/parking/lots" || path === "/admin/parking-lots") body = [lot];
    else if (path.includes("/parking/lots/1/slots") || path === "/admin/slots") body = slots;
    else if (path === "/bookings") body = userBookings;
    else if (path === "/admin/sessions") body = [activeSession, reviewSession];
    else if (path === "/admin/gate-events" || path === "/admin/audit-logs") body = [];
    else if (path === "/users/me") {
      const auth = request.headers()["authorization"] ?? "";
      const role = auth.includes("admin") ? "ADMIN" : "USER";
      body = { id: role === "ADMIN" ? 1 : 2, email: `${role.toLowerCase()}@workshop.local`, role, status: "ACTIVE" };
    } else if (path === "/admin/dashboard") body = { slot_counts: { AVAILABLE: 1, RESERVED: 1, OCCUPIED: 1, OUT_OF_SERVICE: 1 }, active_sessions: 1, review_required_sessions: 0, simulated_revenue: 30_000, simulated_refunds: 10_000, simulated_additional: 10_000, violation_count: 0 };
    else if (path === "/admin/revenue") body = { hold_amount: 20_000, final_fee: 30_000, refund_amount: 0, additional_amount: 10_000, no_show_amount: 0, currency: "VND" };
    else if (path === "/admin/integrations/aws") body = { region: "ap-southeast-1", storage_provider: "local", s3_configured: false, cognito_configured: false, rds_secret_configured: false, rds_database_configured: false, ai_function_configured: false, credential_storage: "AWS runtime role or local AWS CLI" };

    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}

async function login(page: Page, email: string) {
  await installApiMock(page);
  await page.goto("/");
  await page.getByLabel("Email").fill(email);
  await page.locator('input[type="password"]').fill("WorkshopPassword2026!");
  await page.locator(".login-card > button").first().click();
}

test("User chỉ vào workspace User và thấy luồng đặt chỗ", async ({ page }) => {
  await login(page, "driver@workshop.local");
  await expect(page).toHaveURL(/\/user$/);
  await expect(page.locator(".app-shell h1")).toBeVisible();
  await expect(page.locator('[role="tab"]')).toHaveCount(3);
  await expect(page.locator(".parking-map")).toBeVisible();
  await expect(page.getByText(/Chuyển sang Admin/i)).toHaveCount(0);

  await page.goto("/admin");
  await expect(page).toHaveURL(/\/user$/);
});

test("Admin thấy trung tâm vận hành và màn hình điều khiển cổng", async ({ page }) => {
  await login(page, "admin@workshop.local");
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.locator(".app-shell h1")).toBeVisible();
  await expect(page.locator('[role="tab"]')).toHaveCount(9);
  await page.locator('[role="tab"]').nth(1).click();
  await expect(page.locator(".camera-frame")).toHaveCount(2);
  await expect(page.locator(".gate-action")).toBeVisible();
});

test("Điều khiển cổng báo rõ khi trình duyệt từ chối camera", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: async () => { throw new DOMException("Permission denied", "NotAllowedError"); } },
    });
  });
  await login(page, "admin@workshop.local");
  await page.locator('[role="tab"]').nth(1).click();
  await page.getByRole("button", { name: "Mở camera QR" }).click();
  await expect(page.getByText(/Không mở được camera/i)).toBeVisible();
});

test("Đăng nhập hiển thị lỗi khi mất kết nối API", async ({ page }) => {
  await page.route("http://localhost:8000/**", (route) => route.abort("failed"));
  await page.goto("/");
  await page.getByLabel("Email").fill("driver@workshop.local");
  await page.locator('input[type="password"]').fill("WorkshopPassword2026!");
  await page.locator(".login-card > button").first().click();
  await expect(page.locator(".login-card")).toContainText(/fetch|kết nối|network/i);
});

test("User thấy phí tạm tính và cảnh báo camera vị trí", async ({ page }) => {
  await login(page, "driver@workshop.local");
  await page.locator('[role="tab"]').nth(1).click();
  await expect(page.getByText("Phí tạm tính")).toBeVisible();
  await expect(page.getByText(/Camera chưa thấy xe/i)).toBeVisible();
});

test("Admin sửa biển số và nhập lý do trước khi duyệt", async ({ page }) => {
  await login(page, "admin@workshop.local");
  await page.locator('[role="tab"]').nth(4).click();
  await page.getByLabel("Biển số ra đã xác minh").fill("51A-123.45");
  await page.getByLabel("Lý do xử lý").fill("Đã đối chiếu giấy tờ và ảnh thực tế");
  const requestPromise = page.waitForRequest((request) => request.url().endsWith("/admin/sessions/12/override"));
  await page.getByRole("button", { name: "Duyệt cho xe ra" }).click();
  const request = await requestPromise;
  expect(request.postDataJSON()).toMatchObject({ corrected_plate_number: "51A-123.45" });
});
