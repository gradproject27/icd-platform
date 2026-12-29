import { Link } from "react-router";
import type { Advice } from "../api/c1";
import { getAdvice } from "../api/console";
import { IconCompass } from "../components/icons";
import { Badge, Card, Empty, Loaded, PageHeader, type Tone } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";

const TONE: Record<Advice["severity"], [Tone, string]> = { high: ["bad", "Do this first"], medium: ["warn", "Do this soon"], low: ["quiet", "When there is time"] };

export function AdvisorPage() {
  const { load, reload } = useLoad(getAdvice, "the advice");
  return (
    <section>
      <PageHeader title={PAGE_LABELS.advisor} actions={<Link className="button" to="/coverage">MITRE coverage</Link>}>
        What ICD cannot see or judge yet, found by fixed checks of this installation. No model writes this list.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the advice">
        {({ items, checked }) => (
          <>
            {items.length === 0 && <Empty title="No gap was found" icon={<IconCompass />}>This covers only the checks listed below.</Empty>}
            <ul className="advice">
              {items.map((item) => (
                <li key={item.key} className="panel">
                  <div>
                    <Badge tone={TONE[item.severity][0]}>{TONE[item.severity][1]}</Badge>
                    <h2>{item.title}</h2>
                    <p>{item.detail}</p>
                  </div>
                  <Link className="button" to={item.page} aria-label={`Go there: ${item.title}`}>Go there</Link>
                </li>
              ))}
            </ul>
            <Card title="What was checked">
              <ul className="plain-list">{checked.map((text) => <li key={text}>{text}</li>)}</ul>
            </Card>
          </>
        )}
      </Loaded>
    </section>
  );
}
