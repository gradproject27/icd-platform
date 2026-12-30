/** CVSS says how bad a weakness is, EPSS how likely it is to be exploited. Neither changes a risk. */
export const ratings = ({ cvss, epss, epss_on }: { cvss: number | null; epss: number | null; epss_on: string | null }) =>
  [cvss !== null && `CVSS ${cvss.toFixed(1)}`, epss !== null && `EPSS ${(epss * 100).toFixed(epss < 0.1 ? 1 : 0)}%${epss_on ? ` (${epss_on})` : ""}`].filter(Boolean).join(", ");
