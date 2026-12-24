import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import {
  Banknote, BookOpen, CalendarRange, GraduationCap, HandCoins, LayoutDashboard, ListChecks, LogOut, Menu, QrCode,
  Eraser, Settings, UserCog, Users, Wallet, type LucideIcon,
} from "lucide-react";
import { ThemeProvider } from "@/lib/theme";
import { AuthProvider, useAuth } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import LoginPage from "@/pages/LoginPage";
import ScanPage from "@/pages/ScanPage";
import StudentsPage from "@/pages/StudentsPage";
import DashboardPage from "@/pages/DashboardPage";
import CardPrintPage from "@/pages/CardPrintPage";
import CoursesPage from "@/pages/CoursesPage";
import StudentDetailPage from "@/pages/StudentDetailPage";
import SchedulePage from "@/pages/SchedulePage";
import TeachersPage from "@/pages/TeachersPage";
import TimetablePage from "@/pages/TimetablePage";
import UsersPage from "@/pages/UsersPage";
import { CheckinRevenuePage, CourseRevenuePage } from "@/pages/ReportsPages";
import SettingsPage from "@/pages/SettingsPage";
import CleanupPage from "@/pages/CleanupPage";
import TeacherPayPage from "@/pages/TeacherPayPage";
import PaymentsPage from "@/pages/PaymentsPage";
import { FeedbackProvider } from "@/components/feedback";
import { SchoolBrand } from "@/components/SchoolBrand";
import { useUnassignedCount } from "@/lib/unassigned";
import { useAppVersion } from "@/lib/version";

type NavItem = { to: string; label: string; icon: LucideIcon; badge?: number };

function Shell() {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [location.pathname]);
  const unassigned = useUnassignedCount(!!user && user.role !== "teacher");
  const version = useAppVersion();
  if (loading) return <div className="p-10 text-center text-muted-foreground">Loading…</div>;
  if (!user) return <LoginPage />;
  const isTeacher = user.role === "teacher";
  const isAdmin = user.role === "admin";
  const printing = location.pathname.startsWith("/cards/print");
  // Teachers: read-only, their own timetable only (the API enforces this too)
  const groups: { title?: string; items: NavItem[] }[] = isTeacher
    ? [{ items: [{ to: "/timetable", label: "My timetable", icon: CalendarRange }] }]
    : [
        { items: [
          { to: "/scan", label: "Check-in", icon: QrCode },
          { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, badge: unassigned },
          { to: "/payments", label: "Payments", icon: Banknote },
          { to: "/schedule", label: "Schedule", icon: CalendarRange },
        ] },
        { title: "Data", items: [
          { to: "/students", label: "Students", icon: Users },
          { to: "/courses", label: "Courses", icon: BookOpen },
          { to: "/teachers", label: "Teachers & Rooms", icon: GraduationCap },
        ] },
        // money + accounts: owner only (the API enforces this too)
        ...(isAdmin ? [
          { title: "Reports", items: [
            { to: "/reports/courses", label: "Revenue by course", icon: Wallet },
            { to: "/reports/checkins", label: "Check-in revenue", icon: ListChecks },
            { to: "/reports/teacher-pay", label: "Teacher pay", icon: HandCoins },
          ] },
          { title: "Admin", items: [
            { to: "/users", label: "Users", icon: UserCog },
            { to: "/settings", label: "Settings", icon: Settings },
            { to: "/cleanup", label: "Clean up", icon: Eraser },
          ] },
        ] : []),
      ];

  const sidebar = (
    <nav className="flex h-full flex-col gap-4 overflow-y-auto p-3">
      <SchoolBrand className="px-2 pt-1" imgClassName="h-11 w-11" textClassName="text-base" />
      {groups.map((g, i) => (
        <div key={i} className="space-y-0.5">
          {g.title && <div className="px-2 pb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{g.title}</div>}
          {g.items.map(({ to, label, icon: Icon, badge }) => (
            <NavLink key={to} to={to}
              className={({ isActive }) => cn("flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium",
                isActive ? "bg-primary text-primary-foreground" : "text-foreground/80 hover:bg-muted")}>
              <Icon className="h-4 w-4 shrink-0" />{label}
              {!!badge && <span className="ml-auto rounded-full bg-amber-400 px-1.5 text-xs font-bold text-amber-950"
                title="เช็คชื่อที่ยังไม่ระบุคอร์ส">{badge}</span>}
            </NavLink>
          ))}
        </div>
      ))}
      <div className="mt-auto flex items-center gap-2 border-t border-border px-2 pt-3 text-sm">
        <span className="truncate">{user.display_name}</span>
        <Button variant="ghost" size="icon" className="ml-auto" onClick={logout} title="Log out"><LogOut className="h-4 w-4" /></Button>
      </div>
      {version && <div className="-mt-2 px-2 text-xs text-muted-foreground" title="เวอร์ชันของระบบที่กำลังใช้อยู่">Version {version}</div>}
    </nav>
  );

  return (
    <div className="min-h-screen">
      {!printing && (
        <>
          <aside className="no-print fixed inset-y-0 left-0 z-40 hidden w-56 border-r border-border bg-card lg:block">{sidebar}</aside>
          <header className="no-print sticky top-0 z-30 flex items-center gap-2 border-b border-border bg-card px-3 py-2 lg:hidden">
            <Button variant="ghost" size="icon" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></Button>
            <SchoolBrand imgClassName="h-8 w-8" textClassName="text-sm" />
            {!!unassigned && <span className="ml-auto rounded-full bg-amber-400 px-2 text-xs font-bold text-amber-950">{unassigned} ยังไม่ระบุคอร์ส</span>}
          </header>
          {open && (
            <div className="no-print fixed inset-0 z-50 lg:hidden">
              <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
              <aside className="absolute inset-y-0 left-0 w-64 bg-card shadow-xl">{sidebar}</aside>
            </div>
          )}
        </>
      )}
      <main className={cn(!printing && "p-4 lg:ml-56 lg:p-6")}>
        <div className={cn(!printing && "mx-auto max-w-7xl")}>
        {isTeacher ? (
          <Routes>
            <Route path="/timetable" element={<TimetablePage />} />
            <Route path="*" element={<Navigate to="/timetable" replace />} />
          </Routes>
        ) : (
        <Routes>
          <Route path="/scan" element={<ScanPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/payments" element={<PaymentsPage />} />
          <Route path="/students" element={<StudentsPage />} />
          <Route path="/students/:id" element={<StudentDetailPage />} />
          <Route path="/courses" element={<CoursesPage />} />
          <Route path="/cards/print" element={<CardPrintPage />} />
          <Route path="/schedule" element={<SchedulePage />} />
          <Route path="/teachers" element={<TeachersPage />} />
          <Route path="/timetable" element={<TimetablePage />} />
          <Route path="/timetable/:teacherId" element={<TimetablePage />} />
          {isAdmin && (
            <>
              <Route path="/reports/courses" element={<CourseRevenuePage />} />
              <Route path="/reports/checkins" element={<CheckinRevenuePage />} />
              <Route path="/reports/revenue" element={<Navigate to="/reports/courses" replace />} />
              <Route path="/reports/teacher-pay" element={<TeacherPayPage />} />
              <Route path="/users" element={<UsersPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/cleanup" element={<CleanupPage />} />
            </>
          )}
          <Route path="*" element={<Navigate to="/scan" replace />} />
        </Routes>
        )}
        </div>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <FeedbackProvider>
          <Shell />
        </FeedbackProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
