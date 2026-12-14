import { useState } from "react";
import {
  AppShell,
  type AdminTab,
  type UserTab,
  type WorkspaceMode,
} from "./components/layout/AppShell";
import { TenantProvider } from "./context/TenantContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ActivityLogsPage } from "./pages/admin/ActivityLogsPage";
import { NotificationsPage } from "./pages/admin/NotificationsPage";
import { OverviewPage } from "./pages/admin/OverviewPage";
import { RetentionPage } from "./pages/admin/RetentionPage";
import { TenantsAndPlansPage } from "./pages/admin/TenantsAndPlansPage";
import { FollowUpPortalPage } from "./pages/user/FollowUpPortalPage";
import { UnsubscribePage } from "./pages/user/UnsubscribePage";

function getInitialRoute(): {
  mode: WorkspaceMode;
  userTab: UserTab;
  initialToken: string;
} {
  const path = window.location.pathname;
  if (path.startsWith("/followup/")) {
    const token = decodeURIComponent(path.replace("/followup/", "").replace(/\/+$/, ""));
    return { mode: "user", userTab: "followup", initialToken: token };
  }
  if (path.startsWith("/unsubscribe")) {
    return { mode: "user", userTab: "unsubscribe", initialToken: "" };
  }
  return { mode: "admin", userTab: "followup", initialToken: "" };
}

function DrFlowAppContent() {
  const initial = getInitialRoute();
  const [workspaceMode, setWorkspaceMode] = useState<WorkspaceMode>(initial.mode);
  const [adminTab, setAdminTab] = useState<AdminTab>("overview");
  const [userTab, setUserTab] = useState<UserTab>(initial.userTab);
  const [selectedToken, setSelectedToken] = useState<string>(initial.initialToken);

  function handleOpenUserFollowUp(tokenCode: string) {
    setSelectedToken(tokenCode);
    setUserTab("followup");
    setWorkspaceMode("user");
  }

  return (
    <AppShell
      workspaceMode={workspaceMode}
      onChangeWorkspaceMode={setWorkspaceMode}
      adminTab={adminTab}
      onChangeAdminTab={setAdminTab}
      userTab={userTab}
      onChangeUserTab={setUserTab}
    >
      {workspaceMode === "admin" ? (
        <>
          {adminTab === "overview" && <OverviewPage />}
          {adminTab === "tenants" && <TenantsAndPlansPage />}
          {adminTab === "retention" && (
            <RetentionPage onOpenUserFollowUp={handleOpenUserFollowUp} />
          )}
          {adminTab === "notifications" && <NotificationsPage />}
          {adminTab === "logs" && <ActivityLogsPage />}
        </>
      ) : (
        <>
          {userTab === "followup" && (
            <FollowUpPortalPage initialToken={selectedToken} />
          )}
          {userTab === "unsubscribe" && <UnsubscribePage />}
        </>
      )}
    </AppShell>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <TenantProvider>
        <DrFlowAppContent />
      </TenantProvider>
    </ThemeProvider>
  );
}
