"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Badge, Button, Card, CardHeader, Field, Input, MessageBar, MessageBarBody,
  Spinner, Tab, TabList, Text, Textarea, Toast, ToastBody, Toaster, ToastTitle,
  useId, useToastController,
} from "@fluentui/react-components";
import {
  ArrowClockwiseRegular,
  CalendarLtrRegular,
  DocumentBulletListRegular,
  HistoryRegular,
  HomeRegular,
  MapRegular,
  MoneyRegular,
  PersonRegular,
  QrCodeRegular,
  SettingsRegular,
  ShieldCheckmarkRegular,
  SignOutRegular,
  VehicleCarParkingRegular,
} from "@fluentui/react-icons";
import type { IScannerControls } from "@zxing/browser";

type Mode = "user" | "admin";
type ParkingLot = { id: number; name: string; location: string; total_slots: number; status: string };
type ParkingSlot = { id: number; lot_id: number; slot_number: string; status: string; slot_type: string; monitored?: boolean; available_for_period?: boolean | null };
type FeeSummary = { hold_amount: number; final_fee: number; refund_amount: number; additional_amount: number; currency: string; status: string };
type ParkingSession = { id: number; booking_id: number; user_id: number; slot_id: number; entry_plate_number: string; exit_plate_number?: string; entry_image_key?: string; exit_image_key?: string; entry_confidence?: number; exit_confidence?: number; status: string; match_result?: string; override_reason?: string; entry_at: string; exit_at?: string; fee_summary?: FeeSummary; latest_slot_observation?: Pick<SlotObservation, "occupied" | "confidence" | "image_key" | "observed_at"> };
type Booking = { id: number; slot_id: number; slot?: Pick<ParkingSlot, "id" | "lot_id" | "slot_number">; start_time: string; end_time: string; status: string; hold_amount: number; refund_amount: number; payment_status: string; cancellation_reason?: string; qr_code?: { qr_image: string; qr_token: string; status: string }; parking_session?: ParkingSession };
type Dashboard = { slot_counts: Record<string, number>; active_sessions: number; review_required_sessions: number; simulated_revenue: number; simulated_refunds: number; simulated_additional: number; violation_count: number };
type GateEvent = { id: number; event_id: string; event_type: string; booking_id?: number; parking_session_id?: number; status: string; camera_id?: string; image_key?: string; plate_number?: string; confidence?: number; decision?: string; failure_reason?: string; created_at: string };
type CheckoutPreview = { session_id: number; booking_id: number; slot_id: number; status: string; entry_plate_number: string; entry_image_key: string; entry_at: string };
type Revenue = { hold_amount: number; final_fee: number; refund_amount: number; additional_amount: number; no_show_amount: number; currency: string };
type AwsStatus = { region: string; storage_provider: string; s3_bucket?: string; s3_configured: boolean; cognito_enabled: boolean; cognito_user_pool_id?: string; cognito_app_client_id?: string; cognito_configured: boolean; database_secret_arn?: string; database_host?: string; database_proxy_host?: string; database_name: string; database_port: number; rds_secret_configured: boolean; rds_database_configured: boolean; rds_proxy_configured: boolean; ai_function_name?: string; ai_function_configured: boolean; credential_storage: string };
type AwsCheck = { service: string; configured: boolean; connected: boolean; latency_ms: number; message: string };
type AuditLog = { id: number; actor_user_id?: number; entity_type: string; entity_id: number; action: string; previous_status?: string; next_status?: string; reason?: string; created_at: string };
type SlotObservation = { id: number; slot_id: number; occupied: boolean; confidence?: number; expected_occupied: boolean; violation_detected: boolean; image_key?: string; observed_at?: string };
type Profile = { id: number; email: string; role: string; status: string; booking_blocked_until?: string };

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? (typeof window === "undefined" || window.location.hostname === "localhost" ? "http://localhost:8000" : "/api");
const HOLD_AMOUNT = 20_000;
const HOURLY_RATE = 10_000;

function readableError(error: unknown) {
  if (error instanceof DOMException && error.name === "NotAllowedError") return "Trình duyệt chưa được cấp quyền camera. Hãy cho phép camera rồi thử lại.";
  if (error instanceof DOMException && error.name === "NotFoundError") return "Không tìm thấy camera trên thiết bị này. Bạn có thể tải ảnh lên thay thế.";
  const message = error instanceof Error ? error.message : "Đã có lỗi xảy ra.";
  if (["Failed to fetch", "NetworkError when attempting to fetch resource."].includes(message)) return `Không thể kết nối Backend API tại ${apiBase}. Hãy kiểm tra Docker và cổng API.`;
  return message;
}

function localDateTime(offsetMinutes = 15) {
  const date = new Date(Date.now() + offsetMinutes * 60_000);
  date.setMinutes(Math.ceil(date.getMinutes() / 5) * 5, 0, 0);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

async function apiRequest<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const request = (accessToken: string) => fetch(`${apiBase}${path}`, { ...init, headers: { ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }), Authorization: `Bearer ${accessToken}`, ...init.headers } });
  let response = await request(token);
  if (response.status === 401) {
    const refreshedToken = await refreshAccessToken();
    if (refreshedToken) response = await request(refreshedToken);
  }
  const body = await response.json().catch(() => ({}));
  if (response.status === 401) {
    sessionStorage.clear();
    window.location.assign("/");
    throw new Error("Phiên đăng nhập đã hết hạn.");
  }
  if (!response.ok) {
    const detail = Array.isArray(body.detail) ? body.detail.map((item: { msg?: string }) => item.msg ?? "Dữ liệu không hợp lệ").join("; ") : body.detail;
    throw new Error(typeof detail === "string" ? detail : "Không thể hoàn tất yêu cầu.");
  }
  return body as T;
}

