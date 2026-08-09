import { Link, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { useAuth } from "./context/AuthContext";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryDetailPage } from "./pages/HistoryDetailPage";
import { HistoryPage } from "./pages/HistoryPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";

function TopNav() {
  const { user, logout } = useAuth();
  if (!user) return null;

  return (
    <div className="top-nav">
      <Link className="brand" to="/">
        <span className="brand-mark">🧠</span>
        Research Assistant
      </Link>
      <div className="nav-links">
        <Link to="/">Dashboard</Link>
        <Link to="/history">History</Link>
        <span className="nav-user">{user.email}</span>
        <button onClick={logout}>Sign out</button>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <div className="app-shell">
      <TopNav />
      <div className="page-content">
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/history"
            element={
              <ProtectedRoute>
                <HistoryPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/history/:id"
            element={
              <ProtectedRoute>
                <HistoryDetailPage />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  );
}
