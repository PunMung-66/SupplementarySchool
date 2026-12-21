import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { BookOpen, CalendarDays, LogOut, QrCode, Users } from "lucide-react";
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

function Shell() {
  const { user, loading, logout } = useAuth();
  const location = useLocation();
  if (loading) return <div className="p-10 text-center text-muted-foreground">กำลังโหลด…</div>;
  if (!user) return <LoginPage />;
  if (user.role === "teacher") {
    return (
      <div className="p-10 text-center">
        บัญชีครูยังไม่เปิดใช้งานใน Phase 1 <Button variant="ghost" onClick={logout}>ออกจากระบบ</Button>
      </div>
    );
  }
  const printing = location.pathname.startsWith("/cards/print");
  const nav = [
    { to: "/scan", label: "สแกนเช็คชื่อ", icon: QrCode },
    { to: "/dashboard", label: "แดชบอร์ด", icon: CalendarDays },
    { to: "/students", label: "นักเรียน", icon: Users },
    { to: "/courses", label: "คอร์ส", icon: BookOpen },
  ];
  return (
    <div className="min-h-screen">
      {!printing && (
        <header className="no-print sticky top-0 z-40 border-b border-border bg-white/90 backdrop-blur">
          <div className="mx-auto flex max-w-7xl items-center gap-2 px-4 py-2">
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
        <Routes>
          <Route path="/scan" element={<ScanPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/students" element={<StudentsPage />} />
          <Route path="/students/:id" element={<StudentDetailPage />} />
          <Route path="/courses" element={<CoursesPage />} />
          <Route path="/cards/print" element={<CardPrintPage />} />
          <Route path="*" element={<Navigate to="/scan" replace />} />
        </Routes>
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
