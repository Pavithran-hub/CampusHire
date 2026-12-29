import { Route, Routes } from "react-router-dom";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import AppLayout from "./layouts/AppLayout.jsx";
import HomePage from "./pages/HomePage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import AdminDashboard from "./pages/admin/AdminDashboard.jsx";
import AuditLogsPage from "./pages/admin/AuditLogsPage.jsx";
import CompaniesPage from "./pages/admin/CompaniesPage.jsx";
import AdminDrivesPage from "./pages/admin/DrivesPage.jsx";
import StudentsPage from "./pages/admin/StudentsPage.jsx";
import CandidatesPage from "./pages/recruiter/CandidatesPage.jsx";
import RecruiterDrivesPage from "./pages/recruiter/DrivesPage.jsx";
import RecruiterDashboard from "./pages/recruiter/RecruiterDashboard.jsx";
import StudentDrivesPage from "./pages/student/DrivesPage.jsx";
import MyBookingsPage from "./pages/student/MyBookingsPage.jsx";
import ProfilePage from "./pages/student/ProfilePage.jsx";
import StudentDashboard from "./pages/student/StudentDashboard.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route
          path="/student"
          element={
            <ProtectedRoute allowedRoles={["student"]}>
              <StudentDashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/student/profile"
          element={
            <ProtectedRoute allowedRoles={["student"]}>
              <ProfilePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/student/drives"
          element={
            <ProtectedRoute allowedRoles={["student"]}>
              <StudentDrivesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/student/bookings"
          element={
            <ProtectedRoute allowedRoles={["student"]}>
              <MyBookingsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/recruiter"
          element={
            <ProtectedRoute allowedRoles={["recruiter"]}>
              <RecruiterDashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/recruiter/drives"
          element={
            <ProtectedRoute allowedRoles={["recruiter"]}>
              <RecruiterDrivesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/recruiter/slots/:slotId/candidates"
          element={
            <ProtectedRoute allowedRoles={["recruiter", "admin"]}>
              <CandidatesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin"
          element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminDashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/companies"
          element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <CompaniesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/students"
          element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <StudentsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/drives"
          element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AdminDrivesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/audit-logs"
          element={
            <ProtectedRoute allowedRoles={["admin"]}>
              <AuditLogsPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
