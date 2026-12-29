import { Link } from "react-router";
import { getTeam } from "../api/console";
import { DataTable } from "../components/DataTable";
import { Card, Empty, Loaded, PageHeader, Stat, StatRow } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

export function TeamPage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getTeam({ hours }, signal), "the workload", String(hours));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.team}>Who carries which work. {label}. Use it to share work out, not to rank people.</PageHeader>
      <Loaded load={load} reload={reload} what="the workload">
        {({ members, without_owner }) => {
          const sum = (key: "open" | "overdue") => members.reduce((total, member) => total + member[key], 0);
          return (
            <>
              <StatRow>
                <Stat label="Open and owned" value={sum("open")} note="Incidents with an owner" tone="accent" />
                <Stat label="Nobody's yet" value={without_owner} note="Open incidents without an owner" to="/cases?view=unassigned" tone="warn" />
                <Stat label="Overdue" value={sum("overdue")} note="Past the target of their risk level" to="/sla" tone="bad" />
              </StatRow>
              <Card title="People">
                {members.length === 0 ? (
                  <Empty title="Nobody works on an incident yet">An incident gets an owner on the <Link to="/cases">Cases</Link> page.</Empty>
                ) : (
                  <DataTable
                    caption="Workload by person"
                    rows={members}
                    rowKey={(member) => member.user}
                    columns={[
                      { key: "user", header: "Person", rowHeader: true, renderCell: (member) => <span className="mono">{member.user}</span> },
                      ...(["open", "overdue", "decided", "verdicts", "notes"] as const).map((key) => ({
                        key,
                        header: { open: "Open now", overdue: "Overdue now", decided: "Decisions", verdicts: "Verdicts", notes: "Notes" }[key],
                        renderCell: (member: (typeof members)[number]) => <span className="num">{member[key]}</span>,
                      })),
                    ]}
                  />
                )}
              </Card>
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
