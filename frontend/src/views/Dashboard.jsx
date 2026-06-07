/**
 * Dashboard — Real-time administrator telemetry console
 * Shows election stats, verification logs, and live turnout metrics.
 */
import React, { useState, useEffect, useCallback } from "react";
import {
  AreaChart, Area, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from "recharts";
import { AuthContext } from "../App";

const API = process.env.REACT_APP_API_URL || "http://localhost:8000";

const RESULT_COLORS = {
  APPROVED: "#22c55e",
  REJECTED: "#ef4444",
  SPOOF_DETECTED: "#dc2626",
  ALREADY_VOTED: "#f59e0b",
  PENDING: "#3b82f6",
};

const PIE_COLORS = ["#22c55e", "#ef4444", "#dc2626", "#f59e0b"];

function useApi(path, interval = 10000) {
  const { token, operator } = React.useContext(AuthContext);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetch_ = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/v1${path}`, {
        headers: {
          Authorization: `Bearer ${token}`,
          "X-Station-ID": operator?.station_id || "STATION_001",
        },
      });
      if (!res.ok) throw new Error(`API error: ${res.status}`);
      const json = await res.json();
      setData(json);
      setError(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [path, token, operator]);

  useEffect(() => {
    fetch_();
    const t = setInterval(fetch_, interval);
    return () => clearInterval(t);
  }, [fetch_, interval]);

  return { data, loading, error, refetch: fetch_ };
}

export default function Dashboard() {
  const { operator } = React.useContext(AuthContext);
  const { data: telemetry, loading: telLoading } = useApi("/dashboard/telemetry", 8000);
  const { data: summary, loading: sumLoading } = useApi("/election/summary", 8000);
  const { data: logs, loading: logsLoading } = useApi("/verification/logs?limit=30", 12000);

  const [activityHistory, setActivityHistory] = useState([]);

  // Build rolling activity chart data
  useEffect(() => {
    if (!telemetry) return;
    const stats = telemetry.stats || {};
    setActivityHistory(prev => {
      const newPoint = {
        time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        approved: stats.APPROVED?.count || 0,
        rejected: (stats.REJECTED?.count || 0) + (stats.SPOOF_DETECTED?.count || 0),
        already_voted: stats.ALREADY_VOTED?.count || 0,
      };
      const updated = [...prev, newPoint].slice(-20);
      return updated;
    });
  }, [telemetry]);

  const stats = telemetry?.stats || {};
  const pieData = Object.entries(stats).map(([k, v]) => ({ name: k, value: v.count }));

  return (
    <div className="p-4 lg:p-6 max-w-7xl mx-auto animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-white">Administrator Dashboard</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Station: {operator?.station_id || "All Stations"} · Auto-refresh: 8s
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="led led-green" />
          <span className="text-xs text-vv-green-light font-mono">LIVE</span>
        </div>
      </div>

      {/* Turnout KPIs */}
      {!sumLoading && summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
          <KpiCard
            label="Total Registered"
            value={summary.total_voters?.toLocaleString()}
            icon="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z"
            color="text-vv-blue-light"
          />
          <KpiCard
            label="Votes Cast"
            value={summary.votes_cast?.toLocaleString()}
            icon="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"
            color="text-vv-green-light"
          />
          <KpiCard
            label="Turnout"
            value={`${summary.turnout_percent}%`}
            icon="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"
            color="text-vv-amber-light"
          />
          <KpiCard
            label="Avg Pipeline"
            value={`${Math.round(summary.avg_processing_ms)}ms`}
            icon="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
            color={summary.avg_processing_ms <= 2500 ? "text-vv-green-light" : "text-vv-red-light"}
          />
        </div>
      )}

      {/* Charts grid */}
      <div className="grid lg:grid-cols-3 gap-6 mb-6">
        {/* Activity area chart */}
        <div className="lg:col-span-2 bg-vv-surface-800 rounded-xl border border-slate-700 p-4">
          <h3 className="text-sm font-semibold text-white mb-4">Verification Activity (Rolling)</h3>
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={activityHistory} margin={{ top: 5, right: 10, bottom: 0, left: -20 }}>
              <defs>
                <linearGradient id="colApproved" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#22c55e" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="colRejected" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
              <XAxis dataKey="time" tick={{ fill: "#64748b", fontSize: 10 }} />
              <YAxis tick={{ fill: "#64748b", fontSize: 10 }} />
              <Tooltip
                contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: "#f1f5f9" }}
              />
              <Area type="monotone" dataKey="approved" stroke="#22c55e" fill="url(#colApproved)" strokeWidth={2} name="Approved" />
              <Area type="monotone" dataKey="rejected" stroke="#ef4444" fill="url(#colRejected)" strokeWidth={2} name="Rejected/Spoof" />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* Pie chart */}
        <div className="bg-vv-surface-800 rounded-xl border border-slate-700 p-4">
          <h3 className="text-sm font-semibold text-white mb-4">Results Breakdown</h3>
          {pieData.length > 0 ? (
            <>
              <ResponsiveContainer width="100%" height={160}>
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={70}
                    paddingAngle={3}
                    dataKey="value"
                  >
                    {pieData.map((entry, index) => (
                      <Cell key={entry.name} fill={RESULT_COLORS[entry.name] || PIE_COLORS[index % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: 8, fontSize: 11 }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-1.5 mt-2">
                {pieData.map((entry, i) => (
                  <div key={entry.name} className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <div className="w-2.5 h-2.5 rounded-sm" style={{ background: RESULT_COLORS[entry.name] || PIE_COLORS[i % PIE_COLORS.length] }} />
                      <span className="text-slate-400">{entry.name.replace("_", " ")}</span>
                    </div>
                    <span className="text-white font-mono">{entry.value}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-40 text-slate-500 text-sm">No data yet</div>
          )}
        </div>
      </div>

      {/* Recent activity log */}
      <div className="bg-vv-surface-800 rounded-xl border border-slate-700 p-4">
        <h3 className="text-sm font-semibold text-white mb-4">Recent Verification Log</h3>
        {logsLoading ? (
          <div className="flex items-center gap-2 text-slate-500 text-sm py-4">
            <div className="w-4 h-4 border border-slate-600 border-t-transparent rounded-full animate-spin" />
            Loading logs…
          </div>
        ) : logs?.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-700">
                  {["Session ID", "Result", "Liveness", "Face Match", "Time (ms)", "Mode", "Timestamp"].map(h => (
                    <th key={h} className="text-left py-2 px-3 text-slate-500 font-medium">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {logs.map((log, i) => (
                  <tr key={log.id || i} className="border-b border-slate-800 hover:bg-slate-800/50 transition-colors">
                    <td className="py-2 px-3 font-mono text-slate-400">{log.session_id?.slice(0, 8).toUpperCase() || "—"}</td>
                    <td className="py-2 px-3">
                      <span className="font-bold font-mono" style={{ color: RESULT_COLORS[log.result] || "#64748b" }}>
                        {log.result || "—"}
                      </span>
                    </td>
                    <td className="py-2 px-3">
                      <span className={log.liveness_passed ? "text-vv-green-light" : "text-vv-red-light"}>
                        {log.liveness_passed ? "PASS" : "FAIL"}
                      </span>
                    </td>
                    <td className="py-2 px-3">
                      {log.face_match_passed !== null ? (
                        <span className={log.face_match_passed ? "text-vv-green-light" : "text-vv-red-light"}>
                          {log.face_match_passed ? "PASS" : "FAIL"}
                        </span>
                      ) : "—"}
                    </td>
                    <td className="py-2 px-3 font-mono text-slate-400">{log.processing_ms ?? "—"}</td>
                    <td className="py-2 px-3 text-slate-400">{log.mode || "—"}</td>
                    <td className="py-2 px-3 text-slate-500">{log.created_at ? new Date(log.created_at).toLocaleTimeString() : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-slate-500 text-sm py-4 text-center">No verifications logged yet</p>
        )}
      </div>
    </div>
  );
}

function KpiCard({ label, value, icon, color }) {
  return (
    <div className="bg-vv-surface-800 rounded-xl border border-slate-700 p-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs text-slate-500">{label}</p>
          <p className={`text-2xl font-bold font-mono mt-1 ${color}`}>{value ?? "—"}</p>
        </div>
        <div className="bg-slate-700/50 p-2 rounded-lg">
          <svg className="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d={icon} />
          </svg>
        </div>
      </div>
    </div>
  );
}
