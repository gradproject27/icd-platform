import type { ReactNode } from "react";

// ICD's own inline icon set (decision D4): 20 px grid, 1.6 px stroke, currentColor. Icons are
// always decorative (aria-hidden); the text next to them, or the control's name, carries meaning.

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      className="icon"
      viewBox="0 0 20 20"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

/** Four tiles of different heights: a summary board. */
export const IconOverview = () => (
  <Icon>
    <rect x="3" y="3" width="6" height="8" rx="1.2" />
    <rect x="11" y="3" width="6" height="5" rx="1.2" />
    <rect x="3" y="13" width="6" height="4" rx="1.2" />
    <rect x="11" y="10" width="6" height="7" rx="1.2" />
  </Icon>
);

/** A stack of cards with an alert mark: the incident queue. */
export const IconIncidents = () => (
  <Icon>
    <path d="M4 6.5h12M4 6.5v9a1.5 1.5 0 0 0 1.5 1.5h9A1.5 1.5 0 0 0 16 15.5v-9" />
    <path d="M6 3.5h8" />
    <path d="M10 9v3.2M10 14.6v.1" />
  </Icon>
);

/** A list with a tick: items to review. */
export const IconReview = () => (
  <Icon>
    <path d="M8.5 5h8M8.5 10h8M8.5 15h8" />
    <path d="M3 5.2l1.2 1.2L6.4 4M3 10.2l1.2 1.2L6.4 9" />
    <circle cx="4.6" cy="15" r="1.2" />
  </Icon>
);

/** Three linked nodes: entities and their relations. */
export const IconEntities = () => (
  <Icon>
    <circle cx="5" cy="6" r="2.2" />
    <circle cx="15" cy="5" r="2.2" />
    <circle cx="11" cy="15" r="2.2" />
    <path d="M7.1 6.6l5.7-1M6.3 7.9l3.6 5.2M14.3 7.1l-2.4 5.8" />
  </Icon>
);

/** An arrow into a tray: upload. */
export const IconUpload = () => (
  <Icon>
    <path d="M10 13V3.5M6.5 7L10 3.5 13.5 7" />
    <path d="M3.5 12.5v2.5A1.5 1.5 0 0 0 5 16.5h10a1.5 1.5 0 0 0 1.5-1.5v-2.5" />
  </Icon>
);

/** Three sliders: configuration. */
export const IconConfiguration = () => (
  <Icon>
    <path d="M4 5h12M4 10h12M4 15h12" />
    <circle cx="8" cy="5" r="1.7" fill="var(--surface)" />
    <circle cx="13" cy="10" r="1.7" fill="var(--surface)" />
    <circle cx="6.5" cy="15" r="1.7" fill="var(--surface)" />
  </Icon>
);

export const IconMenu = () => (
  <Icon>
    <path d="M3.5 5.5h13M3.5 10h13M3.5 14.5h13" />
  </Icon>
);

export const IconClose = () => (
  <Icon>
    <path d="M5 5l10 10M15 5L5 15" />
  </Icon>
);

/** Two chevrons pointing left; CSS turns them right when the sidebar is collapsed. */
export const IconCollapse = () => (
  <Icon>
    <path d="M10.5 5.5L6 10l4.5 4.5M15 5.5L10.5 10l4.5 4.5" />
  </Icon>
);

export const IconSearch = () => (
  <Icon>
    <circle cx="8.8" cy="8.8" r="5" />
    <path d="M12.6 12.6L16.5 16.5" />
  </Icon>
);

/** An outlined shield with a small play mark: a simulated response. */
export const IconSimulated = () => (
  <Icon>
    <path d="M10 2.8l5.8 2.2v4.6c0 3.6-2.5 6.3-5.8 7.6-3.3-1.3-5.8-4-5.8-7.6V5z" />
    <path d="M8.6 7.6v4.8l3.8-2.4z" />
  </Icon>
);

export const IconUser = () => (
  <Icon>
    <circle cx="10" cy="7" r="3.2" />
    <path d="M3.8 16.5c.9-2.8 3.3-4.3 6.2-4.3s5.3 1.5 6.2 4.3" />
  </Icon>
);

/** A server with a shield mark: what is protected. */
export const IconAssets = () => (
  <Icon>
    <rect x="3" y="3" width="14" height="6" rx="1.2" />
    <rect x="3" y="11" width="14" height="6" rx="1.2" />
    <path d="M6 6h.1M6 14h.1M9 6h5M9 14h5" />
  </Icon>
);