let refreshPromise: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    const refreshToken = sessionStorage.getItem("smart-parking-refresh-token");
    if (!refreshToken) return null;
    try {
      const response = await fetch(`${apiBase}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!response.ok) return null;
      const result = await response.json();
      if (!result.access_token) return null;
      sessionStorage.setItem("smart-parking-token", result.access_token);
      if (result.refresh_token) sessionStorage.setItem("smart-parking-refresh-token", result.refresh_token);
      if (result.role) sessionStorage.setItem("smart-parking-role", result.role);
      return result.access_token as string;
    } catch {
      return null;
    }
  })();
  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

function money(value: number | string | undefined) { return `${Number(value ?? 0).toLocaleString("vi-VN")} VND`; }
function formatTime(value?: string) { return value ? new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" }).format(new Date(value)) : "-"; }
function statusLabel(status: string) { return ({ AVAILABLE: "Còn trống", RESERVED: "Đã đặt", OCCUPIED: "Đang có xe", OUT_OF_SERVICE: "Tạm ngừng", PENDING: "Chờ đến bãi", ACTIVE: "Đang gửi", CLOSED: "Hoàn tất", CANCELLED: "Đã hủy", EXPIRED: "Quá hạn", REVIEW_REQUIRED: "Cần duyệt", HELD: "Đã giữ phí", CAPTURED: "Đã đối soát", REFUNDED: "Đã hoàn", PARTIALLY_CAPTURED: "Giữ phí một phần" } as Record<string, string>)[status] ?? status; }
function statusColor(status: string): "success" | "danger" | "warning" | "informative" | "subtle" { if (["AVAILABLE", "CLOSED", "APPROVED", "CAPTURED"].includes(status)) return "success"; if (["REVIEW_REQUIRED", "DENIED", "OUT_OF_SERVICE"].includes(status)) return "danger"; if (["PENDING", "RESERVED", "EXPIRED"].includes(status)) return "warning"; return "informative"; }
function auditActionLabel(action: string) { return ({ AWS_SERVICE_SETTINGS_UPDATED: "Dịch vụ AWS", AWS_STORAGE_SETTINGS_UPDATED: "Lưu trữ AWS", CHECK_IN: "Xe vào", CHECK_OUT: "Xe ra", CHECK_OUT_DENIED: "Từ chối xe ra", ADMIN_CHECK_OUT_OVERRIDE: "Duyệt xe ra", NO_SHOW_EXPIRED: "Quá hạn vắng mặt", GATE_EXIT_REJECTED: "Từ chối tại cổng", SLOT_OCCUPANCY_MISMATCH: "Sai trạng thái ô" } as Record<string, string>)[action] ?? action.replaceAll("_", " "); }
function auditActionColor(action: string): "brand" | "success" | "danger" | "warning" | "informative" | "subtle" { if (action.includes("DENIED") || action.includes("REJECTED")) return "danger"; if (action.includes("MISMATCH") || action.includes("NO_SHOW")) return "warning"; if (action === "CHECK_IN") return "success"; if (action === "CHECK_OUT" || action.includes("OVERRIDE")) return "informative"; if (action.startsWith("AWS_")) return "brand"; return "subtle"; }
function auditEntityLabel(entity: string) { return ({ SYSTEM_SETTING: "Cấu hình", PARKING_SESSION: "Phiên gửi xe", BOOKING: "Booking", SLOT_OBSERVATION: "Quan sát vị trí", GATE_EVENT: "Sự kiện cổng" } as Record<string, string>)[entity] ?? entity.replaceAll("_", " "); }
function auditStatusLabel(status?: string) { if (!status) return "Không có"; return ({ LOCAL_AUTH: "Xác thực local", COGNITO: "Amazon Cognito", REJECTED: "Đã từ chối" } as Record<string, string>)[status] ?? statusLabel(status); }
function auditStatusColor(status?: string): "brand" | "success" | "danger" | "warning" | "informative" | "subtle" { if (!status || status === "LOCAL_AUTH" || status === "LOCAL") return "subtle"; if (status === "COGNITO" || status === "S3") return "brand"; return statusColor(status); }
function storageKey(value?: string) { if (!value) return ""; if (value.startsWith("s3://")) return value.split("/").slice(3).join("/"); return value.replace(/^\/?static\//, ""); }
async function getStorageUrl(value: string, token: string) { if (value.startsWith("static/") || value.startsWith("/static/")) return `${apiBase}/${value.replace(/^\//, "")}`; const result = await apiRequest<{ image_url: string }>(`/uploads/view-url?key=${encodeURIComponent(storageKey(value))}`, token); return result.image_url.startsWith("/") ? `${apiBase}${result.image_url}` : result.image_url; }

function StorageImage({ value, token, className = "evidence-image", alt }: { value?: string; token: string; className?: string; alt: string }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!value) return setUrl("");
    void getStorageUrl(value, token).then(setUrl).catch(() => setUrl(""));
  }, [value, token]);
  return url ? <img className={className} src={url} alt={alt} /> : <div className={`${className} image-placeholder`}>Chưa có ảnh</div>;
}

function ParkingMap({ slots, selectedSlotId, onSelect, readOnly = false, selectAny = false }: { slots: ParkingSlot[]; selectedSlotId?: number; onSelect?: (slot: ParkingSlot) => void; readOnly?: boolean; selectAny?: boolean }) {
  const zones = useMemo(() => slots.reduce<Record<string, ParkingSlot[]>>((result, slot) => { const zone = slot.slot_number.charAt(0) || "Khác"; result[zone] = [...(result[zone] ?? []), slot]; return result; }, {}), [slots]);
  return <div className="parking-map">
    <div className="parking-gate entrance">Cổng vào</div>
    {Object.entries(zones).map(([zone, zoneSlots], index, entries) => <Fragment key={zone}>
      <div className="parking-zone"><Text className="zone-label">Khu {zone}</Text><div className="zone-slots">
        {zoneSlots.map((slot) => { const available = slot.available_for_period ?? slot.status === "AVAILABLE"; const selectable = !readOnly && (selectAny || (available && slot.status !== "OUT_OF_SERVICE")); const tone = selectedSlotId === slot.id ? "selected" : (slot.available_for_period === true ? "available" : slot.status.toLowerCase().replaceAll("_", "-")); return <button key={slot.id} type="button" className={`parking-slot ${tone} ${slot.monitored ? "monitored" : ""}`} disabled={!selectable} onClick={() => onSelect?.(slot)}><strong>{slot.slot_number}</strong><span>{slot.available_for_period === true ? "Trống trong khung giờ" : available ? statusLabel(slot.status) : "Bận trong khung giờ"}</span>{slot.monitored && <small>Camera</small>}</button>; })}
      </div></div>{index < entries.length - 1 && <div className="driving-lane">Lối di chuyển</div>}
    </Fragment>)}
    <div className="parking-gate exit">Cổng ra</div>
  </div>;
}

export function ParkingConsole({ mode }: { mode: Mode }) {
  const router = useRouter();
  const toasterId = useId("parking-toaster");
  const { dispatchToast } = useToastController(toasterId);
  const [token, setToken] = useState("");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [notice, setNotice] = useState("Đang tải dữ liệu...");
  const [noticeIntent, setNoticeIntent] = useState<"info" | "success" | "error" | "warning">("info");
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState(mode === "admin" ? "overview" : "booking");
  const [lots, setLots] = useState<ParkingLot[]>([]);
  const [slots, setSlots] = useState<ParkingSlot[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [sessions, setSessions] = useState<ParkingSession[]>([]);
  const [events, setEvents] = useState<GateEvent[]>([]);
  const [revenue, setRevenue] = useState<Revenue | null>(null);
  const [awsStatus, setAwsStatus] = useState<AwsStatus | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  const notifyError = useCallback((error: unknown, title = "Không thể hoàn tất thao tác") => {
    dispatchToast(<Toast><ToastTitle>{title}</ToastTitle><ToastBody>{readableError(error)}</ToastBody></Toast>, { intent: "error", timeout: 7000 });
  }, [dispatchToast]);

  useEffect(() => {
    const storedToken = sessionStorage.getItem("smart-parking-token") ?? "";
    const storedRole = sessionStorage.getItem("smart-parking-role") ?? "";
    const expected = mode === "admin" ? "ADMIN" : "USER";
    if (!storedToken) return router.replace("/");
    if (storedRole !== expected) return router.replace(storedRole === "ADMIN" ? "/admin" : "/user");
    setToken(storedToken);
  }, [mode, router]);

  const loadUser = useCallback(async (authToken = token) => {
    const [nextLots, nextBookings, nextProfile] = await Promise.all([apiRequest<ParkingLot[]>("/parking/lots", authToken), apiRequest<Booking[]>("/bookings", authToken), apiRequest<Profile>("/users/me", authToken)]);
    setLots(nextLots); setBookings(nextBookings); setProfile(nextProfile); setLastUpdated(new Date());
  }, [token]);

  const loadAdmin = useCallback(async (authToken = token) => {
    const [nextDashboard, nextSlots, nextSessions, nextEvents, nextRevenue, nextAws, nextProfile, nextLots, nextAuditLogs] = await Promise.all([
      apiRequest<Dashboard>("/admin/dashboard", authToken), apiRequest<ParkingSlot[]>("/admin/slots", authToken), apiRequest<ParkingSession[]>("/admin/sessions", authToken), apiRequest<GateEvent[]>("/admin/gate-events?limit=100", authToken), apiRequest<Revenue>("/admin/revenue", authToken), apiRequest<AwsStatus>("/admin/integrations/aws", authToken), apiRequest<Profile>("/users/me", authToken), apiRequest<ParkingLot[]>("/admin/parking-lots", authToken), apiRequest<AuditLog[]>("/admin/audit-logs?limit=200", authToken),
    ]);
    setDashboard(nextDashboard); setSlots(nextSlots); setSessions(nextSessions); setEvents(nextEvents); setRevenue(nextRevenue); setAwsStatus(nextAws); setProfile(nextProfile); setLots(nextLots); setAuditLogs(nextAuditLogs); setLastUpdated(new Date());
  }, [token]);

  useEffect(() => { if (!token) return; void (mode === "admin" ? loadAdmin(token) : loadUser(token)).then(() => setNotice("Dữ liệu đã sẵn sàng.")).catch((error) => { const message = readableError(error); setNoticeIntent("error"); setNotice(message); notifyError(error, "Không tải được dữ liệu"); }); }, [token, mode, loadAdmin, loadUser, notifyError]);
  useEffect(() => { if (!token || mode !== "admin") return; const timer = window.setInterval(() => void loadAdmin(token).catch(() => undefined), 5000); return () => window.clearInterval(timer); }, [token, mode, loadAdmin]);

  const run = async (action: () => Promise<void>, success: string) => { setLoading(true); try { await action(); setNoticeIntent("success"); setNotice(success); } catch (error) { const message = readableError(error); setNoticeIntent("error"); setNotice(message); notifyError(error); } finally { setLoading(false); } };
  const signOut = () => { sessionStorage.clear(); router.replace("/"); };
  if (!token) return <main className="console-shell"><Spinner label="Đang xác thực..." /></main>;

  const adminTabs = [
    { value: "overview", label: "Tổng quan", icon: <HomeRegular /> },
    { value: "gate", label: "Điều khiển cổng", icon: <QrCodeRegular /> },
    { value: "map", label: "Sơ đồ bãi xe", icon: <MapRegular /> },
    { value: "sessions", label: "Xe đang gửi", icon: <VehicleCarParkingRegular /> },
    { value: "review", label: `Cần duyệt${dashboard?.review_required_sessions ? ` (${dashboard.review_required_sessions})` : ""}`, icon: <ShieldCheckmarkRegular /> },
    { value: "history", label: "Lịch sử ra/vào", icon: <HistoryRegular /> },
    { value: "audit", label: "Nhật ký", icon: <DocumentBulletListRegular /> },
    { value: "revenue", label: "Doanh thu", icon: <MoneyRegular /> },
    { value: "settings", label: "Cấu hình", icon: <SettingsRegular /> },
  ];
  const userTabs = [
    { value: "booking", label: "Đặt chỗ", icon: <CalendarLtrRegular /> },
    { value: "active", label: "QR và phiên hiện tại", icon: <QrCodeRegular /> },
    { value: "history", label: "Lịch sử và phí", icon: <HistoryRegular /> },
  ];
  const navItems = mode === "admin" ? adminTabs : userTabs;
  const activeNav = navItems.find((item) => item.value === tab) ?? navItems[0];

  return <main className={`app-shell app-shell-${mode}`}>
    <Toaster toasterId={toasterId} position="top-end" pauseOnHover pauseOnWindowBlur />
    <aside className="app-sidebar">
      <div className="sidebar-brand"><span className="sidebar-brand-mark"><VehicleCarParkingRegular /></span><span><strong>Smart Parking</strong><small>AWS Workshop</small></span></div>
      <div className="sidebar-context"><span className="sidebar-context-icon">{mode === "admin" ? <ShieldCheckmarkRegular /> : <PersonRegular />}</span><span><small>Không gian làm việc</small><strong>{mode === "admin" ? "Trung tâm vận hành" : "Khu vực khách hàng"}</strong></span></div>
      <Text className="sidebar-label">MENU CHÍNH</Text>
      <TabList vertical className="app-tabs" selectedValue={tab} onTabSelect={(_, data) => setTab(String(data.value))}>{navItems.map((item) => <Tab icon={item.icon} key={item.value} value={item.value}>{item.label}</Tab>)}</TabList>
      <div className="sidebar-profile"><span className="profile-avatar">{profile?.email?.charAt(0).toUpperCase() ?? "U"}</span><span className="profile-copy"><strong>{profile?.email ?? "Đang tải..."}</strong><small>{mode === "admin" ? "Quản trị viên" : "Người dùng"}</small></span><Button appearance="subtle" icon={<SignOutRegular />} aria-label="Đăng xuất" onClick={signOut} /></div>
    </aside>
    <section className="app-main">
      <header className="app-header"><div><Text as="p" className="eyebrow">{mode === "admin" ? "VẬN HÀNH BÃI XE" : "SMART PARKING"}</Text><h1>{activeNav.label}</h1><Text className="page-description">{mode === "admin" ? "Theo dõi và xử lý hoạt động bãi xe theo thời gian thực." : "Chọn vị trí, quản lý QR và theo dõi hành trình gửi xe của bạn."}</Text></div><div className="header-actions"><span className="update-status"><span className="live-dot" /><Text size={200}>Cập nhật {lastUpdated?.toLocaleTimeString("vi-VN") ?? "-"}</Text></span><Button icon={<ArrowClockwiseRegular />} onClick={() => void run(() => mode === "admin" ? loadAdmin() : loadUser(), "Đã làm mới dữ liệu.")} disabled={loading}>Làm mới</Button></div></header>
      <MessageBar className="app-notice" intent={noticeIntent}><MessageBarBody>{notice}</MessageBarBody></MessageBar>
      <div className="workspace-content">{mode === "user" ? <UserWorkspace tab={tab} token={token} lots={lots} slots={slots} setSlots={setSlots} bookings={bookings} profile={profile} loading={loading} run={run} reload={loadUser} /> : <AdminWorkspace tab={tab} token={token} lots={lots} slots={slots} sessions={sessions} events={events} auditLogs={auditLogs} dashboard={dashboard} revenue={revenue} awsStatus={awsStatus} loading={loading} run={run} reload={loadAdmin} notifyError={notifyError} />}</div>
    </section>
  </main>;
}

function UserWorkspace({ tab, token, lots, slots, setSlots, bookings, profile, loading, run, reload }: { tab: string; token: string; lots: ParkingLot[]; slots: ParkingSlot[]; setSlots: (value: ParkingSlot[]) => void; bookings: Booking[]; profile: Profile | null; loading: boolean; run: (action: () => Promise<void>, success: string) => Promise<void>; reload: () => Promise<void> }) {
  const [lotId, setLotId] = useState<number | null>(null);
  const [startTime, setStartTime] = useState(localDateTime());
  const [duration, setDuration] = useState(60);
  const [selectedSlot, setSelectedSlot] = useState<ParkingSlot | null>(null);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [historyFrom, setHistoryFrom] = useState("");
  const [historyTo, setHistoryTo] = useState("");
  const [expandedQr, setExpandedQr] = useState<Booking | null>(null);
  useEffect(() => { if (!lotId && lots[0]) setLotId(lots[0].id); }, [lots, lotId]);
  const endDate = useMemo(() => new Date(new Date(startTime).getTime() + duration * 60_000), [startTime, duration]);
  const loadAvailability = async (nextLotId = lotId) => { if (!nextLotId) return; const start = new Date(startTime).toISOString(); const end = endDate.toISOString(); setSlots(await apiRequest<ParkingSlot[]>(`/parking/lots/${nextLotId}/slots?start_time=${encodeURIComponent(start)}&end_time=${encodeURIComponent(end)}`, token)); setSelectedSlot(null); };
  useEffect(() => { if (lotId) void loadAvailability(lotId).catch(() => undefined); }, [lotId, startTime, duration]);
  const createBooking = () => run(async () => { if (!selectedSlot) throw new Error("Hãy chọn một vị trí còn trống."); await apiRequest("/bookings", token, { method: "POST", body: JSON.stringify({ slot_id: selectedSlot.id, start_time: new Date(startTime).toISOString(), end_time: endDate.toISOString() }) }); await reload(); await loadAvailability(); }, "Đã đặt chỗ và tạo QR. Khoản giữ chỗ mô phỏng đã được ghi nhận.");
  const cancel = (booking: Booking) => run(async () => { if (!window.confirm("Bạn chắc chắn muốn hủy booking này?")) return; await apiRequest(`/bookings/${booking.id}`, token, { method: "DELETE" }); await reload(); }, "Đã hủy booking và cập nhật khoản hoàn mô phỏng.");
  const active = bookings.filter((booking) => ["PENDING", "ACTIVE", "REVIEW_REQUIRED"].includes(booking.status));
  const filtered = bookings.filter((booking) => {
    const bookingDate = booking.start_time.slice(0, 10);
    return (statusFilter === "ALL" || booking.status === statusFilter)
      && (!historyFrom || bookingDate >= historyFrom)
      && (!historyTo || bookingDate <= historyTo);
  });
  if (tab === "booking") return <section className="workspace-grid">
    {profile?.booking_blocked_until && new Date(profile.booking_blocked_until) > new Date() && <MessageBar intent="warning"><MessageBarBody>Tài khoản đang bị giới hạn đặt chỗ đến {formatTime(profile.booking_blocked_until)}.</MessageBarBody></MessageBar>}
    <Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Chọn thời gian và bãi xe</Text>} description="Sơ đồ sẽ tính lại ô trống theo đúng khoảng thời gian." /><div className="form-grid"><Field label="Bãi xe"><select value={lotId ?? ""} onChange={(event) => setLotId(Number(event.target.value))}>{lots.map((lot) => <option key={lot.id} value={lot.id}>{lot.name} - {lot.location}</option>)}</select></Field><Field label="Thời gian đến"><Input type="datetime-local" min={localDateTime(0)} value={startTime} onChange={(_, data) => setStartTime(data.value)} /></Field><Field label="Thời lượng"><select value={duration} onChange={(event) => setDuration(Number(event.target.value))}><option value={60}>1 giờ</option><option value={120}>2 giờ</option><option value={180}>3 giờ</option><option value={240}>4 giờ</option><option value={480}>8 giờ</option></select></Field></div></Card>
    <Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Sơ đồ bãi xe</Text>} description="Chọn trực tiếp một ô màu xanh còn trống." /><div className="map-legend"><span><i className="legend-swatch available" />Còn trống</span><span><i className="legend-swatch reserved" />Đã đặt</span><span><i className="legend-swatch occupied" />Đang có xe</span><span><i className="legend-swatch out" />Tạm ngừng</span></div><ParkingMap slots={slots} selectedSlotId={selectedSlot?.id} onSelect={setSelectedSlot} /></Card>
    <Card><CardHeader header={<Text weight="semibold">Xác nhận đặt chỗ</Text>} /><dl className="summary-list"><div><dt>Vị trí</dt><dd>{selectedSlot?.slot_number ?? "Chưa chọn"}</dd></div><div><dt>Thời gian</dt><dd>{formatTime(new Date(startTime).toISOString())} - {formatTime(endDate.toISOString())}</dd></div><div><dt>Giữ chỗ mô phỏng</dt><dd>{money(HOLD_AMOUNT)}</dd></div><div><dt>Hủy trước 1 giờ</dt><dd>Hoàn 100%</dd></div><div><dt>Hủy dưới 1 giờ</dt><dd>Hoàn 20%</dd></div></dl><Button appearance="primary" onClick={() => void createBooking()} disabled={loading || !selectedSlot}>Xác nhận đặt chỗ</Button></Card>
    <Card><CardHeader header={<Text weight="semibold">Khi đến bãi</Text>} description="Mở QR trong mục QR và phiên hiện tại. Nhân viên tại cổng sẽ quét QR và chụp biển số, bạn không cần nhập biển số trước." /></Card>
  </section>;
  if (tab === "active") return <section className="card-list">{active.length ? active.map((booking) => <BookingCard key={booking.id} booking={booking} token={token} lots={lots} slots={slots} onExpand={() => setExpandedQr(booking)} onCancel={() => void cancel(booking)} />) : <Empty title="Không có phiên đang hoạt động" description="Hãy đặt một vị trí trên sơ đồ để nhận QR." />}{expandedQr && <div className="modal-backdrop" role="dialog" aria-modal="true"><Card className="qr-dialog"><Text size={600} weight="semibold">QR booking #{expandedQr.id}</Text><StorageImage value={expandedQr.qr_code?.qr_image} token={token} className="qr-expanded" alt="QR parking phóng to" /><Text>Đưa mã này trước camera tại cổng vào và cổng ra.</Text><Button appearance="primary" onClick={() => setExpandedQr(null)}>Đóng</Button></Card></div>}</section>;
  return <section><div className="toolbar"><select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="ALL">Tất cả trạng thái</option>{["PENDING", "ACTIVE", "CLOSED", "CANCELLED", "EXPIRED"].map((status) => <option key={status} value={status}>{statusLabel(status)}</option>)}</select><Input type="date" aria-label="Lịch sử từ ngày" value={historyFrom} onChange={(_, data) => setHistoryFrom(data.value)} /><Input type="date" aria-label="Lịch sử đến ngày" value={historyTo} onChange={(_, data) => setHistoryTo(data.value)} /></div><div className="card-list">{filtered.length ? filtered.map((booking) => <BookingCard key={booking.id} booking={booking} token={token} lots={lots} slots={slots} onExpand={() => setExpandedQr(booking)} onCancel={() => void cancel(booking)} history />) : <Empty title="Không có lịch sử phù hợp" description="Hãy thay đổi trạng thái hoặc khoảng ngày lọc." />}</div></section>;
}

function BookingCard({ booking, token, lots, slots, onExpand, onCancel, history = false }: { booking: Booking; token: string; lots: ParkingLot[]; slots: ParkingSlot[]; onExpand: () => void; onCancel: () => void; history?: boolean }) {
  const session = booking.parking_session; const fee = session?.fee_summary;
  const slot = booking.slot ?? slots.find((item) => item.id === booking.slot_id);
  const lot = lots.find((item) => item.id === slot?.lot_id);
  const observation = session?.latest_slot_observation;
  const estimatedFee = session?.status === "ACTIVE" ? Math.max(1, Math.ceil((Date.now() - new Date(session.entry_at).getTime()) / 3_600_000)) * HOURLY_RATE : 0;
  const remainingMinutes = Math.max(0, Math.ceil((new Date(booking.start_time).getTime() - Date.now()) / 60_000));
  const downloadQr = async () => { if (!booking.qr_code?.qr_image) return; const url = await getStorageUrl(booking.qr_code.qr_image, token); const response = await fetch(url); const blob = await response.blob(); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `parking-qr-${booking.id}.png`; link.click(); URL.revokeObjectURL(link.href); };
  return <Card className="booking-detail-card"><div className="booking-heading"><div><Text size={500} weight="semibold">Vị trí {slot?.slot_number ?? `#${booking.slot_id}`}</Text><Text as="p">{lot ? `${lot.name} • ${lot.location}` : "Bãi xe"}</Text><Text as="p">{formatTime(booking.start_time)} - {formatTime(booking.end_time)}</Text></div><Badge color={statusColor(booking.status)}>{statusLabel(booking.status)}</Badge></div>
    {booking.status === "REVIEW_REQUIRED" && <MessageBar intent="warning"><MessageBarBody>Biển số đang chờ Admin đối chiếu. Xe chưa được xác nhận ra cổng.</MessageBarBody></MessageBar>}
    <div className="booking-body">{booking.qr_code?.qr_image && !history && <button className="qr-button" onClick={onExpand}><StorageImage value={booking.qr_code.qr_image} token={token} className="qr-image" alt="QR parking" /><span>Phóng to QR</span></button>}<dl className="summary-list"><div><dt>Phí giữ chỗ</dt><dd>{money(booking.hold_amount)}</dd></div><div><dt>Trạng thái phí</dt><dd>{statusLabel(booking.payment_status)}</dd></div>{booking.refund_amount > 0 && <div><dt>Hoàn lại</dt><dd>{money(booking.refund_amount)}</dd></div>}{session && <><div><dt>Biển số</dt><dd>{session.entry_plate_number}</dd></div><div><dt>Giờ vào</dt><dd>{formatTime(session.entry_at)}</dd></div><div><dt>Camera vị trí</dt><dd>{observation ? `${observation.occupied ? "Có xe" : "Không thấy xe"} • ${formatTime(observation.observed_at)}` : "Chưa ghi nhận"}</dd></div>{observation && !observation.occupied && <div className="summary-alert"><dt>Cảnh báo</dt><dd>Camera chưa thấy xe tại vị trí đã đặt</dd></div>}{estimatedFee > 0 && <div><dt>Phí tạm tính</dt><dd>{money(estimatedFee)}</dd></div>}<div><dt>Kết quả</dt><dd>{session.match_result ?? statusLabel(session.status)}</dd></div></>}{fee && <><div><dt>Phí cuối</dt><dd>{money(fee.final_fee)}</dd></div><div><dt>Hoàn dư</dt><dd>{money(fee.refund_amount)}</dd></div><div><dt>Thu thêm</dt><dd>{money(fee.additional_amount)}</dd></div></>}</dl></div>
    {observation?.image_key && !history && <div className="observation-evidence"><Text weight="semibold">Ảnh camera vị trí mới nhất</Text><StorageImage value={observation.image_key} token={token} alt="Ảnh camera vị trí mới nhất" /></div>}
    {booking.status === "PENDING" && <div className="button-row"><Text>Còn {remainingMinutes} phút đến giờ đặt</Text><Button onClick={() => void downloadQr()}>Tải QR</Button><Button onClick={onCancel}>Hủy booking</Button></div>}
  </Card>;
}

function AdminWorkspace({ tab, token, lots, slots, sessions, events, auditLogs, dashboard, revenue, awsStatus, loading, run, reload, notifyError }: { tab: string; token: string; lots: ParkingLot[]; slots: ParkingSlot[]; sessions: ParkingSession[]; events: GateEvent[]; auditLogs: AuditLog[]; dashboard: Dashboard | null; revenue: Revenue | null; awsStatus: AwsStatus | null; loading: boolean; run: (action: () => Promise<void>, success: string) => Promise<void>; reload: () => Promise<void>; notifyError: (error: unknown, title?: string) => void }) {
  if (tab === "overview") return <AdminOverview dashboard={dashboard} events={events} sessions={sessions} slots={slots} />;
  if (tab === "gate") return <GateControl token={token} slots={slots} events={events} loading={loading} run={run} reload={reload} awsStatus={awsStatus} notifyError={notifyError} />;
  if (tab === "map") return <OperationalMap token={token} lots={lots} slots={slots} sessions={sessions} awsStatus={awsStatus} run={run} reload={reload} />;
  if (tab === "sessions") return <SessionsView token={token} sessions={sessions.filter((session) => session.status === "ACTIVE")} slots={slots} events={events} />;
  if (tab === "review") return <ReviewQueue token={token} sessions={sessions.filter((session) => session.status === "REVIEW_REQUIRED")} slots={slots} loading={loading} run={run} reload={reload} />;
  if (tab === "history") return <GateHistory token={token} events={events} />;
  if (tab === "audit") return <AuditLogView logs={auditLogs} />;
  if (tab === "revenue") return <RevenueView token={token} initialRevenue={revenue} sessions={sessions} />;
  return <OperationalSettings awsStatus={awsStatus} lots={lots} slots={slots} token={token} run={run} reload={reload} />;
}

function AdminOverview({ dashboard, events, sessions, slots }: { dashboard: Dashboard | null; events: GateEvent[]; sessions: ParkingSession[]; slots: ParkingSlot[] }) {
  if (!dashboard) return <Spinner label="Đang tải dashboard" />;
  return <section className="workspace-grid"><div className="metric-grid wide-card"><Metric label="Chỗ còn trống" value={dashboard.slot_counts.AVAILABLE ?? 0} /><Metric label="Xe đang gửi" value={dashboard.active_sessions} /><Metric label="Cần duyệt biển số" value={dashboard.review_required_sessions} tone="danger" /><Metric label="Vi phạm vị trí" value={dashboard.violation_count} tone="warning" /><Metric label="Doanh thu mô phỏng" value={money(dashboard.simulated_revenue)} /><Metric label="Đã hoàn" value={money(dashboard.simulated_refunds)} /><Metric label="Thu thêm" value={money(dashboard.simulated_additional)} /></div><Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Sơ đồ vận hành</Text>} /><ParkingMap slots={slots} readOnly /></Card><Card><CardHeader header={<Text weight="semibold">Xe mới vào bãi</Text>} /><div className="compact-list">{sessions.filter((item) => item.status === "ACTIVE").slice(0, 5).map((item) => <div key={item.id}><strong>{item.entry_plate_number}</strong><span>{formatTime(item.entry_at)}</span></div>)}</div></Card><Card><CardHeader header={<Text weight="semibold">Sự kiện cổng mới nhất</Text>} /><div className="compact-list">{events.slice(0, 5).map((event) => <div key={event.id}><strong>{event.event_type} - {event.plate_number ?? "Chưa nhập"}</strong><Badge color={statusColor(event.decision ?? event.status)}>{event.decision ?? event.status}</Badge></div>)}</div></Card></section>;
}

