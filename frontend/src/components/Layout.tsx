import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { useAuthStore } from "../stores/auth";
import { useEffect, useState, type ReactNode, type ReactElement } from "react";
import { authApi, userApi } from "../lib/api";
import type { UserRole } from "../types/education";
import EmailVerificationBanner from "./EmailVerificationBanner";

interface NavItem {
  to: string;
  label: string;
  icon: string;
}

const NAV_BY_ROLE: Record<UserRole, NavItem[]> = {
  teacher: [
    { to: "/", label: "Home", icon: "home" },
    { to: "/classes", label: "Classes", icon: "classes" },
    { to: "/assignments", label: "Assignments", icon: "assignments" },
    { to: "/reviews", label: "Reviews", icon: "reviews" },
    { to: "/profile", label: "Profile", icon: "profile" },
  ],
  student: [
    { to: "/", label: "Home", icon: "home" },
    { to: "/assignments", label: "Assignments", icon: "assignments" },
    { to: "/recordings", label: "My Recordings", icon: "recordings" },
    { to: "/classes", label: "Classes", icon: "classes" },
    { to: "/profile", label: "Profile", icon: "profile" },
  ],
  org_admin: [
    { to: "/", label: "Dashboard", icon: "home" },
    { to: "/org/teachers", label: "Teachers", icon: "teachers" },
    { to: "/org/students", label: "Students", icon: "students" },
    { to: "/classes", label: "Classes", icon: "classes" },
    { to: "/org/settings", label: "Organisation Settings", icon: "settings" },
  ],
};

const ROLE_LABEL: Record<UserRole, string> = {
  teacher: "Teacher",
  student: "Student",
  org_admin: "Org Admin",
};

const icons: Record<string, ReactElement> = {
  home: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </svg>
  ),
  classes: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  ),
  assignments: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" />
      <circle cx="18" cy="16" r="3" />
    </svg>
  ),
  reviews: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  recordings: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" y1="19" x2="12" y2="23" />
    </svg>
  ),
  teachers: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </svg>
  ),
  students: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
    </svg>
  ),
  profile: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="8" r="4" />
      <path d="M6 21v-2a6 6 0 0 1 12 0v2" />
    </svg>
  ),
  settings: (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  ),
};

interface LastSession {
  id: string;
  file_name: string;
  created_at: string;
  overall_score: number | null;
}

function timeAgo(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const isToday = d.toDateString() === now.toDateString();
  const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }).toLowerCase().replace(" ", "");
  if (isToday) return `Today, ${time}`;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (d.toDateString() === yesterday.toDateString()) return `Yesterday, ${time}`;
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
}