/** Linked rings: records that hold each other. */
export const IconAudit = () => (
  <Icon>
    <circle cx="7.2" cy="7.2" r="4" />
    <circle cx="12.8" cy="12.8" r="4" />
  </Icon>
);

/** A bell: something was found. */
export const IconAlerts = () => (
  <Icon>
    <path d="M10 3a4.6 4.6 0 0 0-4.6 4.6c0 4.2-1.6 5.6-1.6 5.6h12.4s-1.6-1.4-1.6-5.6A4.6 4.6 0 0 0 10 3z" />
    <path d="M8.4 16a1.8 1.8 0 0 0 3.2 0" />
  </Icon>
);

/** A folder with a person's mark: work that has an owner. */
export const IconCases = () => (
  <Icon>
    <path d="M3 6a1.4 1.4 0 0 1 1.4-1.4h3.4l1.6 2h6.2A1.4 1.4 0 0 1 17 8v6.6a1.4 1.4 0 0 1-1.4 1.4H4.4A1.4 1.4 0 0 1 3 14.6z" />
    <path d="M7.4 11.4l1.8 1.8 3.4-3.4" />
  </Icon>
);

/** A page of text with a spark: a written explanation by the model. */
export const IconAi = () => (
  <Icon>
    <path d="M11 3H5.4A1.4 1.4 0 0 0 4 4.4v11.2A1.4 1.4 0 0 0 5.4 17h9.2a1.4 1.4 0 0 0 1.4-1.4V10" />
    <path d="M7 10h4M7 13.4h6" />
    <path d="M14.8 2.6l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9z" />
  </Icon>
);

/** A magnifier over lines: what the rules look for. */
export const IconRules = () => (
  <Icon>
    <path d="M3.5 5h9M3.5 9h4.5M3.5 13h4" />
    <circle cx="12.4" cy="11.6" r="3.2" />
    <path d="M14.8 14l2.4 2.4" />
  </Icon>
);

/** Columns under a line: figures over time. */
export const IconChart = () => (
  <Icon>
    <path d="M4 16V11M8 16V7.5M12 16v-6M16 16V4" />
    <path d="M2.8 16.8h14.4" />
  </Icon>
);

/** A tray with a card in it: work that waits. */
export const IconQueue = () => (
  <Icon>
    <path d="M3 11.5l2-7h10l2 7v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
    <path d="M3 11.5h4l1 2h4l1-2h4" />
  </Icon>
);

/** Stacked folders: incidents that belong together. */
export const IconCampaigns = () => (
  <Icon>
    <path d="M5.5 5V4a1 1 0 0 1 1-1h3l1.5 1.8H16a1 1 0 0 1 1 1v6.4a1 1 0 0 1-1 1h-1" />
    <path d="M3 7.8a1 1 0 0 1 1-1h3l1.5 1.8H13a1 1 0 0 1 1 1V16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
  </Icon>
);

/** An arrow going back around a clock: run again over the past. */
export const IconHistory = () => (
  <Icon>
    <path d="M3.4 8a7 7 0 1 1-.4 2.6" />
    <path d="M3 4v4h4M10 6.5V10l2.5 1.6" />
  </Icon>
);

/** A grid with filled cells: coverage. */
export const IconMatrix = () => (
  <Icon>
    <rect x="3" y="3" width="14" height="14" rx="1.5" />
    <path d="M3 7.7h14M3 12.3h14M7.7 3v14M12.3 3v14" />
  </Icon>
);

/** Two sliders. */
export const IconTuning = () => (
  <Icon>
    <path d="M3 6.5h7M14 6.5h3M3 13.5h3M10 13.5h7" />
    <circle cx="12" cy="6.5" r="1.9" />
    <circle cx="8" cy="13.5" r="1.9" />
  </Icon>
);

/** A clock face. */
export const IconClock = () => (
  <Icon>
    <circle cx="10" cy="10" r="7" />
    <path d="M10 6v4.2l2.8 1.7" />
  </Icon>
);

/** A globe. */
export const IconGlobe = () => (
  <Icon>
    <circle cx="10" cy="10" r="7" />
    <path d="M3 10h14M10 3c2.2 2 3.2 4.4 3.2 7s-1 5-3.2 7c-2.2-2-3.2-4.4-3.2-7s1-5 3.2-7z" />
  </Icon>
);