function GateControl({ token, slots, events, loading, run, reload, awsStatus, notifyError }: { token: string; slots: ParkingSlot[]; events: GateEvent[]; loading: boolean; run: (action: () => Promise<void>, success: string) => Promise<void>; reload: () => Promise<void>; awsStatus: AwsStatus | null; notifyError: (error: unknown, title?: string) => void }) {
  const [direction, setDirection] = useState<"check-in" | "check-out">("check-in");
  const [qrToken, setQrToken] = useState("");
  const [manualPlate, setManualPlate] = useState("");
  const [plateFile, setPlateFile] = useState<File | null>(null);
  const [platePreview, setPlatePreview] = useState("");
  const [plateImageKey, setPlateImageKey] = useState("");
  const [checkoutPreview, setCheckoutPreview] = useState<CheckoutPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [stage, setStage] = useState("Sẵn sàng");
  const [result, setResult] = useState<{ decision: string; plate_number?: string; status?: string; booking_id?: number; slot_id?: number; session_id?: number; match_result?: string } | null>(null);
  const qrVideoRef = useRef<HTMLVideoElement>(null);
  const plateVideoRef = useRef<HTMLVideoElement>(null);
  const qrControls = useRef<IScannerControls | null>(null);
  const plateStream = useRef<MediaStream | null>(null);
  const eventId = useRef("");
  useEffect(() => () => { qrControls.current?.stop(); plateStream.current?.getTracks().forEach((track) => track.stop()); }, []);
  const showGateError = (error: unknown, title: string) => { setStage(readableError(error)); notifyError(error, title); };
  const acceptQrToken = async (value: string) => {
    setQrToken(value);
    setCheckoutPreview(null);
    if (direction === "check-in") {
      setStage("Đã đọc QR. Hãy chụp biển số.");
      return;
    }
    setPreviewLoading(true);
    setStage("Đang tải ảnh biển số lúc vào...");
    try {
      const preview = await apiRequest<CheckoutPreview>(`/gate/check-out-preview?qr_token=${encodeURIComponent(value)}`, token);
      setCheckoutPreview(preview);
      setStage("Đã tải ảnh lúc vào. Hãy chụp ảnh lúc ra và nhập biển số để đối chiếu.");
    } catch (error) {
      showGateError(error, "Không tải được thông tin check-in");
    } finally {
      setPreviewLoading(false);
    }
  };
  const startQr = async () => { setStage("Đang mở camera QR"); const { BrowserQRCodeReader } = await import("@zxing/browser"); const reader = new BrowserQRCodeReader(); qrControls.current = await reader.decodeFromVideoDevice(undefined, qrVideoRef.current!, (scanResult) => { if (scanResult) { qrControls.current?.stop(); void acceptQrToken(scanResult.getText()); } }); };
  const decodeQrFile = async (file?: File) => { if (!file) return; const { BrowserQRCodeReader } = await import("@zxing/browser"); const url = URL.createObjectURL(file); try { const decoded = await new BrowserQRCodeReader().decodeFromImageUrl(url); await acceptQrToken(decoded.getText()); } finally { URL.revokeObjectURL(url); } };
  const startPlateCamera = async () => { plateStream.current?.getTracks().forEach((track) => track.stop()); const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false }); plateStream.current = stream; if (plateVideoRef.current) { plateVideoRef.current.srcObject = stream; await plateVideoRef.current.play(); } setStage("Camera biển số đã sẵn sàng"); };
  const capturePlate = () => { const video = plateVideoRef.current; if (!video?.videoWidth) { showGateError(new Error("Camera chưa sẵn sàng. Hãy mở camera và chờ hình ảnh xuất hiện."), "Chưa thể chụp ảnh"); return; } const canvas = document.createElement("canvas"); canvas.width = video.videoWidth; canvas.height = video.videoHeight; canvas.getContext("2d")?.drawImage(video, 0, 0); canvas.toBlob((blob) => { if (!blob) return; const file = new File([blob], `plate-${Date.now()}.jpg`, { type: "image/jpeg" }); setPlateFile(file); setPlatePreview(URL.createObjectURL(file)); setPlateImageKey(""); setManualPlate(""); setStage("Đã chụp ảnh. Hãy nhập biển số nhìn thấy trong ảnh."); }, "image/jpeg", .9); };
  const choosePlateFile = (file?: File) => { if (!file) return; setPlateFile(file); setPlatePreview(URL.createObjectURL(file)); setPlateImageKey(""); setManualPlate(""); setStage("Đã chọn ảnh. Hãy nhập biển số nhìn thấy trong ảnh."); };
  const upload = async (file: File) => { if (awsStatus?.storage_provider === "s3") { const presign = await apiRequest<{ key: string; upload_url: string }>("/uploads/presign", token, { method: "POST", body: JSON.stringify({ category: "plate", content_type: file.type }) }); const uploaded = await fetch(presign.upload_url, { method: "PUT", headers: { "Content-Type": file.type }, body: file }); if (!uploaded.ok) throw new Error("Không thể upload ảnh lên S3."); return presign.key; } const form = new FormData(); form.append("category", "plate"); form.append("file", file); return (await apiRequest<{ key: string }>("/uploads/local", token, { method: "POST", body: form })).key; };
  const submitCheckIn = () => run(async () => { if (!qrToken) throw new Error("Chưa quét được QR."); if (!plateFile) throw new Error("Hãy chụp hoặc tải ảnh biển số."); if (manualPlate.trim().length < 5) throw new Error("Hãy nhập biển số nhìn thấy trong ảnh."); eventId.current ||= crypto.randomUUID(); setStage("Đang lưu ảnh và biển số check-in"); const imageKey = plateImageKey || await upload(plateFile); setPlateImageKey(imageKey); const response = await apiRequest<{ decision: string; plate_number: string; status: string; booking_id: number; slot_id: number; session_id: number; match_result?: string }>("/gate/check-in", token, { method: "POST", body: JSON.stringify({ qr_token: qrToken.trim(), plate_number: manualPlate.trim(), image_key: imageKey, event_id: eventId.current, camera_id: "ADMIN-CHECK-IN" }) }); setResult(response); setStage("Đã cho phép qua cổng"); await reload(); }, "Check-in thành công. Phiên gửi xe đã mở.");
  const decideCheckout = (confirmed: boolean) => run(async () => { if (!qrToken || !checkoutPreview) throw new Error("Hãy quét QR và tải thông tin check-in."); if (confirmed && !plateFile) throw new Error("Hãy chụp hoặc tải ảnh biển số lúc ra."); if (confirmed && manualPlate.trim().length < 5) throw new Error("Hãy nhập biển số nhìn thấy trong ảnh lúc ra."); eventId.current ||= crypto.randomUUID(); setStage(confirmed ? "Đang lưu ảnh và đối chiếu biển số lúc ra..." : "Đang ghi nhận từ chối..."); const imageKey = confirmed && plateFile ? (plateImageKey || await upload(plateFile)) : undefined; if (imageKey) setPlateImageKey(imageKey); const response = await apiRequest<{ decision: string; plate_number: string; status: string; booking_id: number; slot_id: number; session_id: number; match_result?: string }>("/gate/check-out", token, { method: "POST", body: JSON.stringify({ qr_token: qrToken.trim(), event_id: eventId.current, confirmed, plate_number: confirmed ? manualPlate.trim() : undefined, image_key: imageKey, camera_id: "ADMIN-CHECK-OUT" }) }); setResult(response); setStage(response.decision === "REVIEW_REQUIRED" ? "Biển số lúc ra không khớp. Phiên đã chuyển sang Cần duyệt." : confirmed ? "Biển số khớp. Đã xác nhận cho xe ra." : "Không xác nhận. Phiên gửi xe vẫn đang hoạt động."); await reload(); }, confirmed ? "Đã lưu ảnh và xử lý yêu cầu check-out." : "Đã từ chối cho xe ra và giữ nguyên phiên gửi xe.");
  const reset = () => { eventId.current = ""; setQrToken(""); setManualPlate(""); setPlateFile(null); setPlatePreview(""); setPlateImageKey(""); setCheckoutPreview(null); setPreviewLoading(false); setResult(null); setStage("Sẵn sàng"); };
  return <section className="workspace-grid">
    <Card className="wide-card gate-status"><div><Text weight="semibold" size={500}>Điều khiển cổng</Text><Text as="p">{stage}</Text></div><div className="segmented"><Button appearance={direction === "check-in" ? "primary" : "secondary"} onClick={() => { setDirection("check-in"); reset(); }}>Cổng vào</Button><Button appearance={direction === "check-out" ? "primary" : "secondary"} onClick={() => { setDirection("check-out"); reset(); }}>Cổng ra</Button></div></Card>
    <Card><CardHeader header={<Text weight="semibold">1. Quét QR</Text>} description="Dùng webcam hoặc tải ảnh QR." /><video ref={qrVideoRef} className="camera-frame" muted playsInline /><div className="button-row"><Button onClick={() => void startQr().catch((error) => showGateError(error, "Không mở được camera QR"))}>Mở camera QR</Button><label className="file-button">Chọn ảnh QR<input type="file" accept="image/*" onChange={(event) => void decodeQrFile(event.target.files?.[0]).catch(() => showGateError(new Error("Không tìm thấy mã QR hợp lệ trong ảnh đã chọn."), "Không đọc được QR"))} /></label></div><Field label="QR đã đọc"><Input value={qrToken} readOnly /></Field></Card>
    <Card>
      {direction === "check-in" ? <>
        <CardHeader header={<Text weight="semibold">2. Chụp và nhập biển số</Text>} description="Chụp hoặc tải ảnh, sau đó Admin nhập biển số nhìn thấy trong ảnh." />
        <video ref={plateVideoRef} className="camera-frame" muted playsInline />
        {platePreview && <img className="camera-frame" src={platePreview} alt="Ảnh biển số vừa chụp" />}
        <div className="button-row"><Button onClick={() => void startPlateCamera().catch((error) => showGateError(error, "Không mở được camera biển số"))}>Mở camera biển số</Button><Button onClick={capturePlate}>Chụp ảnh</Button><label className="file-button">Tải ảnh lên<input type="file" accept="image/jpeg,image/png" onChange={(event) => choosePlateFile(event.target.files?.[0])} /></label></div>
        <Field label="Biển số trong ảnh" required><Input value={manualPlate} onChange={(_, data) => setManualPlate(data.value.toUpperCase())} placeholder="51A-123.45" /></Field>
      </> : <>
        <CardHeader header={<Text weight="semibold">2. Chụp và đối chiếu xe ra</Text>} description="Ảnh lúc vào được giữ bên trái. Chụp ảnh lúc ra, nhập biển số và để hệ thống so khớp." />
        {previewLoading && <Spinner label="Đang tải ảnh lúc vào" />}
        {checkoutPreview ? <div className="review-images"><div><Text weight="semibold">Ảnh lúc vào · {checkoutPreview.entry_plate_number}</Text><StorageImage value={checkoutPreview.entry_image_key} token={token} className="evidence-image checkout-evidence-image" alt="Ảnh biển số lúc vào" /><Text as="p">{formatTime(checkoutPreview.entry_at)} · Vị trí {slots.find((slot) => slot.id === checkoutPreview.slot_id)?.slot_number ?? `#${checkoutPreview.slot_id}`}</Text></div><div><Text weight="semibold">Ảnh lúc ra</Text>{platePreview ? <img className="evidence-image checkout-evidence-image" src={platePreview} alt="Ảnh biển số lúc ra vừa chụp" /> : <video ref={plateVideoRef} className="camera-frame checkout-camera-frame" muted playsInline />}<div className="button-row"><Button onClick={() => void startPlateCamera().catch((error) => showGateError(error, "Không mở được camera biển số"))}>Mở camera biển số</Button><Button onClick={capturePlate}>Chụp ảnh</Button><label className="file-button">Tải ảnh lên<input type="file" accept="image/jpeg,image/png" onChange={(event) => choosePlateFile(event.target.files?.[0])} /></label></div><Field label="Biển số lúc ra" required><Input value={manualPlate} onChange={(_, data) => setManualPlate(data.value.toUpperCase())} placeholder="51A-123.45" /></Field></div></div> : <div className="evidence-image image-placeholder">Quét QR để tải ảnh lúc vào</div>}
      </>}
    </Card>
    <Card className="wide-card gate-action"><div><Text weight="semibold">Kết quả xử lý</Text>{result ? <Badge color={statusColor(result.decision)}>{result.decision}</Badge> : <Text>Chưa xử lý</Text>}</div>{result && <dl className="gate-result-grid"><div><dt>{direction === "check-in" ? "Biển số Admin nhập" : "Biển số lúc ra"}</dt><dd>{result.plate_number ?? "-"}</dd></div><div><dt>Ảnh biển số</dt><dd>{direction === "check-in" ? "Đã lưu làm bằng chứng" : "Đã lưu ảnh lúc ra để đối chiếu"}</dd></div><div><dt>Booking</dt><dd>{result.booking_id ? `#${result.booking_id}` : "-"}</dd></div><div><dt>Vị trí</dt><dd>{result.slot_id ? slots.find((slot) => slot.id === result.slot_id)?.slot_number ?? `#${result.slot_id}` : "-"}</dd></div></dl>}<div className="button-row">{direction === "check-in" ? <Button appearance="primary" onClick={() => void submitCheckIn()} disabled={loading || !qrToken || !plateFile || manualPlate.trim().length < 5 || result?.decision === "APPROVED"}>Xử lý check-in</Button> : <><Button appearance="primary" onClick={() => void decideCheckout(true)} disabled={loading || !qrToken || !checkoutPreview || !plateFile || manualPlate.trim().length < 5 || Boolean(result)}>Đối chiếu và cho xe ra</Button><Button onClick={() => void decideCheckout(false)} disabled={loading || !qrToken || !checkoutPreview || Boolean(result)}>Không xác nhận</Button></>}<Button onClick={reset}>Làm lượt mới</Button></div></Card>
    <Card className="wide-card"><CardHeader header={<Text weight="semibold">10 sự kiện gần nhất</Text>} /><GateEventTable token={token} events={events.slice(0, 10)} /></Card>
  </section>;
}

