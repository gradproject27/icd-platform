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
