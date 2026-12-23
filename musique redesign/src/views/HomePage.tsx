import { useAuthStore } from "../stores/auth";
import OrgAdminDashboard from "./OrgAdminDashboard";
import StudentDashboard from "./StudentDashboard";
import TeacherDashboard from "./TeacherDashboard";

export default function HomePage() {
  const role = useAuthStore((s) => s.user?.role) || "student";
  if (role === "org_admin") return <OrgAdminDashboard />;
  if (role === "teacher") return <TeacherDashboard />;
  return <StudentDashboard />;
}
