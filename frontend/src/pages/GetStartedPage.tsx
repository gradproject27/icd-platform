import { Link } from "react-router";
import { getSetup } from "../api/console";
import { Badge, Loaded, Meter, PageHeader } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";

export function GetStartedPage() {
  const { load, reload } = useLoad(getSetup, "the setup");
  return (
    <section>
      <PageHeader title={PAGE_LABELS.getStarted} actions={<button type="button" onClick={reload}>Check again</button>}>
        What this installation needs before it is useful. ICD checks each step itself, so nothing here is ticked by hand.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the setup">
        {({ steps }) => (
          <>
            <Meter label="Set up" part={steps.filter((step) => step.done).length} whole={steps.length} tone="ok" />
            <ol className="steps steps--cards">
              {steps.map((step, index) => (
                <li key={step.key} className={step.done ? "panel steps__done" : "panel"}>
                  <span className="steps__number" aria-hidden="true">{step.done ? "✓" : index + 1}</span>
                  <div>
                    <h2>{step.title}</h2>
                    <p>{step.detail}</p>
                  </div>
                  <Badge tone={step.done ? "ok" : "warn"}>{step.done ? "Done" : "Missing"}</Badge>
                  <Link className="button" to={step.page} aria-label={`Open: ${step.title}`}>Open</Link>
                </li>
              ))}
            </ol>
          </>
        )}
      </Loaded>
    </section>
  );
}
