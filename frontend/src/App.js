import React, { useState, useEffect } from "react";
import { BrowserRouter as Router, Routes, Route, Navigate, Link, useLocation } from "react-router-dom";
import { Toaster } from "react-hot-toast";
import Verification from "./views/Verification";
import Dashboard from "./views/Dashboard";

// ── Auth context (simple JWT session) ─────────────────────────────────────────
export const AuthContext = React.createContext(null);

function useAuth() {
  return React.useContext(AuthContext);
}

function AuthProvider({ children }) {
  const [operator, setOperator] = useState(() => {
    try {
      const saved = sessionStorage.getItem("vv_operator");
      return saved ? JSON.parse(saved) : null;
    } catch { return null; }
  });
  const [token, setToken] = useState(() => sessionStorage.getItem("vv_token") || null);

  const login = (operatorData, accessToken) => {
    setOperator(operatorData);
    setToken(accessToken);
    sessionStorage.setItem("vv_operator", JSON.stringify(operatorData));
    sessionStorage.setItem("vv_token", accessToken);
  };

  const logout = () => {
    setOperator(null);
    setToken(null);
    sessionStorage.removeItem("vv_operator");
    sessionStorage.removeItem("vv_token");
  };

  return (
    <AuthContext.Provider value={{ operator, token, login, logout, isAuthenticated: !!token }}>
      {children}
    </AuthContext.Provider>
  );
}

// ── Login screen ─────────────────────────────────────────────────────────────
function Login() {
  const { login } = useAuth();
  const [form, setForm] = useState({ username: "", password: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("username", form.username);
      fd.append("password", form.password);
      const apiUrl = process.env.REACT_APP_API_URL || "";
      const res = await fetch(`${apiUrl}/api/v1/auth/token`, {
        method: "POST",
        body: fd,
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || "Login failed");
      }
      const data = await res.json();
      login({ username: form.username, role: data.role, station_id: data.station_id }, data.access_token);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-vv-surface-950 flex items-center justify-center p-4">
      <div className="w-full max-w-md animate-slide-up">
        {/* Logo */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-vv-blue mb-4" style={{ boxShadow: "0 0 30px rgba(29,78,216,0.5)" }}>
            <svg className="w-8 h-8 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
            </svg>
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">VeriVote<span className="text-vv-blue-light">-AI</span></h1>
          <p className="text-slate-400 text-sm mt-1">Secure Identity Verification System</p>
        </div>

        {/* Login card */}
        <div className="bg-vv-surface-800 rounded-2xl p-8 border border-slate-700">
          <h2 className="text-lg font-semibold text-white mb-6">Operator Login</h2>
          {error && (
            <div className="mb-4 p-3 rounded-lg bg-vv-red/10 border border-vv-red/30 text-vv-red-light text-sm">{error}</div>
          )}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1.5">Username</label>
              <input
                type="text"
                value={form.username}
                onChange={e => setForm(f => ({ ...f, username: e.target.value }))}
                className="w-full bg-vv-surface-900 border border-slate-600 rounded-lg px-3 py-2.5 text-white text-sm placeholder-slate-500 focus:outline-none focus:border-vv-blue-light transition-colors"
                placeholder="operator_username"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1.5">Password</label>
              <input
                type="password"
                value={form.password}
                onChange={e => setForm(f => ({ ...f, password: e.target.value }))}
                className="w-full bg-vv-surface-900 border border-slate-600 rounded-lg px-3 py-2.5 text-white text-sm placeholder-slate-500 focus:outline-none focus:border-vv-blue-light transition-colors"
                placeholder="••••••••"
                required
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-vv-blue hover:bg-vv-blue-light disabled:opacity-50 text-white font-medium rounded-lg py-2.5 text-sm transition-colors mt-2"
            >
              {loading ? "Authenticating…" : "Sign In"}
            </button>
          </form>
        </div>

        <p className="text-center text-xs text-slate-500 mt-6">
          VeriVote-AI v{process.env.REACT_APP_VERSION} · Confidential — Authorized Personnel Only
        </p>
      </div>
    </div>
  );
}

// ── Nav bar ───────────────────────────────────────────────────────────────────
function NavBar() {
  const { operator, logout } = useAuth();
  const location = useLocation();

  const navItems = [
    { path: "/verify", label: "Verification", icon: "M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" },
    { path: "/dashboard", label: "Dashboard", icon: "M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" },
  ];

  return (
    <nav className="bg-vv-surface-800 border-b border-slate-700 px-4 py-3 flex items-center justify-between">
      <div className="flex items-center gap-6">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-vv-blue flex items-center justify-center">
            <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
            </svg>
          </div>
          <span className="font-bold text-white text-sm tracking-tight">VeriVote<span className="text-vv-blue-light">-AI</span></span>
        </div>
        <div className="flex items-center gap-1">
          {navItems.map(item => (
            <Link
              key={item.path}
              to={item.path}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                location.pathname === item.path
                  ? "bg-vv-blue/20 text-vv-blue-light"
                  : "text-slate-400 hover:text-white hover:bg-slate-700"
              }`}
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d={item.icon} />
              </svg>
              {item.label}
            </Link>
          ))}
        </div>
      </div>
      <div className="flex items-center gap-3">
        <div className="text-right hidden sm:block">
          <p className="text-xs font-medium text-white">{operator?.username}</p>
          <p className="text-xs text-slate-500">{operator?.role} · {operator?.station_id || "No Station"}</p>
        </div>
        <button
          onClick={logout}
          className="text-slate-400 hover:text-white text-xs px-2 py-1.5 rounded-lg hover:bg-slate-700 transition-colors"
        >
          Sign Out
        </button>
      </div>
    </nav>
  );
}

// ── Protected Route ───────────────────────────────────────────────────────────
function ProtectedRoute({ children }) {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? children : <Navigate to="/login" replace />;
}

// ── App ───────────────────────────────────────────────────────────────────────
export default function App() {
  return (
    <AuthProvider>
      <Router>
        <Toaster
          position="top-right"
          toastOptions={{
            style: { background: "#1e293b", color: "#f1f5f9", border: "1px solid #334155" },
          }}
        />
        <Routes>
          <Route path="/login" element={<PublicRoute><Login /></PublicRoute>} />
          <Route path="/verify" element={<ProtectedRoute><LayoutWithNav><Verification /></LayoutWithNav></ProtectedRoute>} />
          <Route path="/dashboard" element={<ProtectedRoute><LayoutWithNav><Dashboard /></LayoutWithNav></ProtectedRoute>} />
          <Route path="*" element={<Navigate to="/verify" replace />} />
        </Routes>
      </Router>
    </AuthProvider>
  );
}

function PublicRoute({ children }) {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? <Navigate to="/verify" replace /> : children;
}

function LayoutWithNav({ children }) {
  return (
    <div className="min-h-screen bg-vv-surface-950 flex flex-col">
      <NavBar />
      <main className="flex-1 overflow-auto">{children}</main>
    </div>
  );
}
