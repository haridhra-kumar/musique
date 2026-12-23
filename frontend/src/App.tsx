import { useEffect, useState } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import ErrorBoundary from "./components/ErrorBoundary";
import Login from "./pages/Login";
import Register from "./pages/Register";
import VerifyEmail from "./pages/VerifyEmail";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import Landing from "./pages/Landing";
import HomePage from "./pages/HomePage";
import Upload from "./pages/Upload";
import Results from "./pages/Results";
import History from "./pages/History";
import Progress from "./pages/Progress";
import Settings from "./pages/Settings";
import MyRecordings from "./pages/MyRecordings";
import ClassesPage from "./pages/ClassesPage";
import ClassDetailPage from "./pages/ClassDetailPage";
import AssignmentsPage from "./pages/AssignmentsPage";
import CreateAssignmentPage from "./pages/CreateAssignmentPage";
import AssignmentDetailPage from "./pages/AssignmentDetailPage";
import ReviewsQueuePage from "./pages/ReviewsQueuePage";
import SubmissionReviewPage from "./pages/SubmissionReviewPage";
import OrgMembersPage from "./pages/OrgMembersPage";
import OrgSettingsPage from "./pages/OrgSettingsPage";
import { useAuthStore } from "./stores/auth";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function RootRoute() {
  const token = useAuthStore((s) => s.token);
  const [isHydrated, setIsHydrated] = useState(() => useAuthStore.persist.hasHydrated());

  useEffect(() => {
    const unsub = useAuthStore.persist.onFinishHydration(() => setIsHydrated(true));
    if (useAuthStore.persist.hasHydrated()) setIsHydrated(true);
    return () => unsub();
  }, []);

  let effectiveToken = token;
  if (!isHydrated) {
    try {
      const stored = localStorage.getItem("auth-storage");
      if (stored) {
        effectiveToken = JSON.parse(stored)?.state?.token ?? null;
      }
    } catch {
      effectiveToken = null;
    }
  }

  if (!effectiveToken) {
    return (
      <ErrorBoundary>
        <Landing />
      </ErrorBoundary>
    );
  }

  return (
    <Layout>
      <ErrorBoundary>
        <HomePage />
      </ErrorBoundary>
    </Layout>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRoute />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />

          <Route
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            {/* Personal Musique practice routes (always preserved) */}
            <Route path="/upload" element={<ErrorBoundary><Upload /></ErrorBoundary>} />
            <Route path="/results/:jobId" element={<ErrorBoundary><Results /></ErrorBoundary>} />
            <Route path="/history" element={<ErrorBoundary><History /></ErrorBoundary>} />
            <Route path="/recordings" element={<ErrorBoundary><MyRecordings /></ErrorBoundary>} />
            <Route path="/progress" element={<ErrorBoundary><Progress /></ErrorBoundary>} />
            <Route path="/settings" element={<ErrorBoundary><Settings /></ErrorBoundary>} />
            <Route path="/profile" element={<ErrorBoundary><Settings /></ErrorBoundary>} />

            {/* Classes & Groups */}
            <Route path="/classes" element={<ErrorBoundary><ClassesPage /></ErrorBoundary>} />
            <Route path="/classes/:classId" element={<ErrorBoundary><ClassDetailPage /></ErrorBoundary>} />

            {/* Assignments */}
            <Route path="/assignments" element={<ErrorBoundary><AssignmentsPage /></ErrorBoundary>} />
            <Route path="/assignments/new" element={<ErrorBoundary><CreateAssignmentPage /></ErrorBoundary>} />
            <Route path="/assignments/:assignmentId" element={<ErrorBoundary><AssignmentDetailPage /></ErrorBoundary>} />
            <Route path="/assignments/:assignmentId/edit" element={<ErrorBoundary><CreateAssignmentPage /></ErrorBoundary>} />

            {/* Submissions & Reviews */}
            <Route path="/reviews" element={<ErrorBoundary><ReviewsQueuePage /></ErrorBoundary>} />
            <Route path="/reviews/:submissionId" element={<ErrorBoundary><SubmissionReviewPage /></ErrorBoundary>} />
            <Route path="/submissions/:submissionId" element={<ErrorBoundary><SubmissionReviewPage /></ErrorBoundary>} />

            {/* Organisation Admin */}
            <Route path="/org/teachers" element={<ErrorBoundary><OrgMembersPage mode="teachers" /></ErrorBoundary>} />
            <Route path="/org/students" element={<ErrorBoundary><OrgMembersPage mode="students" /></ErrorBoundary>} />
            <Route path="/org/settings" element={<ErrorBoundary><OrgSettingsPage /></ErrorBoundary>} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
