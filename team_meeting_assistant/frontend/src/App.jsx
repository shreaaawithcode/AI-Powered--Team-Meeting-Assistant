import { Link, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import Projects from "./pages/Projects";
import ProjectDetail from "./pages/ProjectDetail";
import MeetingRoom from "./pages/MeetingRoom";
import Team from "./pages/Team";
import Tasks from "./pages/Tasks";
import Blockers from "./pages/Blockers";
import MeetingHistory from "./pages/MeetingHistory";
import Insights from "./pages/Insights";
import Analytics from "./pages/Analytics";
import SettingsPage from "./pages/Settings";

function NotFound() {
  return (
    <div className="py-20 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <p className="mt-1 text-sm text-muted">Check the address, or go back to the dashboard.</p>
      <Link className="btn-primary mt-4" to="/">Go to dashboard</Link>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="projects" element={<Projects />} />
        <Route path="projects/:name" element={<ProjectDetail />} />
        <Route path="meeting" element={<MeetingRoom />} />
        <Route path="meeting/:id" element={<MeetingRoom />} />
        <Route path="team" element={<Team />} />
        <Route path="tasks" element={<Tasks />} />
        <Route path="blockers" element={<Blockers />} />
        <Route path="history" element={<MeetingHistory />} />
        <Route path="history/:id" element={<MeetingHistory />} />
        <Route path="insights" element={<Insights />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
