import { INCIDENT_SUBPAGE_LABELS, PAGE_LABELS } from "../labels";
import { pageOf } from "./navigation";

/** One breadcrumb. The last one is the current page and has no link. */
export type Crumb = { label: string; to?: string; mono?: boolean };

/** Lists whose rows open at /<list>/<id>. */
const WITH_DETAIL = new Set(["alerts", "playbooks", "rules"]);

const decode = (segment: string) => {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
};

/** Breadcrumbs for a route, built from the path alone (no data is read). */
export function breadcrumbsFor(pathname: string): Crumb[] {
  const [top, id, sub, ...rest] = pathname.split("/").filter(Boolean);
  if (top === undefined) return [];
  const topLabel = pageOf(pathname)?.label;
  if (topLabel === undefined) return [{ label: PAGE_LABELS.notFound }];
  if (id === undefined) return [{ label: topLabel }];
  if (WITH_DETAIL.has(top) && sub === undefined) {
    return [{ label: topLabel, to: `/${top}` }, { label: decode(id), mono: true }];
  }
  if (top !== "incidents" || rest.length > 0) return [{ label: PAGE_LABELS.notFound }];

  const incidentId = decode(id);
  const list: Crumb = { label: PAGE_LABELS.incidents, to: "/incidents" };
  if (sub === undefined) return [list, { label: incidentId, mono: true }];
  if (!Object.hasOwn(INCIDENT_SUBPAGE_LABELS, sub)) return [{ label: PAGE_LABELS.notFound }];
  return [
    list,
    { label: incidentId, to: `/incidents/${encodeURIComponent(incidentId)}`, mono: true },
    { label: INCIDENT_SUBPAGE_LABELS[sub as keyof typeof INCIDENT_SUBPAGE_LABELS] },
  ];
}
