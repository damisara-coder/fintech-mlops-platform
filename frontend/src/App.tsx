import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import { AuthProvider } from "./auth/AuthContext";
import { useAuth } from "./auth/useAuth";
import RoleGuard from "./auth/RoleGuard";
import { HOME } from "./auth/roles";
import ErrorBoundary from "./components/ErrorBoundary";
import Layout from "./components/Layout";
import Analytics from "./screens/Analytics";
import Dashboard from "./screens/Dashboard";
import Health from "./screens/Health";
import Login from "./screens/Login";
import Review from "./screens/Review";
import Simulator from "./screens/Simulator";
import "./App.css";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

function Protected() {
  const { user } = useAuth();
  const location = useLocation();
  // Si on n'est pas connecté, on retient la page demandée (adresse + paramètres)
  // pour y revenir après la connexion.
  return user ? (
    <Layout />
  ) : (
    <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  );
}

function HomeRedirect() {
  const { user } = useAuth();
  return <Navigate to={user ? HOME[user.role] : "/login"} replace />;
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ErrorBoundary>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected />}>
            <Route path="/dashboard" element={<RoleGuard path="/dashboard"><Dashboard /></RoleGuard>} />
            <Route path="/review" element={<RoleGuard path="/review"><Review /></RoleGuard>} />
            <Route path="/simulator" element={<RoleGuard path="/simulator"><Simulator /></RoleGuard>} />
            <Route path="/analytics" element={<RoleGuard path="/analytics"><Analytics /></RoleGuard>} />
            <Route path="/health" element={<RoleGuard path="/health"><Health /></RoleGuard>} />
          </Route>
          <Route path="*" element={<HomeRedirect />} />
        </Routes>
        </ErrorBoundary>
        <Toaster theme="dark" position="bottom-right" richColors />
      </AuthProvider>
    </QueryClientProvider>
  );
}
