import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { AUTH_TOKEN_STORAGE_KEY } from "../lib/api";
import {
  DEMO_PLANS,
  DEMO_PUBLIC_TENANTS,
  DEMO_SERVICES,
  DEMO_TENANTS,
  DEMO_TENANT_A_ID,
} from "../lib/demoData";

describe("DrFlow 3-Tier RTL SaaS Frontend", () => {
  beforeEach(() => {
    localStorage.clear();
    window.history.pushState({}, "", "/");
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Persian RTL HomePage with two distinct CTAs and falls back gracefully to Demo mode offline", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Network error"));

    render(<App />);

    expect(
      await screen.findByText(/مدیریت یکپارچه نوبت‌ها، یادآورهای هوشمند/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /رزرو نوبت \(مشتریان\)/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: /پنل کسب‌وکارها \(دریافت اشتراک و مدیریت\)/i,
      })
    ).toBeInTheDocument();
    expect(await screen.findByText(/حالت دمو \(آفلاین\)/i)).toBeInTheDocument();

    // Toggle dark mode
    const themeBtn = screen.getByLabelText("تغییر تم روشن یا تاریک");
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });

  it("supports dual OTP auth with debug_otp box, stores JWT, and sends Bearer + Correlation headers", async () => {
    window.history.pushState({}, "", "/login");

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = String(input);
        if (url.endsWith("/api/public/tenants/")) {
          return new Response(
            JSON.stringify({ count: 2, results: DEMO_PUBLIC_TENANTS }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/auth/otp/request/")) {
          return new Response(
            JSON.stringify({
              detail: "کد تایید ۶ رقمی ارسال شد (اعتبار ۵ دقیقه).",
              phone: "09123334455",
              expires_in_seconds: 300,
              debug_otp: "654321",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/auth/otp/verify/")) {
          return new Response(
            JSON.stringify({
              access_token: "jwt-customer-token",
              token_type: "bearer",
              created: true,
              user: {
                id: "usr-1",
                phone: "09123334455",
                full_name: "سارا محمدی",
                role: "customer",
                tenant_id: null,
                tenant_name: "",
                has_password: false,
                is_active: true,
                created_at: "2026-12-15T10:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/auth/me/")) {
          return new Response(
            JSON.stringify({
              user: {
                id: "usr-1",
                phone: "09123334455",
                full_name: "سارا محمدی",
                role: "customer",
                tenant_id: null,
                tenant_name: "",
                has_password: false,
                is_active: true,
                created_at: "2026-12-15T10:00:00Z",
              },
              subscription: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/appointments/my/")) {
          return new Response(JSON.stringify({ count: 0, results: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(JSON.stringify({}), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      });

    render(<App />);

    const phoneInput = await screen.findByPlaceholderText("09123456789");
    fireEvent.change(phoneInput, { target: { value: "09123334455" } });
    fireEvent.click(
      screen.getByRole("button", { name: /دریافت کد تایید ۶ رقمی/i })
    );

    // debug_otp box is prominently shown
    expect(await screen.findByText("654321")).toBeInTheDocument();

    const codeInput = screen.getByPlaceholderText("123456");
    fireEvent.change(codeInput, { target: { value: "654321" } });
    fireEvent.click(
      screen.getByRole("button", { name: /تایید کد و ورود به سامانه/i })
    );

    expect(
      await screen.findByRole("heading", { name: "رزروهای من" })
    ).toBeInTheDocument();
    expect(localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBe("jwt-customer-token");

    // Verify Authorization Bearer and X-Correlation-ID sent on /api/appointments/my/
    await waitFor(() => {
      const myCall = fetchMock.mock.calls.find(([u]) =>
        String(u).endsWith("/api/appointments/my/")
      );
      expect(myCall).toBeDefined();
      const headers = myCall![1]?.headers as Record<string, string>;
      expect(headers["Authorization"]).toBe("Bearer jwt-customer-token");
      expect(headers["X-Correlation-ID"]).toBeTruthy();
    });

    // SetPasswordCard is rendered inside customer /my-bookings
    expect(
      screen.getByText(/تعیین رمز عبور برای ورود سریع/i)
    ).toBeInTheDocument();
  });

  it("enforces Route Guards across /admin, /panel, and isolates tenant_owner from platform health/gateway logs", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "jwt-owner-token");
    window.history.pushState({}, "", "/admin");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "usr-owner",
              phone: "09121002030",
              full_name: "دکتر فرهادی",
              role: "tenant_owner",
              tenant_id: DEMO_TENANT_A_ID,
              tenant_name: "کلینیک آریا",
              has_password: true,
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith(`/api/tenant-service/tenants/${DEMO_TENANT_A_ID}/`)) {
        return new Response(JSON.stringify(DEMO_TENANTS[0]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/plans/")) {
        return new Response(JSON.stringify(DEMO_PLANS), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/subscriptions/")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/analytics/roi/")) {
        return new Response(
          JSON.stringify({
            tenant_id: DEMO_TENANT_A_ID,
            total_schedules: 4,
            status_breakdown: {},
            converted_count: 2,
            conversion_rate_percent: 50,
            total_revenue: "2000000",
            total_cost: "100000",
            net_profit: "1900000",
            roi_percent: 1900,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    render(<App />);

    // tenant_owner blocked from /admin
    expect(await screen.findByText(/عدم دسترسی مجاز \(۴۰۳\)/i)).toBeInTheDocument();

    // Navigate to own /panel
    fireEvent.click(screen.getByRole("button", { name: "انتقال به پنل من" }));
    expect(
      await screen.findByText(/پنل مدیریت کسب‌وکار:/i)
    ).toBeInTheDocument();

    // Ensure platform health & gateway logs menus are absent in tenant panel
    expect(screen.queryByText(/سلامت میکروسرویس‌ها/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/لاگ‌های سیستم و Gateway/i)).not.toBeInTheDocument();
  });

  it("renders Platform Admin panel with services health and gateway activity logs only for platform_admin", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "jwt-platform-admin");
    window.history.pushState({}, "", "/admin/health");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "usr-admin",
              phone: "09120000000",
              full_name: "ادمین کل",
              role: "platform_admin",
              tenant_id: null,
              tenant_name: "",
              has_password: true,
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/tenants/")) {
        return new Response(JSON.stringify(DEMO_TENANTS), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/plans/")) {
        return new Response(JSON.stringify(DEMO_PLANS), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/api/gateway/services-health/")) {
        return new Response(
          JSON.stringify({
            gateway: "ok",
            status: "ok",
            correlation_id: "cid-1",
            services: {
              "tenant-subscription-service": { status: "ok", http_status: 200 },
              "retention-engine-service": { status: "ok", http_status: 200 },
              "notification-service": { status: "ok", http_status: 200 },
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    render(<App />);

    expect(
      await screen.findByText(/وضعیت سلامت میکروسرویس‌ها و API Gateway/i)
    ).toBeInTheDocument();
    expect(await screen.findByText("tenant-subscription-service")).toBeInTheDocument();
    expect(screen.getByText("retention-engine-service")).toBeInTheDocument();
    expect(screen.getByText("notification-service")).toBeInTheDocument();
  });

  it("completes customer booking with FakePaymentModal prepayment simulation", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "jwt-cust");
    window.history.pushState({}, "", "/book");

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = String(input);
        if (url.endsWith("/api/auth/me/")) {
          return new Response(
            JSON.stringify({
              user: {
                id: "usr-c",
                phone: "09125556677",
                full_name: "زهرا حسینی",
                role: "customer",
                tenant_id: null,
                tenant_name: "",
                has_password: false,
                is_active: true,
                created_at: "2026-12-01T00:00:00Z",
              },
              subscription: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/public/tenants/")) {
          return new Response(
            JSON.stringify({ count: 1, results: [DEMO_PUBLIC_TENANTS[0]] }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes(`/api/public/tenants/${DEMO_TENANT_A_ID}/services/`)) {
          return new Response(
            JSON.stringify({ count: 1, results: [DEMO_SERVICES[0]] }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/payments/simulate/")) {
          return new Response(
            JSON.stringify({
              transaction: {
                id: "tx-1",
                tenant_id: DEMO_TENANT_A_ID,
                transaction_type: "appointment_prepayment",
                subscription: null,
                reference_id: DEMO_SERVICES[0].id,
                amount: "250000",
                status: "success",
                gateway_ref: "SIM-123456",
                metadata_json: {},
                created_at: "2026-12-16T00:00:00Z",
              },
              subscription: null,
            }),
            { status: 201, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/appointments/book/")) {
          return new Response(
            JSON.stringify({
              id: "appt-new",
              tenant_id: DEMO_TENANT_A_ID,
              patient_phone: "09125556677",
              patient_name: "زهرا حسینی",
              service: DEMO_SERVICES[0].id,
              service_title: DEMO_SERVICES[0].title,
              service_price: DEMO_SERVICES[0].price,
              scheduled_at: "2026-12-18T10:00:00Z",
              status: "booked",
              prepayment_paid: true,
              prepayment_amount: "250000",
              payment_ref: "SIM-123456",
              notes: "",
              created_at: "2026-12-16T00:00:00Z",
              updated_at: "2026-12-16T00:00:00Z",
            }),
            { status: 201, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(JSON.stringify({}), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      });

    render(<App />);

    expect(
      await screen.findByText("لیزر درمانی و جوانسازی پوست")
    ).toBeInTheDocument();

    // Prepayment required clinic opens FakePaymentModal
    fireEvent.click(
      screen.getByRole("button", { name: /پرداخت پیش‌پرداخت و ثبت نوبت/i })
    );
    expect(
      await screen.findByText(/پرداخت پیش‌پرداخت رزرو نوبت/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /پرداخت موفق/i }));

    expect(
      await screen.findByText(/نوبت شما با موفقیت ثبت شد!/i)
    ).toBeInTheDocument();

    const bookCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith("/api/appointments/book/")
    );
    expect(bookCall).toBeDefined();
    expect(JSON.parse(String(bookCall![1]?.body))).toMatchObject({
      prepayment_paid: true,
      payment_ref: "SIM-123456",
    });
  });

  it("keeps public token follow-up confirmation and unsubscribe portals accessible without login", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Offline"));
    window.history.pushState({}, "", "/followup/ARIA9042K");

    render(<App />);

    expect(
      await screen.findByText(/پورتال عمومی تایید یادآور و رزرو بازگشت/i)
    ).toBeInTheDocument();
    expect(await screen.findByText("سارا محمدی")).toBeInTheDocument();

    fireEvent.click(screen.getByText("تایید و ثبت درخواست بازگشت"));
    expect(
      await screen.findByText(/درخواست بازگشت شما در حالت دمو با موفقیت ثبت/i)
    ).toBeInTheDocument();

    // Navigate to Unsubscribe via header nav
    fireEvent.click(screen.getByRole("button", { name: "لغو اشتراک" }));
    expect(
      await screen.findByText(/مدیریت ترجیحات ارتباطی و لغو اشتراک/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "لغو اشتراک دریافت پیام" })
    );
    expect(
      await screen.findByText(/لغو اشتراک پیام‌های یادآور در حالت دمو ثبت شد/i)
    ).toBeInTheDocument();
  });
});
