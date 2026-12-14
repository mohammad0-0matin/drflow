import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { DEMO_TENANT_A_ID, DEMO_TENANT_B_ID } from "../lib/demoData";

describe("DrFlow RTL SaaS Frontend", () => {
  beforeEach(() => {
    localStorage.clear();
    window.history.pushState({}, "", "/");
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Persian RTL admin workspace and falls back gracefully to Demo mode when Gateway is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Network error"));

    render(<App />);

    expect(
      await screen.findByText(/نمای کلی و گزارش بازگشت سرمایه/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/حالت دمو \(آفلاین\)/i)).toBeInTheDocument();
    expect(
      screen.getAllByText(/کلینیک تخصصی پوست و زیبایی آریا/i).length
    ).toBeGreaterThan(0);
  });

  it("switches active tenant in Admin Workspace and sends X-Tenant-ID + X-Correlation-ID in live Gateway calls", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/tenants/")) {
        return new Response(
          JSON.stringify([
            {
              id: DEMO_TENANT_A_ID,
              name: "کلینیک الف",
              slug: "clinic-a",
              timezone: "Asia/Tehran",
              locale: "fa-IR",
              is_active: true,
              created_at: "2026-12-01T00:00:00Z",
              updated_at: "2026-12-01T00:00:00Z",
            },
            {
              id: DEMO_TENANT_B_ID,
              name: "کلینیک ب",
              slug: "clinic-b",
              timezone: "Asia/Tehran",
              locale: "fa-IR",
              is_active: true,
              created_at: "2026-12-02T00:00:00Z",
              updated_at: "2026-12-02T00:00:00Z",
            },
          ]),
          {
            status: 200,
            headers: {
              "Content-Type": "application/json",
              "X-Correlation-ID": "11111111-1111-4111-8111-111111111111",
            },
          }
        );
      }
      if (url.endsWith("/api/plans/")) {
        return new Response(JSON.stringify([]), {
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
            total_schedules: 5,
            status_breakdown: { pending: 2, converted: 3 },
            converted_count: 3,
            conversion_rate_percent: 60,
            total_revenue: "3000000.00",
            total_cost: "100000.00",
            net_profit: "2900000.00",
            roi_percent: 2900,
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }
        );
      }
      if (url.endsWith("/api/gateway/services-health/")) {
        return new Response(
          JSON.stringify({
            gateway: "ok",
            status: "ok",
            correlation_id: "11111111-1111-4111-8111-111111111111",
            services: {
              "tenant-subscription-service": { status: "ok", http_status: 200 },
              "retention-engine-service": { status: "ok", http_status: 200 },
              "notification-service": { status: "ok", http_status: 200 },
            },
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }
        );
      }
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    render(<App />);

    expect(await screen.findByText(/متصل به Gateway/i)).toBeInTheDocument();

    const roiCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith("/api/analytics/roi/")
    );
    expect(roiCall).toBeDefined();
    const headers = roiCall![1]?.headers as Record<string, string>;
    expect(headers["X-Tenant-ID"]).toBe(DEMO_TENANT_A_ID);
    expect(headers["X-Correlation-ID"]).toBeTruthy();

    // Switch tenant to Tenant B
    const tenantSelect = screen.getByLabelText("انتخاب سازمان فعال");
    fireEvent.change(tenantSelect, { target: { value: DEMO_TENANT_B_ID } });

    await waitFor(() => {
      const subCallB = fetchMock.mock.calls.find(
        ([u, init]) =>
          String(u).endsWith("/api/subscriptions/") &&
          (init?.headers as Record<string, string>)["X-Tenant-ID"] ===
            DEMO_TENANT_B_ID
      );
      expect(subCallB).toBeDefined();
    });
  });

  it("supports dark mode toggle and separates User/Patient portal for token confirmation and unsubscribe", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Offline"));

    render(<App />);
    await screen.findByText(/نمای کلی و گزارش بازگشت سرمایه/i);

    // Toggle dark mode
    const themeBtn = screen.getByLabelText("تغییر به حالت تاریک");
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    // Switch to User / Patient Experience
    fireEvent.click(screen.getByText("بخش کاربری و مراجعین"));
    expect(
      await screen.findByText(/پورتال عمومی تایید یادآور و رزرو بازگشت/i)
    ).toBeInTheDocument();

    // Lookup demo token ARIA9042K and confirm return
    fireEvent.click(screen.getByText("بررسی کد پیگیری"));
    expect(await screen.findByText("سارا محمدی")).toBeInTheDocument();

    fireEvent.click(screen.getByText("تایید و ثبت درخواست بازگشت"));
    expect(
      await screen.findByText(/درخواست بازگشت شما در حالت دمو با موفقیت ثبت/i)
    ).toBeInTheDocument();

    // Switch to Unsubscribe tab inside User portal
    fireEvent.click(screen.getByText("مدیریت ترجیحات و لغو اشتراک"));
    expect(
      await screen.findByText(/درخواست لغو دریافت پیام/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "لغو اشتراک دریافت پیام" }));
    expect(
      await screen.findByText(/لغو اشتراک پیام‌های یادآور در حالت دمو ثبت شد/i)
    ).toBeInTheDocument();
  });

  it("navigates across Admin tabs including Subscriptions, Retention, Notifications, and Activity Logs", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Offline"));

    render(<App />);
    await screen.findByText(/نمای کلی و گزارش بازگشت سرمایه/i);

    fireEvent.click(screen.getByText("سازمان، کاربران و اشتراک"));
    expect(
      await screen.findByText(/مدیریت سازمان‌ها، کاربران و اشتراک/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByText("موتور بازگشت و زمان‌بندی"));
    expect(
      await screen.findByText(/موتور بازگشت بیمار و زمان‌بندی‌ها/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByText("اعلان‌ها و تحویل پیام"));
    expect(
      await screen.findByText(/اعلان‌ها، لاگ تحویل و ترجیحات مخاطبان/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByText("لاگ فعالیت‌ها و Gateway"));
    expect(
      await screen.findByText(/لاگ فعالیت‌ها و ردیابی رویدادها/i)
    ).toBeInTheDocument();
  });
});