/** A speech bubble with a spark. */
export const IconChat = () => (
  <Icon>
    <path d="M4 4h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H9l-4 3v-3H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z" />
    <path d="M10 6.4l.8 1.8 1.8.8-1.8.8-.8 1.8-.8-1.8-1.8-.8 1.8-.8z" />
  </Icon>
);

/** A compass: where to go next. */
export const IconCompass = () => (
  <Icon>
    <circle cx="10" cy="10" r="7" />
    <path d="M12.8 7.2l-1.6 4-4 1.6 1.6-4z" />
  </Icon>
);

/** A bug: a known weakness. */
export const IconWeakness = () => (
  <Icon>
    <rect x="6.5" y="7" width="7" height="9" rx="3.5" />
    <path d="M7.5 7a2.5 2.5 0 0 1 5 0M3.5 8.5l3 1.2M3.5 15.5l3-1.2M16.5 8.5l-3 1.2M16.5 15.5l-3-1.2M3 12h3.5M13.5 12H17" />
  </Icon>
);

/** Steps joined by a line. */
export const IconPlaybook = () => (
  <Icon>
    <rect x="3" y="3" width="5" height="4" rx="1" />
    <rect x="12" y="8" width="5" height="4" rx="1" />
    <rect x="3" y="13" width="5" height="4" rx="1" />
    <path d="M8 5h4.5a2 2 0 0 1 2 2v1M14.5 12v1a2 2 0 0 1-2 2H8" />
  </Icon>
);

/** A jar with a drop: bait. */
export const IconDecoy = () => (
  <Icon>
    <path d="M6 3.5h8M7 3.5V6L4.5 9v6.5a1.5 1.5 0 0 0 1.5 1.5h8a1.5 1.5 0 0 0 1.5-1.5V9L13 6V3.5" />
    <path d="M10 9.5c1.3 1.5 1.9 2.3 1.9 3.1a1.9 1.9 0 0 1-3.8 0c0-.8.6-1.6 1.9-3.1z" />
  </Icon>
);

/** A page with a tick: file integrity. */
export const IconFileCheck = () => (
  <Icon>
    <path d="M5 3h6.5L15.5 7v9a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" />
    <path d="M11.5 3v4h4M7.3 12l1.7 1.7 3.2-3.4" />
  </Icon>
);

/** A flag at the start of a track. */
export const IconStart = () => (
  <Icon>
    <path d="M5 17V3.5M5 4h9.5l-2 3 2 3H5" />
  </Icon>
);

/** Plug and socket. */
export const IconConnector = () => (
  <Icon>
    <path d="M7 3v3.5M13 3v3.5M5 6.5h10V9a5 5 0 0 1-10 0z" />
    <path d="M10 14v3" />
  </Icon>
);

/** Two people. */
export const IconTeam = () => (
  <Icon>
    <circle cx="7.5" cy="7" r="2.7" />
    <path d="M2.5 16c.4-2.8 2.3-4.3 5-4.3s4.6 1.5 5 4.3" />
    <path d="M12.5 4.6a2.7 2.7 0 0 1 0 4.9M14.5 12.2c1.7.6 2.7 1.9 3 3.8" />
  </Icon>
);

/** A shield with a tick. */
export const IconShield = () => (
  <Icon>
    <path d="M10 2.8l6 2.2v4.6c0 3.7-2.3 6.3-6 7.6-3.7-1.3-6-3.9-6-7.6V5z" />
    <path d="M7.3 10l1.9 1.9 3.5-3.7" />
  </Icon>
);

/** A page with columns on it. */
export const IconReport = () => (
  <Icon>
    <path d="M5 3h10a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" />
    <path d="M7.3 13.5v-2.5M10 13.5V7M12.7 13.5v-4" />
  </Icon>
);

/** A bell. */
export const IconBell = () => (
  <Icon>
    <path d="M10 3a4.5 4.5 0 0 1 4.5 4.5c0 4 1.5 5 1.5 5.7H4c0-.7 1.5-1.7 1.5-5.7A4.5 4.5 0 0 1 10 3z" />
    <path d="M8.3 15.5a1.8 1.8 0 0 0 3.4 0" />
  </Icon>
);
