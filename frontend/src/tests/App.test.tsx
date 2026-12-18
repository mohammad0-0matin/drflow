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

describe("DrFlow Unified Access RTL Frontend", () => {
  beforeEach(() => {
    localStorage.clear();
    window.history.pushState({}, "", "/");
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("navigates directly from HomePage booking CTA to /book without login and supports dark mode", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Network error"));

    render(<App />);

    expect(
      await screen.findByText(/مدیریت یکپارچه نوبت‌ها، یادآورهای هوشمند/i)
    ).toBeInTheDocument();

    const bookBtn = screen.getByRole("button", { name: /رزرو نوبت \(مشتریان\)/i });
    expect(
      screen.getByRole("button", { name: /پنل کلینیک‌ها \/ ثبت کلینیک/i })
    ).toBeInTheDocument();

    // Toggle dark mode
    fireEvent.click(screen.getByLabelText("تغییر تم روشن یا تاریک"));
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    // Clicking booking button navigates directly to /book as guest
    fireEvent.click(bookBtn);
    expect(
      await screen.findByText(/رزرو آنلاین نوبت خدمات کلینیکی/i)
    ).toBeInTheDocument();
  });

  it("supports guest booking on /book with inline OTP verification and FakePaymentModal", async () => {
    window.history.pushState({}, "", "/book");

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = String(input);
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
        if (url.endsWith("/api/auth/otp/request/")) {
          return new Response(
            JSON.stringify({
              detail: "کد تایید ارسال شد.",
              phone: "09125556677",
              expires_in_seconds: 300,
              debug_otp: "654321",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/auth/otp/verify/")) {
          return new Response(
            JSON.stringify({
              access_token: "jwt-guest-verified",
              token_type: "bearer",
              created: true,
              user: {
                id: "usr-guest",
                phone: "09125556677",
                full_name: "زهرا حسینی",
                is_platform_admin: false,
                tenant_id: null,
                tenant_name: "",
                has_password: false,
                is_active: true,
                created_at: "2026-12-16T00:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/auth/me/")) {
          return new Response(
            JSON.stringify({
              user: {
                id: "usr-guest",
                phone: "09125556677",
                full_name: "زهرا حسینی",
                is_platform_admin: false,
                tenant_id: null,
                tenant_name: "",
                has_password: false,
                is_active: true,
                created_at: "2026-12-16T00:00:00Z",
              },
              is_platform_admin: false,
              tenant_id: null,
              subscription: null,
            }),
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

    fireEvent.change(screen.getByPlaceholderText("نام کامل"), {
      target: { value: "زهرا حسینی" },
    });
    fireEvent.change(screen.getByPlaceholderText("09123456789"), {
      target: { value: "09125556677" },
    });

    // Submitting as guest opens inline OTP modal
    fireEvent.click(
      screen.getByRole("button", { name: /پرداخت پیش‌پرداخت و ثبت نوبت/i })
    );
    expect(
      await screen.findByText(/تایید شماره موبایل و تکمیل رزرو/i)
    ).toBeInTheDocument();
    expect(await screen.findByText("654321")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("123456"), {
      target: { value: "654321" },
    });
    fireEvent.click(screen.getByRole("button", { name: /تایید و ثبت نوبت/i }));

    // Opens FakePaymentModal immediately after OTP verify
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
    expect(localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBe("jwt-guest-verified");
  });

  it("blocks non-admin from /admin, lets user without tenant create a clinic in /panel, and saves new JWT", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "jwt-initial-user");
    window.history.pushState({}, "", "/admin");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();

      if (url.endsWith("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "usr-1",
              phone: "09121002030",
              full_name: "دکتر فرهادی",
              is_platform_admin: false,
              tenant_id: null,
              tenant_name: "",
              has_password: true,
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
            is_platform_admin: false,
            tenant_id: null,
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/tenants/") && method === "POST") {
        return new Response(
          JSON.stringify({
            ...DEMO_TENANTS[0],
            name: "کلینیک لبخند نو",
            slug: "new-smile",
            access_token: "jwt-with-clinic-token",
            token_type: "bearer",
            user: {
              id: "usr-1",
              phone: "09121002030",
              full_name: "دکتر فرهادی",
              is_platform_admin: false,
              tenant_id: DEMO_TENANT_A_ID,
              tenant_name: "کلینیک لبخند نو",
              has_password: true,
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
          }),
          { status: 201, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/tenants/my/")) {
        return new Response(
          JSON.stringify({ ...DEMO_TENANTS[0], name: "کلینیک لبخند نو" }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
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

    // Non-admin blocked from /admin
    expect(await screen.findByText(/عدم دسترسی مجاز \(۴۰۳\)/i)).toBeInTheDocument();

    // Go to /panel -> sees clinic onboarding form
    fireEvent.click(screen.getByRole("button", { name: /ثبت کلینیک/i }));
    expect(
      await screen.findByRole("heading", { name: "ثبت کلینیک جدید" })
    ).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/مثلاً کلینیک تخصصی مهر/i), {
      target: { value: "کلینیک لبخند نو" },
    });
    fireEvent.change(screen.getByPlaceholderText(/mehr-clinic/i), {
      target: { value: "new-smile" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /ثبت و ورود به پنل کلینیک/i })
    );

    // Enters clinic dashboard and persists new JWT
    expect(
      await screen.findByText(/پنل مدیریت کسب‌وکار:/i)
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)).toBe(
        "jwt-with-clinic-token"
      );
    });

    // Platform health & gateway logs remain absent
    expect(screen.queryByText(/سلامت میکروسرویس‌ها/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/لاگ‌های سیستم و Gateway/i)).not.toBeInTheDocument();
  });

  it("renders Platform Admin panel with services health when is_platform_admin is true", async () => {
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
              full_name: "مدیر کل DrFlow",
              is_platform_admin: true,
              tenant_id: null,
              tenant_name: "",
              has_password: true,
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
            },
            is_platform_admin: true,
            tenant_id: null,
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
      await screen.findByText(/وضعیت سلامت سرویس‌های سامانه/i)
    ).toBeInTheDocument();
    expect(await screen.findByText("tenant-subscription-service")).toBeInTheDocument();
    expect(screen.getByText("retention-engine-service")).toBeInTheDocument();
    expect(screen.getByText("notification-service")).toBeInTheDocument();
  });

  it("keeps public token follow-up confirmation and unsubscribe portals accessible without login", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Offline"));
    window.history.pushState({}, "", "/followup/ARIA9042K");

    render(<App />);

    expect(
      await screen.findByText(/پورتال عمومی تایید یادآور و رزرو بازگشت/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/کد پیگیری یادآور/i)).toBeInTheDocument();
    expect(screen.queryByText(/token_code/i)).not.toBeInTheDocument();
    expect(await screen.findByText("سارا محمدی")).toBeInTheDocument();

    fireEvent.click(screen.getByText("تایید و ثبت درخواست بازگشت"));
    expect(
      await screen.findByText(/درخواست بازگشت شما در حالت دمو با موفقیت ثبت/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "لغو دریافت پیامک" }));
    expect(
      await screen.findByText(/لغو دریافت پیامک‌های یادآور/i)
    ).toBeInTheDocument();
    const unsubInput = screen.getByPlaceholderText(/کد اختصاصی لغو پیامک/i);
    expect(unsubInput).toHaveValue("");
    expect(screen.queryByText(/Opt-Out/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/لغو اشتراک/i)).not.toBeInTheDocument();

    fireEvent.change(unsubInput, { target: { value: "UNSUBARIA1042" } });
    fireEvent.click(
      screen.getByRole("button", { name: "توقف ارسال پیامک" })
    );
    expect(
      await screen.findByText(/درخواست توقف ارسال پیامک‌های یادآور برای شما ثبت شد/i)
    ).toBeInTheDocument();
  });

  it("shows empty clinic onboarding (and never auto-selects demo clinic) for a newly registered user", async () => {
    localStorage.setItem("drflow_access_token", "live-jwt-new-user");
    window.history.pushState({}, "", "/panel");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "user-new",
              phone: "09128889900",
              full_name: "کاربر جدید",
              is_platform_admin: false,
              tenant_id: null,
              tenant_ids: [],
              tenant_name: "",
              has_password: false,
              is_active: true,
              created_at: "2026-12-16T00:00:00Z",
            },
            is_platform_admin: false,
            tenant_id: null,
            tenant_ids: [],
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/tenants/my/")) {
        return new Response(
          JSON.stringify({ count: 0, results: [], active_tenant_id: null }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/plans/")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    render(<App />);

    expect(
      await screen.findByText(/ثبت کلینیک جدید/i)
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/کلینیک لبخند پارسیان/i)
    ).not.toBeInTheDocument();
  });

  it("opens My Profile modal from AppShell header and updates name and password", async () => {
    localStorage.setItem("drflow_access_token", "live-jwt-profile");
    window.history.pushState({}, "", "/");

    let patchCalled = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method || "GET").toUpperCase();
      if (url.includes("/api/auth/me/") && method === "PATCH") {
        patchCalled = true;
        return new Response(
          JSON.stringify({
            user: {
              id: "user-p",
              phone: "09124445566",
              full_name: "مریم کریمی",
              is_platform_admin: false,
              tenant_id: null,
              tenant_ids: [],
              tenant_name: "",
              has_password: true,
              is_active: true,
              created_at: "2026-12-16T00:00:00Z",
            },
            is_platform_admin: false,
            tenant_id: null,
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "user-p",
              phone: "09124445566",
              full_name: "مریم",
              is_platform_admin: false,
              tenant_id: null,
              tenant_ids: [],
              tenant_name: "",
              has_password: false,
              is_active: true,
              created_at: "2026-12-16T00:00:00Z",
            },
            is_platform_admin: false,
            tenant_id: null,
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({ count: 0, results: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    render(<App />);

    const profileBtn = await screen.findByRole("button", { name: /پروفایل من/i });
    fireEvent.click(profileBtn);

    expect(
      await screen.findByText(/تعیین \/ تغییر رمز عبور/i)
    ).toBeInTheDocument();
    expect(screen.getByDisplayValue("09124445566")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("نام و نام خانوادگی"), {
      target: { value: "مریم کریمی" },
    });
    fireEvent.change(screen.getByPlaceholderText("رمز عبور جدید (حداقل ۶ کاراکتر)"), {
      target: { value: "Secret1234" },
    });
    fireEvent.change(screen.getByPlaceholderText("تکرار رمز عبور جدید"), {
      target: { value: "Secret1234" },
    });
    fireEvent.click(screen.getByRole("button", { name: "ذخیره تغییرات پروفایل" }));

    expect(
      await screen.findByText(/اطلاعات پروفایل با موفقیت ذخیره شد/i)
    ).toBeInTheDocument();
    expect(patchCalled).toBe(true);
  });

  it("loads public clinics on /unsubscribe by contact even when logged-in user owns zero clinics", async () => {
    localStorage.setItem("drflow_access_token", "live-jwt-patient");
    window.history.pushState({}, "", "/unsubscribe");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "user-patient",
              phone: "09123334455",
              full_name: "سارا محمدی",
              is_platform_admin: false,
              tenant_id: null,
              tenant_ids: [],
              tenant_name: "",
              has_password: true,
              is_active: true,
              created_at: "2026-12-16T00:00:00Z",
            },
            is_platform_admin: false,
            tenant_id: null,
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/tenants/my/")) {
        return new Response(
          JSON.stringify({ count: 0, results: [], active_tenant_id: null }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/public/tenants/")) {
        return new Response(
          JSON.stringify({
            count: 2,
            results: [
              {
                tenant_id: DEMO_TENANT_A_ID,
                tenant_name: "کلینیک لبخند پارسیان",
                slug: "parsian",
                business_category: "dental",
                requires_prepayment: true,
                prepayment_amount: "150000.00",
                subscription_status: "active",
              },
              {
                tenant_id: "22222222-2222-4222-8222-222222222222",
                tenant_name: "کلینیک پوست بهار",
                slug: "bahar",
                business_category: "beauty",
                requires_prepayment: false,
                prepayment_amount: "0",
                subscription_status: "active",
              },
            ],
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

    fireEvent.click(
      await screen.findByRole("button", { name: "با شماره تماس و کلینیک" })
    );

    expect(
      await screen.findByRole("option", { name: "کلینیک لبخند پارسیان" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("option", { name: "کلینیک پوست بهار" })
    ).toBeInTheDocument();
  });

  it("prefills token input on /unsubscribe when ?token= query param is provided", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Offline"));
    window.history.pushState({}, "", "/unsubscribe?token=UNSUBTEST99");

    render(<App />);

    const unsubInput = await screen.findByPlaceholderText(/کد اختصاصی لغو پیامک/i);
    expect(unsubInput).toHaveValue("UNSUBTEST99");
  });

  it("shows interactive driver.js product tour automatically for a new user, allows closing, and can be reopened", async () => {
    localStorage.setItem("drflow_access_token", "guide-test-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me/")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "user-guide-1",
              phone: "09123334455",
              full_name: "کاربر جدید",
              is_platform_admin: false,
              tenant_id: null,
              tenant_name: "",
              has_password: false,
              is_active: true,
              created_at: new Date().toISOString(),
            },
            subscription: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/tenants/my/")) {
        return new Response(JSON.stringify({ count: 0, results: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    window.history.pushState({}, "", "/");
    render(<App />);

    // Auto-starts driver.js tour for new user
    expect(
      await screen.findByText(/پنل مدیریت کلینیک/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "بعدی" })).toBeInTheDocument();
    expect(screen.getByText("1 از 5")).toBeInTheDocument();

    // Close/skip anytime via driver close button
    const closeBtn = document.querySelector(
      ".driver-popover-close-btn"
    ) as HTMLButtonElement | null;
    expect(closeBtn).not.toBeNull();
    fireEvent.click(closeBtn!);

    expect(localStorage.getItem("drflow_guide_dismissed_user-guide-1")).toBe(
      "true"
    );
    expect(document.querySelector(".driver-popover")).toBeNull();

    // Can reopen anytime from header "تور راهنما" button
    fireEvent.click(screen.getByRole("button", { name: /تور راهنما/i }));
    expect(
      await screen.findByText(/پنل مدیریت کلینیک/i)
    ).toBeInTheDocument();
  });
});
