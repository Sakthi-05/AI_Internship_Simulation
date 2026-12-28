import { Routes, Route } from "react-router-dom";
import Layout from "./components/Layout";
import RequireSimulation from "./components/RequireSimulation";
import Onboarding from "./pages/Onboarding";
import Internships from "./pages/Internships";
import Dashboard from "./pages/Dashboard";
import Board from "./pages/Board";
import Chat from "./pages/Chat";
import Timeline from "./pages/Timeline";
import SimulationWorkspace from "./pages/SimulationWorkspace";
import Intelligence from "./pages/Intelligence";
import Admin from "./pages/Admin";
import RequireAdmin from "./components/RequireAdmin";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Onboarding />} />
      <Route path="/login" element={<Onboarding />} />
      <Route path="/register" element={<Onboarding />} />
      <Route path="/internships" element={<Internships />} />
      <Route path="/admin/:section?/:studentId?/:tab?" element={<RequireAdmin><Admin /></RequireAdmin>} />
      <Route
        element={
          <RequireSimulation>
            <Layout />
          </RequireSimulation>
        }
      >
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/board" element={<Board />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/timeline" element={<Timeline />} />
        <Route path="/intelligence" element={<Intelligence />} />
        <Route path="/simulation" element={<SimulationWorkspace />} />
      </Route>
    </Routes>
  );
}
