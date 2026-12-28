import { Link, NavLink, Route, Routes, useLocation } from "react-router";
import { signOut } from "./auth";
import { NotFound } from "./components/NotFound";
import { SignedIn } from "./components/SignedIn";
import { useHandler } from "./handler";
import { ClaimPage } from "./pages/ClaimPage";
import { ConfigurationPage } from "./pages/ConfigurationPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { ImprovementPage } from "./pages/ImprovementPage";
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
  const area = claimArea(useLocation().pathname);
  return (
    <>
      <header className="header">
        <Link to="/" className="brand">
          UnderCover <span className="tagline">claims platform</span>
        </Link>
        <nav className="nav" aria-label="Main">
          <NavLink
            to="/"
            end
            className={({ isActive }) =>
              isActive || area === "queue" ? "active" : ""
            }
          >
            Queue
          </NavLink>
          <NavLink
            to="/scoreboard"
            className={({ isActive }) =>
              isActive || area === "scoreboard" ? "active" : ""
            }
          >
            Scoreboard
          </NavLink>
          <NavLink to="/configuration">Configuration</NavLink>
          <NavLink to="/improvement">Improvement</NavLink>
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
          <Route path="/improvement" element={<ImprovementPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route
            path="*"
            element={
              <NotFound what="Page" parent={{ to: "/", name: "the queue" }} />
            }
          />
        </Routes>
      </main>
    </>
  );
}

// Where a claim's page belongs in the navigation: a claim in the queue, and an
// evaluation's copy, such as CLM-1002-8, on the scoreboard.
function claimArea(path: string): "queue" | "scoreboard" | undefined {
  if (!path.startsWith("/claims/")) return undefined;
  return /-\d+-\d+$/.test(path) ? "scoreboard" : "queue";
}
