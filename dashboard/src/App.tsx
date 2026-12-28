import { Link, NavLink, Route, Routes } from "react-router";
import { signOut } from "./auth";
import { SignedIn } from "./components/SignedIn";
import { useHandler } from "./handler";
import { ClaimPage } from "./pages/ClaimPage";
import { ConfigurationPage } from "./pages/ConfigurationPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { QueuePage } from "./pages/QueuePage";
import { ScoreboardPage } from "./pages/ScoreboardPage";
import { SettingsPage } from "./pages/SettingsPage";
import { VersionPage } from "./pages/VersionPage";

export function App() {
  return (
    <SignedIn>
      <Dashboard />
    </SignedIn>
  );
}

function Dashboard() {
  const handler = useHandler();
  return (
    <>
      <header className="header">
        <Link to="/" className="brand">
          UnderCover <span className="tagline">claims platform</span>
        </Link>
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>
            Queue
          </NavLink>
          <NavLink to="/scoreboard">Scoreboard</NavLink>
          <NavLink to="/configuration">Configuration</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <div className="account">
          <span>
            {handler.name}
            <span className="muted small account-role">{handler.role}</span>
          </span>
          <button
            type="button"
            className="button secondary"
            onClick={() => void signOut()}
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<QueuePage />} />
          <Route path="/claims/:claimId" element={<ClaimPage />} />
          <Route path="/scoreboard" element={<ScoreboardPage />} />
          <Route path="/scoreboard/:runId" element={<EvaluationPage />} />
          <Route path="/configuration" element={<ConfigurationPage />} />
          <Route path="/configuration/:version" element={<VersionPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<p className="message">Page not found</p>} />
        </Routes>
      </main>
    </>
  );
}
