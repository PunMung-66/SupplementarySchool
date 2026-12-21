import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { BookOpen, CalendarClock, CalendarDays, CalendarRange, GraduationCap, HandCoins, LogOut, QrCode, UserCog, Users, Wallet } from "lucide-react";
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
import TodayPage from "@/pages/TodayPage";
import UsersPage from "@/pages/UsersPage";
import RevenuePage from "@/pages/RevenuePage";
import TeacherPayPage from "@/pages/TeacherPayPage";

function Shell() {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  if (loading) return <div className="p-10 text-center text-muted-foreground">กำลังโหลด…</div>;
  if (!user) return <LoginPage />;
  const isTeacher = user.role === "teacher";
  const printing = location.pathname.startsWith("/cards/print");
  // Teachers: read-only, their own timetable only (the API enforces this too)
  const nav = isTeacher
    ? [{ to: "/timetable", label: "ตารางสอนของฉัน", icon: CalendarRange }]
    : [
        { to: "/scan", label: "สแกนเช็คชื่อ", icon: QrCode },
        { to: "/today", label: "คลาสวันนี้", icon: CalendarClock },
        { to: "/dashboard", label: "แดชบอร์ด", icon: CalendarDays },
        { to: "/schedule", label: "ตารางเรียน", icon: CalendarRange },
        { to: "/students", label: "นักเรียน", icon: Users },
        { to: "/courses", label: "คอร์ส", icon: BookOpen },
        { to: "/teachers", label: "ครู / ห้อง", icon: GraduationCap },
        // money + accounts: owner only (the API enforces this too)
        ...(user.role === "admin"
          ? [
              { to: "/reports/revenue", label: "รายได้", icon: Wallet },
              { to: "/reports/teacher-pay", label: "ค่าสอน", icon: HandCoins },
              { to: "/users", label: "บัญชีผู้ใช้", icon: UserCog },
            ]
          : []),
      ];
  return (
    <div className="min-h-screen">
      {!printing && (
        <header className="no-print sticky top-0 z-40 border-b border-border bg-white/90 backdrop-blur">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-1 px-4 py-2">
            <span className="mr-4 font-bold text-primary">ครูหมวย · เช็คชื่อ</span>
            {nav.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to}
                className={({ isActive }) => cn("flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm", isActive ? "bg-primary text-white" : "hover:bg-muted")}>
                <Icon className="h-4 w-4" />{label}
              </NavLink>
            ))}
            <div className="ml-auto flex items-center gap-2 text-sm text-muted-foreground">
              {user.display_name}
              <Button variant="ghost" size="icon" onClick={logout} title="ออกจากระบบ"><LogOut className="h-4 w-4" /></Button>
            </div>
          </div>
        </header>
      )}
      <main className={cn(!printing && "mx-auto max-w-7xl p-4")}>
        {isTeacher ? (
          <Routes>
            <Route path="/timetable" element={<TimetablePage />} />
            <Route path="*" element={<Navigate to="/timetable" replace />} />
          </Routes>
        ) : (
        <Routes>
          <Route path="/scan" element={<ScanPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/students" element={<StudentsPage />} />
          <Route path="/students/:id" element={<StudentDetailPage />} />
          <Route path="/courses" element={<CoursesPage />} />
          <Route path="/cards/print" element={<CardPrintPage />} />
          <Route path="/today" element={<TodayPage />} />
          <Route path="/schedule" element={<SchedulePage />} />
          <Route path="/teachers" element={<TeachersPage />} />
          <Route path="/timetable" element={<TimetablePage />} />
          <Route path="/timetable/:teacherId" element={<TimetablePage />} />
          {user.role === "admin" && (
            <>
              <Route path="/reports/revenue" element={<RevenuePage />} />
              <Route path="/reports/teacher-pay" element={<TeacherPayPage />} />
              <Route path="/users" element={<UsersPage />} />
            </>
          )}
          <Route path="*" element={<Navigate to="/scan" replace />} />
        </Routes>
        )}
      </main>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}