function OperationalMap({ token, lots, slots, sessions, awsStatus, run, reload }: { token: string; lots: ParkingLot[]; slots: ParkingSlot[]; sessions: ParkingSession[]; awsStatus: AwsStatus | null; run: (action: () => Promise<void>, success: string) => Promise<void>; reload: () => Promise<void> }) {
  const [status, setStatus] = useState("ALL");
  const [zone, setZone] = useState("ALL");
  const [selected, setSelected] = useState<ParkingSlot | null>(null);
  const [cameraMode, setCameraMode] = useState<"AUTO" | "MANUAL">("AUTO");
  const [manualOccupied, setManualOccupied] = useState(true);
  const [observationFile, setObservationFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [observations, setObservations] = useState<SlotObservation[]>([]);
  const videoRef = useRef<HTMLVideoElement>(null);
  const cameraStream = useRef<MediaStream | null>(null);
  const filtered = slots.filter((slot) => (status === "ALL" || slot.status === status) && (zone === "ALL" || slot.slot_number.startsWith(zone)));
  const selectedSession = selected ? sessions.find((session) => session.slot_id === selected.id && ["ACTIVE", "REVIEW_REQUIRED"].includes(session.status)) : undefined;

  useEffect(() => () => cameraStream.current?.getTracks().forEach((track) => track.stop()), []);
  useEffect(() => { if (!selected) return; void apiRequest<SlotObservation[]>(`/admin/slot-observations?slot_id=${selected.id}&limit=5`, token).then(setObservations).catch(() => setObservations([])); }, [selected, token]);

  const update = (data: Record<string, unknown>, message: string) => selected && run(async () => { await apiRequest(`/admin/slots/${selected.id}`, token, { method: "PATCH", body: JSON.stringify(data) }); await reload(); }, message);
  const startCamera = async () => { cameraStream.current?.getTracks().forEach((track) => track.stop()); const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }); cameraStream.current = stream; if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play(); } };
  const setFile = (file?: File) => { if (!file) return; setObservationFile(file); setPreview(URL.createObjectURL(file)); };
  const capture = () => { const video = videoRef.current; if (!video?.videoWidth) return; const canvas = document.createElement("canvas"); canvas.width = video.videoWidth; canvas.height = video.videoHeight; canvas.getContext("2d")?.drawImage(video, 0, 0); canvas.toBlob((blob) => blob && setFile(new File([blob], `slot-${selected?.slot_number ?? "camera"}-${Date.now()}.jpg`, { type: "image/jpeg" })), "image/jpeg", .9); };
  const upload = async (file: File) => { if (awsStatus?.storage_provider === "s3") { const presign = await apiRequest<{ key: string; upload_url: string }>("/uploads/presign", token, { method: "POST", body: JSON.stringify({ category: "slot", content_type: file.type }) }); const response = await fetch(presign.upload_url, { method: "PUT", headers: { "Content-Type": file.type }, body: file }); if (!response.ok) throw new Error("Không thể upload ảnh camera lên S3."); return presign.key; } const form = new FormData(); form.append("category", "slot"); form.append("file", file); return (await apiRequest<{ key: string }>("/uploads/local", token, { method: "POST", body: form })).key; };
  const record = () => run(async () => { if (!selected) throw new Error("Hãy chọn một vị trí."); if (cameraMode === "AUTO" && !observationFile) throw new Error("Hãy chụp hoặc tải ảnh camera để AI phân tích."); const imageKey = observationFile ? await upload(observationFile) : undefined; const body = cameraMode === "AUTO" ? { slot_id: selected.id, image_key: imageKey } : { slot_id: selected.id, occupied: manualOccupied, confidence: 1, image_key: imageKey }; const result = await apiRequest<SlotObservation>("/admin/slot-observations", token, { method: "POST", body: JSON.stringify(body) }); setObservations((current) => [result, ...current].slice(0, 5)); await reload(); if (result.violation_detected) throw new Error("AI phát hiện xe đỗ sai trạng thái mong đợi. Cảnh báo đã được ghi audit log."); }, cameraMode === "AUTO" ? "AI đã phân tích ảnh camera vị trí." : "Đã ghi nhận quan sát thủ công.");
  const removeSlot = () => selected && run(async () => { if (!window.confirm(`Xóa vị trí ${selected.slot_number}?`)) return; await apiRequest(`/admin/slots/${selected.id}`, token, { method: "DELETE" }); setSelected(null); await reload(); }, "Đã xóa vị trí chưa có lịch sử booking.");

  return <section className="workspace-grid">
    <Card className="wide-card"><div className="toolbar"><select value={status} onChange={(event) => setStatus(event.target.value)}><option value="ALL">Mọi trạng thái</option>{["AVAILABLE", "RESERVED", "OCCUPIED", "OUT_OF_SERVICE"].map((item) => <option key={item} value={item}>{statusLabel(item)}</option>)}</select><select value={zone} onChange={(event) => setZone(event.target.value)}><option value="ALL">Mọi khu</option>{["A", "B", "C"].map((item) => <option key={item} value={item}>Khu {item}</option>)}</select></div><ParkingMap slots={filtered} selectedSlotId={selected?.id} onSelect={setSelected} selectAny /></Card>
    {selected && <Card><CardHeader header={<Text weight="semibold">Vị trí {selected.slot_number}</Text>} description={`${lots.find((lot) => lot.id === selected.lot_id)?.name ?? "Bãi xe"} • ${statusLabel(selected.status)}`} />{selectedSession ? <dl className="summary-list"><div><dt>Biển số</dt><dd>{selectedSession.entry_plate_number}</dd></div><div><dt>Booking</dt><dd>#{selectedSession.booking_id}</dd></div><div><dt>Giờ vào</dt><dd>{formatTime(selectedSession.entry_at)}</dd></div><div><dt>Phiên</dt><dd>{statusLabel(selectedSession.status)}</dd></div></dl> : <Text as="p">Không có phiên gửi xe tại vị trí này.</Text>}<div className="button-stack"><Button onClick={() => void update({ monitored: !selected.monitored }, selected.monitored ? "Đã bỏ camera demo." : "Đã gắn camera demo.")}>{selected.monitored ? "Bỏ camera demo" : "Gắn camera demo"}</Button><Button onClick={() => void update({ status: selected.status === "OUT_OF_SERVICE" ? "AVAILABLE" : "OUT_OF_SERVICE" }, "Đã cập nhật trạng thái vị trí.")}>{selected.status === "OUT_OF_SERVICE" ? "Mở lại vị trí" : "Tạm ngừng vị trí"}</Button><Button onClick={() => void removeSlot()}>Xóa vị trí</Button></div></Card>}
    {selected && <Card><CardHeader header={<Text weight="semibold">Camera AI vị trí đỗ</Text>} description="AI tự phát hiện có xe/không có xe từ webcam hoặc ảnh tải lên." /><div className="segmented"><Button appearance={cameraMode === "AUTO" ? "primary" : "secondary"} onClick={() => setCameraMode("AUTO")}>AI tự động</Button><Button appearance={cameraMode === "MANUAL" ? "primary" : "secondary"} onClick={() => setCameraMode("MANUAL")}>Ngoại lệ thủ công</Button></div><video ref={videoRef} className="camera-frame" muted playsInline />{preview && <img src={preview} className="camera-frame" alt="Ảnh camera vị trí" />}<div className="button-row"><Button onClick={() => void startCamera()}>Mở webcam</Button><Button onClick={capture}>Chụp ảnh</Button><label className="file-button">Tải ảnh<input type="file" accept="image/jpeg,image/png" onChange={(event) => setFile(event.target.files?.[0])} /></label></div>{cameraMode === "MANUAL" && <Field label="Kết quả đã kiểm tra"><select value={manualOccupied ? "occupied" : "empty"} onChange={(event) => setManualOccupied(event.target.value === "occupied")}><option value="occupied">Có xe</option><option value="empty">Không có xe</option></select></Field>}<Button appearance="primary" onClick={() => void record()}>Phân tích và ghi nhận</Button></Card>}
    {selected && <Card className="wide-card"><CardHeader header={<Text weight="semibold">5 quan sát gần nhất</Text>} />{observations.length ? <div className="observation-list">{observations.map((item) => <div className="observation-row" key={item.id}><StorageImage value={item.image_key} token={token} className="event-thumb" alt={`Quan sát vị trí ${selected.slot_number}`} /><strong>{item.occupied ? "Có xe" : "Không có xe"} • {item.confidence == null ? "-" : `${Math.round(Number(item.confidence) * 100)}%`}</strong><Badge color={item.violation_detected ? "danger" : "success"}>{item.violation_detected ? "Sai trạng thái" : "Khớp"}</Badge><span>{formatTime(item.observed_at)}</span></div>)}</div> : <Text>Chưa có quan sát.</Text>}</Card>}
  </section>;
}

function SessionsView({ token, sessions, slots, events }: { token: string; sessions: ParkingSession[]; slots: ParkingSlot[]; events: GateEvent[] }) {
  const [search, setSearch] = useState("");
  const filtered = sessions.filter((item) => `${item.entry_plate_number} ${item.booking_id} ${item.user_id} ${item.slot_id}`.toLowerCase().includes(search.toLowerCase()));
  return <section><div className="toolbar"><Input placeholder="Tìm biển số, booking, User hoặc ô đỗ" value={search} onChange={(_, data) => setSearch(data.value)} /></div><div className="card-list">{filtered.length ? filtered.map((session) => {
    const sessionEvents = events.filter((event) => event.parking_session_id === session.id).sort((left, right) => left.created_at.localeCompare(right.created_at));
    return <Card className="session-card" key={session.id}><div className="session-detail"><StorageImage value={session.entry_image_key} token={token} alt="Ảnh biển số lúc vào" /><div><Text size={500} weight="semibold">{session.entry_plate_number}</Text><Text as="p">Vị trí {slots.find((slot) => slot.id === session.slot_id)?.slot_number ?? session.slot_id}</Text><Text as="p">Booking #{session.booking_id} • User #{session.user_id}</Text><Text as="p">Vào lúc {formatTime(session.entry_at)}</Text></div><Badge color="informative">Đang trong bãi</Badge></div><details className="session-timeline"><summary>Xem timeline phiên</summary><div className="timeline-list"><div><strong>Booking #{session.booking_id}</strong><span>Đã xác nhận vị trí #{session.slot_id}</span></div>{sessionEvents.map((event) => <div key={event.id}><strong>{event.event_type === "CHECK_IN" ? "Xe vào cổng" : "Xe ra cổng"}</strong><span>{formatTime(event.created_at)} • {event.plate_number ?? "Chưa đọc biển số"} • {event.decision ?? event.status}</span></div>)}</div></details></Card>;
  }) : <Empty title="Không tìm thấy xe" description="Không có phiên đang gửi phù hợp với từ khóa." />}</div></section>;
}

function ReviewQueue({ token, sessions, slots, loading, run, reload }: { token: string; sessions: ParkingSession[]; slots: ParkingSlot[]; loading: boolean; run: (action: () => Promise<void>, success: string) => Promise<void>; reload: () => Promise<void> }) {
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [correctedPlates, setCorrectedPlates] = useState<Record<number, string>>({});
  const decide = (session: ParkingSession, action: "override" | "reject") => run(async () => {
    const reason = reasons[session.id]?.trim();
    if (!reason || reason.length < 3) throw new Error("Bắt buộc nhập lý do xử lý.");
    const correctedPlate = (correctedPlates[session.id] ?? session.exit_plate_number ?? "").trim();
    if (action === "override" && correctedPlate.length < 5) throw new Error("Hãy nhập biển số ra đã xác minh.");
    await apiRequest(`/admin/sessions/${session.id}/${action}`, token, { method: "POST", body: JSON.stringify({ reason, corrected_plate_number: action === "override" ? correctedPlate : undefined }) });
    await reload();
  }, action === "override" ? "Đã duyệt cho xe ra, cập nhật biển số và ghi audit log." : "Đã từ chối mở cổng và ghi audit log.");
  return <section className="card-list">{sessions.length ? sessions.map((session) => <Card key={session.id} className="review-card"><div className="review-images"><div><Text weight="semibold">Cổng vào · Admin nhập: {session.entry_plate_number}</Text><StorageImage value={session.entry_image_key} token={token} alt="Biển số cổng vào" /></div><div><Text weight="semibold">Cổng ra · Admin nhập: {session.exit_plate_number ?? "Chưa nhập"}</Text><StorageImage value={session.exit_image_key} token={token} alt="Biển số cổng ra" /></div></div><MessageBar intent="warning"><MessageBarBody>Vị trí {slots.find((slot) => slot.id === session.slot_id)?.slot_number ?? session.slot_id} • Biển số nhập lúc ra không khớp với lúc vào.</MessageBarBody></MessageBar><Field label="Biển số ra đã xác minh" required><Input value={correctedPlates[session.id] ?? session.exit_plate_number ?? ""} onChange={(_, data) => setCorrectedPlates((current) => ({ ...current, [session.id]: data.value.toUpperCase() }))} placeholder="51A-123.45" /></Field><Field label="Lý do xử lý" required><Textarea value={reasons[session.id] ?? ""} onChange={(_, data) => setReasons((current) => ({ ...current, [session.id]: data.value }))} placeholder="Ví dụ: Đã đối chiếu giấy tờ và hình ảnh thực tế" /></Field><div className="button-row"><Button appearance="primary" onClick={() => void decide(session, "override")} disabled={loading || (reasons[session.id]?.trim().length ?? 0) < 3}>Duyệt cho xe ra</Button><Button onClick={() => void decide(session, "reject")} disabled={loading || (reasons[session.id]?.trim().length ?? 0) < 3}>Từ chối mở cổng</Button></div></Card>) : <Empty title="Không có phiên cần duyệt" description="Các trường hợp biển số nhập lúc ra không khớp sẽ xuất hiện tại đây." />}</section>;
}

function GateHistory({ token, events }: { token: string; events: GateEvent[] }) {
  const [type, setType] = useState("ALL");
  const [decision, setDecision] = useState("ALL");
  const [date, setDate] = useState("");
  const [search, setSearch] = useState("");
  const filtered = events.filter((event) => (type === "ALL" || event.event_type === type)
    && (decision === "ALL" || (event.decision ?? event.status) === decision)
    && (!date || event.created_at.slice(0, 10) === date)
    && `${event.plate_number ?? ""} ${event.event_id}`.toLowerCase().includes(search.toLowerCase()));
  return <section><div className="toolbar"><select value={type} onChange={(event) => setType(event.target.value)}><option value="ALL">Cổng vào và ra</option><option value="CHECK_IN">Cổng vào</option><option value="CHECK_OUT">Cổng ra</option></select><select value={decision} onChange={(event) => setDecision(event.target.value)}><option value="ALL">Mọi kết quả</option><option value="APPROVED">Đã cho qua</option><option value="REVIEW_REQUIRED">Cần duyệt</option><option value="DENIED">Từ chối</option></select><Input type="date" aria-label="Ngày sự kiện" value={date} onChange={(_, data) => setDate(data.value)} /><Input placeholder="Tìm biển số hoặc event ID" value={search} onChange={(_, data) => setSearch(data.value)} /></div>{filtered.length ? <GateEventTable token={token} events={filtered} /> : <Empty title="Không có sự kiện phù hợp" description="Hãy thay đổi bộ lọc cổng, kết quả hoặc ngày." />}</section>;
}
function AuditLogView({ logs }: { logs: AuditLog[] }) {
  const [search, setSearch] = useState("");
  const filtered = logs.filter((log) => `${log.action} ${log.entity_type} ${log.entity_id} ${log.reason ?? ""}`.toLowerCase().includes(search.toLowerCase()));
  return <section><div className="toolbar"><Input placeholder="Tìm hành động, đối tượng hoặc lý do" value={search} onChange={(_, data) => setSearch(data.value)} /></div>{filtered.length ? <div className="event-table audit-table"><div className="table-head"><span>Hành động</span><span>Đối tượng</span><span>Thay đổi</span><span>Lý do / người xử lý</span><span>Thời gian</span></div>{filtered.map((log) => <div className="table-row" key={log.id}>
    <span className="audit-action"><Badge appearance="tint" color={auditActionColor(log.action)}>{auditActionLabel(log.action)}</Badge><small>{log.action}</small></span>
    <span className="audit-entity"><Badge appearance="outline" color="subtle">{auditEntityLabel(log.entity_type)}</Badge><strong>#{log.entity_id}</strong></span>
    <span className="audit-change"><Badge appearance="tint" color={auditStatusColor(log.previous_status)}>{auditStatusLabel(log.previous_status)}</Badge><span className="audit-change-arrow" aria-hidden>→</span><Badge appearance="tint" color={auditStatusColor(log.next_status)}>{auditStatusLabel(log.next_status)}</Badge></span>
    <span className="audit-reason"><span>{log.reason ?? "Không có lý do bổ sung"}</span><Badge appearance="outline" color="subtle">{log.actor_user_id ? `Admin #${log.actor_user_id}` : "Hệ thống"}</Badge></span>
    <span className="audit-time"><strong>{formatTime(log.created_at)}</strong></span>
  </div>)}</div> : <Empty title="Không tìm thấy nhật ký" description="Không có bản ghi phù hợp với từ khóa hiện tại." />}</section>;
}
function GateEventTable({ token, events }: { token: string; events: GateEvent[] }) { return <div className="event-table"><div className="table-head"><span>Ảnh</span><span>Sự kiện</span><span>Biển số</span><span>Kết quả</span><span>Thời gian</span></div>{events.map((event) => <div className="table-row" key={event.id}><StorageImage value={event.image_key} token={token} className="event-thumb" alt="Ảnh sự kiện cổng" /><span><strong>{event.event_type}</strong><small>{event.event_id}</small><small>{event.camera_id ?? "Không có camera ID"}</small></span><span>{event.plate_number ?? "-"}<small>Admin nhập thủ công</small></span><span><Badge color={statusColor(event.decision ?? event.status)}>{event.decision ?? event.status}</Badge>{event.failure_reason && <small>{event.failure_reason}</small>}</span><span>{formatTime(event.created_at)}<small>{event.booking_id ? `Booking #${event.booking_id}` : ""}</small></span></div>)}</div>; }

function RevenueView({ token, initialRevenue, sessions }: { token: string; initialRevenue: Revenue | null; sessions: ParkingSession[] }) {
  const [revenue, setRevenue] = useState(initialRevenue);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  useEffect(() => setRevenue(initialRevenue), [initialRevenue]);
  if (!revenue) return <Spinner />;
  const filter = async () => { const query = new URLSearchParams(); if (dateFrom) query.set("date_from", dateFrom); if (dateTo) query.set("date_to", dateTo); setRevenue(await apiRequest<Revenue>(`/admin/revenue?${query}`, token)); };
  const exportCsv = () => {
    const filteredSessions = sessions.filter((item) => item.fee_summary && (!dateFrom || item.entry_at.slice(0, 10) >= dateFrom) && (!dateTo || item.entry_at.slice(0, 10) <= dateTo));
    const rows = [["Phiên", "Booking", "Biển số", "Giờ vào", "Giờ ra", "Giữ chỗ", "Phí cuối", "Hoàn lại", "Thu thêm", "Trạng thái"], ...filteredSessions.map((item) => [item.id, item.booking_id, item.entry_plate_number, item.entry_at, item.exit_at ?? "", item.fee_summary?.hold_amount ?? 0, item.fee_summary?.final_fee ?? 0, item.fee_summary?.refund_amount ?? 0, item.fee_summary?.additional_amount ?? 0, item.status])];
    const csv = rows.map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n");
    const blob = new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `smart-parking-fees-${new Date().toISOString().slice(0, 10)}.csv`; link.click(); URL.revokeObjectURL(link.href);
  };
  return <section className="workspace-grid"><MessageBar className="wide-card" intent="warning"><MessageBarBody>Toàn bộ số liệu dưới đây là mô phỏng. Hệ thống không gọi cổng thanh toán thật.</MessageBarBody></MessageBar><Card className="wide-card"><CardHeader header={<Text weight="semibold">Khoảng thời gian báo cáo</Text>} /><div className="form-grid"><Field label="Từ ngày"><Input type="date" value={dateFrom} onChange={(_, data) => setDateFrom(data.value)} /></Field><Field label="Đến ngày"><Input type="date" value={dateTo} onChange={(_, data) => setDateTo(data.value)} /></Field><Button onClick={() => void filter()}>Áp dụng</Button></div></Card><div className="metric-grid wide-card"><Metric label="Tổng giữ chỗ" value={money(revenue.hold_amount)} /><Metric label="Phí cuối" value={money(revenue.final_fee)} /><Metric label="Đã hoàn" value={money(revenue.refund_amount)} /><Metric label="Thu thêm" value={money(revenue.additional_amount)} /><Metric label="Phí no-show" value={money(revenue.no_show_amount)} /></div><Card className="wide-card"><CardHeader header={<Text weight="semibold">Xuất báo cáo phí Workshop</Text>} description="CSV gồm từng phiên, phí giữ chỗ, phí cuối, hoàn lại và thu thêm trong khoảng ngày đã chọn." action={<Button onClick={exportCsv}>Xuất CSV phí</Button>} /></Card></section>;
}

function OperationalSettings({ awsStatus, lots, slots, token, run, reload }: { awsStatus: AwsStatus | null; lots: ParkingLot[]; slots: ParkingSlot[]; token: string; run: (action: () => Promise<void>, success: string) => Promise<void>; reload: () => Promise<void> }) {
  const [checks, setChecks] = useState<Record<string, AwsCheck>>({});
  const [checking, setChecking] = useState("");
  const [newLotName, setNewLotName] = useState("");
  const [newLocation, setNewLocation] = useState("");
  const [selectedLotId, setSelectedLotId] = useState<number | null>(lots[0]?.id ?? null);
  const selectedLot = lots.find((lot) => lot.id === selectedLotId);
  const [editName, setEditName] = useState(selectedLot?.name ?? "");
  const [editLocation, setEditLocation] = useState(selectedLot?.location ?? "");
  const [slotNumber, setSlotNumber] = useState("");
  const [storageProvider, setStorageProvider] = useState("local");
  const [awsRegion, setAwsRegion] = useState("ap-southeast-1");
  const [s3Bucket, setS3Bucket] = useState("");
  const [cognitoEnabled, setCognitoEnabled] = useState(false);
  const [cognitoPoolId, setCognitoPoolId] = useState("");
  const [cognitoClientId, setCognitoClientId] = useState("");
  const [aiFunctionName, setAiFunctionName] = useState("");
  const [databaseSecretArn, setDatabaseSecretArn] = useState("");
  const [databaseHost, setDatabaseHost] = useState("");
  const [databaseProxyHost, setDatabaseProxyHost] = useState("");
  const [databaseName, setDatabaseName] = useState("smart_parking");
  const [databasePort, setDatabasePort] = useState("5432");
  useEffect(() => { if (!selectedLotId && lots[0]) setSelectedLotId(lots[0].id); }, [lots, selectedLotId]);
  useEffect(() => { setEditName(selectedLot?.name ?? ""); setEditLocation(selectedLot?.location ?? ""); }, [selectedLot]);
  useEffect(() => { if (awsStatus) { setStorageProvider(awsStatus.storage_provider); setAwsRegion(awsStatus.region); setS3Bucket(awsStatus.s3_bucket ?? ""); setCognitoEnabled(awsStatus.cognito_enabled); setCognitoPoolId(awsStatus.cognito_user_pool_id ?? ""); setCognitoClientId(awsStatus.cognito_app_client_id ?? ""); setAiFunctionName(awsStatus.ai_function_name ?? ""); setDatabaseSecretArn(awsStatus.database_secret_arn ?? ""); setDatabaseHost(awsStatus.database_host ?? ""); setDatabaseProxyHost(awsStatus.database_proxy_host ?? ""); setDatabaseName(awsStatus.database_name); setDatabasePort(String(awsStatus.database_port)); } }, [awsStatus]);

  const check = async (service: string) => { setChecking(service); try { const result = await apiRequest<AwsCheck>(`/admin/integrations/aws/check?service=${service}`, token); setChecks((current) => ({ ...current, [service]: result })); } finally { setChecking(""); } };
  const createLot = () => run(async () => { await apiRequest("/admin/parking-lots", token, { method: "POST", body: JSON.stringify({ name: newLotName, location: newLocation, total_slots: 0 }) }); setNewLotName(""); setNewLocation(""); await reload(); }, "Đã tạo bãi xe.");
  const updateLot = (data: Record<string, unknown>, message: string) => selectedLot && run(async () => { await apiRequest(`/admin/parking-lots/${selectedLot.id}`, token, { method: "PATCH", body: JSON.stringify(data) }); await reload(); }, message);
  const deleteLot = () => selectedLot && run(async () => { if (!window.confirm(`Xóa bãi ${selectedLot.name}?`)) return; await apiRequest(`/admin/parking-lots/${selectedLot.id}`, token, { method: "DELETE" }); setSelectedLotId(null); await reload(); }, "Đã xóa bãi chưa có lịch sử booking.");
  const createSlot = () => run(async () => { if (!selectedLotId) throw new Error("Hãy chọn bãi xe."); await apiRequest(`/admin/parking-lots/${selectedLotId}/slots`, token, { method: "POST", body: JSON.stringify({ slot_number: slotNumber, slot_type: "CAR", monitored: false }) }); setSlotNumber(""); await reload(); }, "Đã tạo vị trí đỗ.");
  const saveStorage = () => run(async () => { await apiRequest("/admin/integrations/aws/storage", token, { method: "PUT", body: JSON.stringify({ storage_provider: storageProvider, aws_region: awsRegion, s3_bucket: s3Bucket || null }) }); setChecks({}); await reload(); }, storageProvider === "s3" ? "Đã bật lưu ảnh trên Amazon S3." : "Đã chuyển sang lưu ảnh local.");
  const saveServices = () => run(async () => { if (cognitoEnabled && !window.confirm("Bật Cognito sẽ kết thúc phiên đăng nhập local hiện tại. Bạn đã kiểm tra Cognito và có tài khoản Admin trong Cognito chưa?")) return; await apiRequest("/admin/integrations/aws/services", token, { method: "PUT", body: JSON.stringify({ cognito_enabled: cognitoEnabled, cognito_user_pool_id: cognitoPoolId || null, cognito_app_client_id: cognitoClientId || null, ai_function_name: aiFunctionName || null, database_secret_arn: databaseSecretArn || null, database_host: databaseHost || null, database_proxy_host: databaseProxyHost || null, database_name: databaseName, database_port: Number(databasePort) }) }); setChecks({}); if (!cognitoEnabled) await reload(); }, cognitoEnabled ? "Đã lưu và bật Cognito. Hãy đăng nhập lại bằng tài khoản Cognito." : "Đã lưu cấu hình các dịch vụ AWS.");
  const services = [
    ["s3", "Amazon S3", awsStatus?.s3_configured],
    ["cognito", "Amazon Cognito", awsStatus?.cognito_configured],
    ["rds_secret", "RDS Secret", awsStatus?.rds_secret_configured],
    ["rds_database", "RDS PostgreSQL", awsStatus?.rds_database_configured],
    ["ai", "AI camera vị trí/Rekognition", awsStatus?.ai_function_configured],
  ] as const;

  return <section className="workspace-grid">
    <Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Lưu trữ ảnh</Text>} description="Thay đổi ở đây được lưu trong PostgreSQL và áp dụng cho lần upload tiếp theo, không cần sửa code hoặc đăng nhập server." /><div className="form-grid"><Field label="Nơi lưu ảnh"><select value={storageProvider} onChange={(event) => setStorageProvider(event.target.value)}><option value="local">Local server</option><option value="s3">Amazon S3</option></select></Field><Field label="AWS Region"><Input value={awsRegion} onChange={(_, data) => setAwsRegion(data.value)} placeholder="ap-southeast-1" /></Field><Field label="S3 Bucket" required={storageProvider === "s3"}><Input value={s3Bucket} onChange={(_, data) => setS3Bucket(data.value)} disabled={storageProvider !== "s3"} placeholder="smart-parking-images" /></Field></div><div className="button-row"><Button appearance="primary" onClick={() => void saveStorage()} disabled={!awsRegion || (storageProvider === "s3" && !s3Bucket)}>Lưu cấu hình lưu trữ</Button></div><MessageBar intent="info"><MessageBarBody>Access Key/Secret Key không lưu trong PostgreSQL. Local dùng AWS CLI profile; khi deploy dùng IAM Role. Trang này chỉ hiển thị trạng thái credential và không trả secret về trình duyệt.</MessageBarBody></MessageBar></Card>
    <Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Cognito và AI Lambda</Text>} description="Lưu các định danh dịch vụ không bí mật. Cấu hình Cognito khi đang tắt, kiểm tra kết nối, tạo Admin Cognito rồi mới bật." /><div className="form-grid"><Field label="Xác thực"><select value={cognitoEnabled ? "cognito" : "local"} onChange={(event) => setCognitoEnabled(event.target.value === "cognito")}><option value="local">Tài khoản local</option><option value="cognito">Amazon Cognito</option></select></Field><Field label="Cognito User Pool ID"><Input value={cognitoPoolId} onChange={(_, data) => setCognitoPoolId(data.value)} placeholder="ap-southeast-1_xxxxx" /></Field><Field label="Cognito App Client ID"><Input value={cognitoClientId} onChange={(_, data) => setCognitoClientId(data.value)} /></Field><Field label="AI Lambda Function Name"><Input value={aiFunctionName} onChange={(_, data) => setAiFunctionName(data.value)} placeholder="SmartParking-SlotOccupancy" /></Field></div></Card>
    <Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Tham chiếu RDS</Text>} description="Dùng để kiểm tra RDS/Secrets Manager và chuẩn bị deploy. Không chuyển database của phiên backend đang chạy." /><div className="form-grid"><Field label="Database Secret ARN"><Input value={databaseSecretArn} onChange={(_, data) => setDatabaseSecretArn(data.value)} /></Field><Field label="RDS Host"><Input value={databaseHost} onChange={(_, data) => setDatabaseHost(data.value)} /></Field><Field label="RDS Proxy Host"><Input value={databaseProxyHost} onChange={(_, data) => setDatabaseProxyHost(data.value)} /></Field><Field label="Database name"><Input value={databaseName} onChange={(_, data) => setDatabaseName(data.value)} /></Field><Field label="Database port"><Input type="number" value={databasePort} onChange={(_, data) => setDatabasePort(data.value)} /></Field></div><Button appearance="primary" onClick={() => void saveServices()} disabled={!databaseName || Number(databasePort) < 1 || (cognitoEnabled && (!cognitoPoolId || !cognitoClientId))}>Lưu cấu hình dịch vụ</Button></Card>
    {awsStatus && <Card className="wide-card"><CardHeader header={<Text weight="semibold" size={500}>Kiểm tra kết nối AWS thật</Text>} description={`Region ${awsStatus.region} • Storage ${awsStatus.storage_provider}`} /><div className="integration-grid">{services.map(([key, label, configured]) => { const result = checks[key]; return <div className="integration-item" key={key}><Text weight="semibold">{label}</Text><Badge color={result ? (result.connected ? "success" : "danger") : configured ? "informative" : "warning"}>{result ? result.connected ? `Đã kết nối • ${result.latency_ms} ms` : "Kết nối lỗi" : configured ? "Đã cấu hình" : "Chưa cấu hình"}</Badge><Text size={200}>{result?.message}</Text><Button size="small" disabled={!configured || checking === key} onClick={() => void check(key)}>{checking === key ? "Đang kiểm tra" : "Kiểm tra"}</Button></div>; })}</div><MessageBar intent="info"><MessageBarBody>{awsStatus.credential_storage}. Access Key và Secret Key không được lưu trong ứng dụng.</MessageBarBody></MessageBar></Card>}
    <Card><CardHeader header={<Text weight="semibold">Tạo bãi xe</Text>} /><Field label="Tên bãi"><Input value={newLotName} onChange={(_, data) => setNewLotName(data.value)} /></Field><Field label="Địa chỉ"><Input value={newLocation} onChange={(_, data) => setNewLocation(data.value)} /></Field><Button appearance="primary" onClick={() => void createLot()} disabled={!newLotName || !newLocation}>Tạo bãi</Button></Card>
    <Card><CardHeader header={<Text weight="semibold">Sửa hoặc xóa bãi xe</Text>} /><Field label="Chọn bãi"><select value={selectedLotId ?? ""} onChange={(event) => setSelectedLotId(Number(event.target.value))}>{lots.map((lot) => <option key={lot.id} value={lot.id}>{lot.name}</option>)}</select></Field><Field label="Tên bãi"><Input value={editName} onChange={(_, data) => setEditName(data.value)} /></Field><Field label="Địa chỉ"><Input value={editLocation} onChange={(_, data) => setEditLocation(data.value)} /></Field><div className="button-row"><Button appearance="primary" disabled={!selectedLot || !editName || !editLocation} onClick={() => void updateLot({ name: editName, location: editLocation }, "Đã cập nhật bãi xe.")}>Lưu thay đổi</Button><Button disabled={!selectedLot} onClick={() => void updateLot({ status: selectedLot?.status === "ACTIVE" ? "INACTIVE" : "ACTIVE" }, "Đã cập nhật trạng thái bãi.")}>{selectedLot?.status === "ACTIVE" ? "Tạm ngừng bãi" : "Mở lại bãi"}</Button><Button disabled={!selectedLot} onClick={() => void deleteLot()}>Xóa bãi</Button></div></Card>
    <Card><CardHeader header={<Text weight="semibold">Tạo vị trí đỗ</Text>} /><Field label="Bãi xe"><select value={selectedLotId ?? ""} onChange={(event) => setSelectedLotId(Number(event.target.value))}>{lots.map((lot) => <option key={lot.id} value={lot.id}>{lot.name}</option>)}</select></Field><Field label="Mã vị trí"><Input value={slotNumber} onChange={(_, data) => setSlotNumber(data.value.toUpperCase())} placeholder="D1" /></Field><Button appearance="primary" onClick={() => void createSlot()} disabled={!selectedLotId || !slotNumber}>Tạo vị trí</Button></Card>
    <Card className="wide-card"><Text>Hiện có {lots.length} bãi xe và {slots.length} vị trí đỗ. Bãi/ô có lịch sử booking không được xóa vật lý; hãy chuyển sang tạm ngừng để bảo toàn dữ liệu.</Text></Card>
  </section>;
}

function Metric({ label, value, tone }: { label: string; value: string | number; tone?: "danger" | "warning" }) { return <div className={`metric ${tone ?? ""}`}><Text>{label}</Text><Text size={600} weight="semibold">{value}</Text></div>; }
function Empty({ title, description }: { title: string; description: string }) { return <Card className="empty-state"><Text size={500} weight="semibold">{title}</Text><Text>{description}</Text></Card>; }
