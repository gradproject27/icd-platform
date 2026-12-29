import { Link } from "react-router";
import type { Campaign } from "../api/c1";
import { getCampaigns } from "../api/console";
import { counted } from "../components/count";
import { IconCampaigns } from "../components/icons";
import { Card, Empty, Loaded, PageHeader, Stat, StatRow } from "../components/Page";
import { RiskChip } from "../components/RiskChip";
import { StatusChip } from "../components/StatusChip";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { ENTITY_LABELS, PAGE_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

export function CampaignsPage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getCampaigns({ hours }, signal), "the campaigns", String(hours));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.campaigns} actions={<Link className="button" to="/graph">Attack graph</Link>}>
        Incidents that share an attacker address, or an account on several hosts. {label}. A shared value is a lead, not a proof that one person is behind them.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the campaigns">
        {({ items, incidents, ignored }) => (
          <>
            <StatRow>
              <Stat label="Campaigns" value={items.length} tone="accent" />
              <Stat label="Incidents in them" value={items.reduce((sum, item) => sum + item.incidents.length, 0)} note={`of ${counted(incidents, "incident")}`} />
              <Stat label="Values left out" value={ignored.length} note="In too many incidents to mean anything" />
            </StatRow>
            {items.length === 0 && <Empty title="No incidents belong together" icon={<IconCampaigns />}>No suspicious address or account appears in more than one incident of this time range.</Empty>}
            {items.map((campaign) => <CampaignCard key={campaign.campaign_id} campaign={campaign} />)}
            {ignored.length > 0 && (
              <p className="muted">
                Not used to join incidents, because too many incidents hold them: {ignored.map((entity) => `${entity.value} (${entity.incidents})`).join(", ")}.
              </p>
            )}
          </>
        )}
      </Loaded>
    </section>
  );
}

function CampaignCard({ campaign }: { campaign: Campaign }) {
  const lead = campaign.shared[0];
  return (
    <Card
      title={lead ? `${ENTITY_LABELS[lead.kind]} ${lead.value}` : campaign.campaign_id}
      note={`${counted(campaign.incidents.length, "incident")}, ${formatLocalDateTime(campaign.first_event_at)} to ${formatLocalDateTime(campaign.last_event_at)}`}
    >
      <dl className="facts">
        <dt>They share</dt>
        <dd>{campaign.shared.map((entity) => `${entity.value} (${counted(entity.incidents, "incident")})`).join(", ")}</dd>
        <dt>Targets</dt>
        <dd className="mono">{campaign.targets.join(", ") || "—"}</dd>
      </dl>
      <ol className="chain" aria-label="Incidents, oldest first">
        {campaign.incidents.map((incident) => (
          <li key={incident.incident_id}>
            <time dateTime={incident.first_event_at}>{formatLocalDateTime(incident.first_event_at)}</time>
            <Link to={`/incidents/${encodeURIComponent(incident.incident_id)}`}>{incident.incident_type ?? "Not classified"}</Link>
            <RiskChip risk={incident.level && incident.score !== null ? { level: incident.level, score: incident.score } : null} />
            <StatusChip status={incident.status} />
            <span className="mono muted">{incident.incident_id}</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}
