"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Field, Input, MessageBar, MessageBarBody, Spinner, Text, Toast, ToastBody, Toaster, ToastTitle, useId, useToastController } from "@fluentui/react-components";
import {
  ArrowLeftRegular,
  ArrowRightRegular,
  CameraRegular,
  EyeOffRegular,
  EyeRegular,
  KeyRegular,
  LockClosedRegular,
  MailRegular,
  QrCodeRegular,
  ShieldCheckmarkRegular,
  VehicleCarParkingRegular,
} from "@fluentui/react-icons";

const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const cognitoLoginUrl = process.env.NEXT_PUBLIC_COGNITO_LOGIN_URL;
type AuthMode = "login" | "register" | "confirm" | "forgot" | "reset";

export default function HomePage() {
  const router = useRouter();
  const toasterId = useId("auth-toaster");
  const { dispatchToast } = useToastController(toasterId);
  const [mode, setMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [code, setCode] = useState("");
  const [message, setMessage] = useState("");
  const [intent, setIntent] = useState<"error" | "success" | "info">("info");
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const notifyError = (message: string, title = "Không thể hoàn tất yêu cầu") => {
    dispatchToast(<Toast><ToastTitle>{title}</ToastTitle><ToastBody>{message}</ToastBody></Toast>, { intent: "error", timeout: 7000 });
  };

  useEffect(() => {
    const token = sessionStorage.getItem("smart-parking-token");
    const role = sessionStorage.getItem("smart-parking-role");
    if (token && role) router.replace(role === "ADMIN" ? "/admin" : "/user");
  }, [router]);

  const call = async (path: string, body: Record<string, string>) => {
    const response = await fetch(`${apiBase}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(result.detail) ? result.detail.map((item: { msg?: string }) => item.msg ?? "Dữ liệu không hợp lệ").join("; ") : result.detail;
      throw new Error(typeof detail === "string" ? detail : "Không thể hoàn tất yêu cầu.");
    }
    return result;
  };

  const submit = async () => {
    if (mode === "register" && password !== confirmPassword) { const error = "Mật khẩu xác nhận chưa khớp."; setIntent("error"); setMessage(error); notifyError(error, "Thông tin chưa hợp lệ"); return; }
    setLoading(true); setMessage("");
    try {
      if (mode === "login") {
        const result = await call("/auth/login", { email, password });
        sessionStorage.setItem("smart-parking-token", result.access_token);
        sessionStorage.setItem("smart-parking-role", result.role);
        if (result.refresh_token) sessionStorage.setItem("smart-parking-refresh-token", result.refresh_token);
        else sessionStorage.removeItem("smart-parking-refresh-token");
        router.replace(result.role === "ADMIN" ? "/admin" : "/user");
      } else if (mode === "register") {
        const result = await call("/auth/register", { email, password });
        if (result.confirmation_required) { setMode("confirm"); setIntent("info"); setMessage("Mã xác minh đã được gửi tới email của bạn."); }
        else { setMode("login"); setIntent("success"); setMessage("Đăng ký thành công. Bạn có thể đăng nhập ngay."); }
      } else if (mode === "confirm") {
        await call("/auth/confirm", { email, code });
        setMode("login"); setIntent("success"); setMessage("Email đã được xác minh. Hãy đăng nhập.");
      } else if (mode === "forgot") {
        await call("/auth/forgot-password", { email });
        setMode("reset"); setIntent("info"); setMessage("Mã đặt lại mật khẩu đã được gửi tới email.");
      } else {
        await call("/auth/confirm-forgot-password", { email, code, new_password: password });
        setMode("login"); setIntent("success"); setMessage("Mật khẩu đã được thay đổi.");
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Không thể hoàn tất yêu cầu.";
      const readableMessage = ["Failed to fetch", "NetworkError when attempting to fetch resource."].includes(message) ? `Không thể kết nối Backend API tại ${apiBase}. Hãy kiểm tra backend đã chạy.` : message;
      setIntent("error"); setMessage(readableMessage); notifyError(readableMessage, mode === "login" ? "Đăng nhập thất bại" : "Không thể xử lý tài khoản");
    } finally { setLoading(false); }
  };

  const titles: Record<AuthMode, string> = { login: "Đăng nhập", register: "Tạo tài khoản User", confirm: "Xác minh email", forgot: "Quên mật khẩu", reset: "Đặt lại mật khẩu" };
  const submitLabels: Record<AuthMode, string> = { login: "Đăng nhập", register: "Đăng ký", confirm: "Xác minh", forgot: "Gửi mã", reset: "Đổi mật khẩu" };
  const descriptions: Record<AuthMode, string> = {
    login: "Truy cập không gian dành riêng cho vai trò của bạn.",
    register: "Tạo tài khoản User để đặt chỗ và quản lý phiên gửi xe.",
    confirm: "Nhập mã 6 số đã được gửi tới email của bạn.",
    forgot: "Nhập email để nhận mã đặt lại mật khẩu.",
    reset: "Tạo mật khẩu mới để tiếp tục sử dụng hệ thống.",
  };
  const kickers: Record<AuthMode, string> = {
    login: "Chào mừng trở lại",
    register: "Bắt đầu sử dụng",
    confirm: "Bảo vệ tài khoản",
    forgot: "Khôi phục truy cập",
    reset: "Khôi phục truy cập",
  };
  const needsPassword = ["login", "register", "reset"].includes(mode);
  const needsCode = ["confirm", "reset"].includes(mode);
  const disabled = !email || (needsPassword && password.length < 8) || (needsCode && !code) || (mode === "register" && !confirmPassword);

  const returnToLogin = () => {
    setMode("login");
    setMessage("");
    setCode("");
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
  };

  return <main className="auth-shell">
    <Toaster toasterId={toasterId} position="top-end" pauseOnHover pauseOnWindowBlur />
    <section className="auth-visual" aria-label="Giới thiệu hệ thống Smart Parking">
      <div
        className="auth-visual-image"
        role="img"
        aria-label="Bãi đỗ xe thông minh hiện đại vào buổi tối"
      />

      <div className="auth-brand">
        <span className="auth-brand-mark"><VehicleCarParkingRegular aria-hidden /></span>
        <span className="auth-brand-copy"><strong>Smart Parking</strong><small>AWS Workshop</small></span>
      </div>

      <div className="auth-hero">
        <Text as="p" className="auth-eyebrow">Hệ thống bãi xe thông minh</Text>
        <h1>Đặt chỗ thông minh. Vận hành an toàn.</h1>
        <p>Một luồng xuyên suốt từ QR đặt chỗ, kiểm soát cổng đến giám sát vị trí đỗ.</p>
      </div>

      <div className="auth-capabilities" aria-label="Tính năng chính">
        <div><QrCodeRegular aria-hidden /><span>Đặt chỗ QR</span></div>
        <div><CameraRegular aria-hidden /><span>Kiểm soát cổng</span></div>
        <div><ShieldCheckmarkRegular aria-hidden /><span>Vận hành an toàn</span></div>
      </div>
    </section>

    <section className="auth-panel">
      <div className="auth-form-wrap">
        {mode !== "login" && <Button className="auth-back" appearance="subtle" icon={<ArrowLeftRegular />} onClick={returnToLogin}>Đăng nhập</Button>}

        <header className="auth-form-header">
          <div className="auth-form-icon" aria-hidden>
            {mode === "confirm" ? <KeyRegular /> : mode === "login" ? <LockClosedRegular /> : <ShieldCheckmarkRegular />}
          </div>
          <Text as="p" className="auth-form-kicker">{kickers[mode]}</Text>
          <h2>{titles[mode]}</h2>
          <p>{descriptions[mode]}</p>
        </header>

        <form className="auth-form" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
          <Field label="Email" required>
            <Input className="auth-input" value={email} onChange={(_, data) => setEmail(data.value)} type="email" autoComplete="email" contentBefore={<MailRegular />} />
          </Field>

          {needsCode && <Field label="Mã xác minh" hint="Mã gồm 6 chữ số trong email từ AWS Cognito" required>
            <Input className="auth-input auth-code-input" value={code} onChange={(_, data) => setCode(data.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" contentBefore={<KeyRegular />} />
          </Field>}

          {needsPassword && <Field label={mode === "reset" ? "Mật khẩu mới" : "Mật khẩu"} hint={mode !== "login" ? "Tối thiểu 8 ký tự" : undefined} required>
            <Input
              className="auth-input"
              value={password}
              onChange={(_, data) => setPassword(data.value)}
              type={showPassword ? "text" : "password"}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              contentBefore={<LockClosedRegular />}
              contentAfter={<Button type="button" appearance="transparent" size="small" icon={showPassword ? <EyeOffRegular /> : <EyeRegular />} aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"} onClick={() => setShowPassword((visible) => !visible)} />}
            />
          </Field>}

          {mode === "register" && <Field label="Xác nhận mật khẩu" required>
            <Input className="auth-input" value={confirmPassword} onChange={(_, data) => setConfirmPassword(data.value)} type={showPassword ? "text" : "password"} autoComplete="new-password" contentBefore={<ShieldCheckmarkRegular />} />
          </Field>}

          {message && <MessageBar className="auth-message" intent={intent}><MessageBarBody>{message}</MessageBarBody></MessageBar>}

          <Button className="auth-submit" type="submit" appearance="primary" size="large" icon={loading ? <Spinner size="tiny" /> : <ArrowRightRegular />} iconPosition="after" disabled={loading || disabled}>
            {loading ? "Đang xử lý" : submitLabels[mode]}
          </Button>
        </form>

        {mode === "login" && cognitoLoginUrl && <Button className="auth-hosted-login" as="a" href={cognitoLoginUrl} size="large">Đăng nhập bằng Cognito Hosted UI</Button>}

        <div className="auth-links">
          {mode === "login" ? <>
            <span>Chưa có tài khoản? <Button appearance="transparent" onClick={() => { setMode("register"); setMessage(""); }}>Đăng ký ngay</Button></span>
            <Button appearance="transparent" onClick={() => { setMode("forgot"); setMessage(""); }}>Quên mật khẩu?</Button>
          </> : <Text>Thông tin xác thực được bảo vệ bởi Amazon Cognito.</Text>}
        </div>

        <div className="auth-security"><ShieldCheckmarkRegular aria-hidden /><span>Xác thực an toàn bằng AWS Cognito</span></div>
      </div>
    </section>
  </main>;
}
