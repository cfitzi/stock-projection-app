import type { ReactElement, ReactNode } from "react";

interface Props {
  /** Which of the two main screens is showing. */
  screen: "attention" | "explore";
  /** How many items need attention; `null` until known. */
  attention: number | null;
  onNavigate: (screen: "attention" | "explore") => void;
  email: string;
  /** Search and data freshness, composed by the app shell. */
  children: ReactNode;
}

function initials(email: string): string {
  const name = email.split("@")[0] ?? "";
  const parts = name.split(/[._-]/).filter(Boolean);
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

/** The bar across the top: product name, the two screens, search, freshness, who is signed in. */
export function TopBar({ screen, attention, onNavigate, email, children }: Props): ReactElement {
  return (
    <header className="top">
      <div className="wrap">
        <div className="brand">
          <div
            className="logo-slot"
            title="Logotype slot: place the approved logotype from the Brand portal"
          >
            logo
          </div>
          <div>
            <b>Stock Projection</b>
            <small>Supply Chain Control Tower</small>
          </div>
        </div>
        <nav className="nav" aria-label="Screens">
          <button
            type="button"
            aria-current={screen === "attention" ? "page" : undefined}
            onClick={() => {
              onNavigate("attention");
            }}
          >
            Needs attention {attention !== null && <span className="count">{attention}</span>}
          </button>
          <button
            type="button"
            aria-current={screen === "explore" ? "page" : undefined}
            onClick={() => {
              onNavigate("explore");
            }}
          >
            Explore all
          </button>
        </nav>
        <div className="top-right">
          {children}
          <div className="avatar" title={`Signed in as ${email}`}>
            {initials(email)}
          </div>
        </div>
      </div>
    </header>
  );
}