export default function Layout({ children }: { children?: ReactNode } = {}) {
  const { user, setUser, logout } = useAuthStore();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [lastSession, setLastSession] = useState<LastSession | null>(null);
  const [pendingCount, setPendingCount] = useState<number>(0);

  const role: UserRole = (user?.role as UserRole) || "student";
  const navItems = NAV_BY_ROLE[role] || NAV_BY_ROLE.student;

  useEffect(() => {
    authApi.me().then((res) => setUser(res.data)).catch(() => {});
    if (role === "student") {
      userApi
        .history()
        .then((res) => {
          const done = (res.data as LastSession[]).filter((s) => s.overall_score != null);
          if (done.length > 0) setLastSession(done[0]);
        })
        .catch(() => {});
      import("../lib/api").then(({ assignmentsApi }) =>
        assignmentsApi
          .studentDashboard()
          .then((res) => setPendingCount(res.data?.pending_submissions_count ?? 0))
          .catch(() => {})
      );
    } else if (role === "teacher") {
      import("../lib/api").then(({ assignmentsApi }) =>
        assignmentsApi
          .teacherDashboard()
          .then((res) => setPendingCount(res.data?.pending_submissions_count ?? 0))
          .catch(() => {})
      );
    } else {
      setPendingCount(0);
    }
  }, [setUser, role]);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const sidebarNav = (onClickItem?: () => void) => (
    <>
      <div className="px-4 mb-6">
        <p className="nav-label">{ROLE_LABEL[role]}</p>
        {navItems.map((item) => {
          const badge =
            (role === "teacher" && item.to === "/reviews" && pendingCount > 0) ||
            (role === "student" && item.to === "/assignments" && pendingCount > 0)
              ? pendingCount
              : 0;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={onClickItem}
              className={({ isActive }) => `nav-item justify-between ${isActive ? "active" : ""}`}
            >
              <span className="flex items-center gap-2.5">
                {icons[item.icon]}
                {item.label}
              </span>
              {badge > 0 && (
                <span className="px-1.5 py-0.5 rounded-full text-[10px] font-semibold bg-[#D9541E] text-[#FFFDF7] tabular-nums">
                  {badge}
                </span>
              )}
            </NavLink>
          );
        })}
      </div>

      {user?.organisation_name && (
        <div className="px-4 mb-6">
          <div className="rounded-2xl border border-[#141414] bg-[#F4EE9C] px-3 py-2.5">
            <p className="text-[10px] uppercase tracking-wider text-[#8A8476] font-semibold">Music Studio</p>
            <p className="text-[12px] text-[#141414] font-medium truncate mt-0.5">{user.organisation_name}</p>
          </div>
        </div>
      )}

      {role === "student" && lastSession && (
        <div className="mt-auto px-4 pt-5 border-t border-[#141414]/15">
          <p className="nav-label mb-3">Last practice</p>
          <div
            role="button"
            tabIndex={0}
            onClick={() => {
              onClickItem?.();
              navigate(`/results/${lastSession.id}`);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClickItem?.();
                navigate(`/results/${lastSession.id}`);
              }
            }}
            className="px-3 py-2.5 cursor-pointer group rounded-2xl border border-[#141414]/20 bg-[#F3EDE1] hover:border-[#141414] transition-colors"
          >
            <p className="text-[12px] text-[#141414] font-medium group-hover:text-[#D9541E] transition-colors mb-1 truncate">
              {lastSession.file_name}
            </p>
            <p className="text-[11px] text-[#8A8476] mb-2.5">{timeAgo(lastSession.created_at)}</p>
            <div className="flex items-center gap-2">
              <div className="flex-1 h-1.5 bg-[#E0D6C2] rounded-sm overflow-hidden">
                <div
                  className="h-full bg-[#3F7D52] rounded-sm"
                  style={{ width: `${Math.round(lastSession.overall_score ?? 0)}%` }}
                />
              </div>
              <span className="text-[12px] text-[#141414] font-semibold">
                {Math.round(lastSession.overall_score ?? 0)}%
              </span>
            </div>
          </div>
        </div>
      )}
    </>
  );

  return (
    <div className="min-h-screen bg-bg-primary">
      {/* Topbar */}
      <div className="sticky top-0 z-40 px-3 md:px-6 pt-3 bg-bg-primary/85 backdrop-blur-md">
        <header className="h-14 bg-[#FFFDF7] border border-[#141414] rounded-full px-4 md:px-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen(!mobileOpen)}
              className="lg:hidden p-1.5 text-text-dim hover:text-text-primary transition-colors cursor-pointer"
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round">
                {mobileOpen ? (
                  <path d="M18 6L6 18M6 6l12 12" />
                ) : (
                  <>
                    <line x1="3" y1="7" x2="21" y2="7" />
                    <line x1="3" y1="12" x2="21" y2="12" />
                    <line x1="3" y1="17" x2="21" y2="17" />
                  </>
                )}
              </svg>
            </button>
            <NavLink to="/" className="logo-serif text-xl flex items-center gap-2">
              <span className="diamond" aria-hidden="true" />
              musique<span>.</span>
            </NavLink>
            {user?.organisation_name && (
              <span className="hidden md:inline-block ml-2 text-[10px] font-medium px-2.5 py-0.5 rounded-full bg-[#3F7D52]/15 text-[#3F7D52] border border-[#3F7D52]/35">
                {user.organisation_name}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2.5">
            <span className="hidden sm:inline-block text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#F4EE9C] text-[#141414] border border-border">
              {ROLE_LABEL[role]}
            </span>
            <span className="hidden sm:block text-[13px] text-[#141414]">{user?.name || "User"}</span>
            <div className="avatar-pill" aria-hidden="true">{user?.name?.charAt(0).toUpperCase() || "U"}</div>
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Sign out"
              title="Sign out"
              className="ml-1 p-1.5 text-[#8A8476] hover:text-[#D9541E] transition-colors cursor-pointer"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round">
                <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                <polyline points="16 17 21 12 16 7" />
                <line x1="21" y1="12" x2="9" y2="12" />
              </svg>
            </button>
          </div>
        </header>
      </div>

      {/* Mobile nav dropdown */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            className="lg:hidden mx-3 mt-2 rounded-3xl border border-[#141414] bg-bg-sidebar overflow-hidden sticky top-20 z-30"
          >
            <nav className="py-4 flex flex-col">{sidebarNav(() => setMobileOpen(false))}</nav>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Sidebar + content */}
      <div className="grid grid-cols-1 lg:grid-cols-[240px_1fr] gap-0 lg:gap-2 px-0 lg:px-6 pt-4 min-h-[calc(100vh-72px)]">
        <aside className="hidden lg:flex flex-col self-start sticky top-24 h-[calc(100vh-7rem)] rounded-[28px] border border-[#141414] bg-bg-sidebar py-6 pb-6">
          {sidebarNav()}
        </aside>

        <main className="min-w-0 overflow-x-hidden">
          <div className="max-w-[1120px] mx-auto px-5 py-6 md:px-8 md:py-6">
            <EmailVerificationBanner />
            <AnimatePresence mode="wait">
              {children ?? <Outlet />}
            </AnimatePresence>
          </div>
        </main>
      </div>
    </div>
  );
}
