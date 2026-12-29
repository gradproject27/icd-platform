import { useEffect } from "react";
import { Link } from "react-router";
import type { CopilotTurn } from "../api/c1";
import { askCopilot, getCopilot } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { IconChat } from "../components/icons";
import { Badge, Empty, Loaded, NoticeLine } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";

const POLL_MS = 2500;
const EXAMPLES = ["What happened first, and what followed?", "Which accounts did the attacker try?", "What evidence speaks against a real attack?"];

/** Questions about one incident. The server shows an answer only when every statement cites stored events. */
export function CopilotPanel({ incidentId }: { incidentId: string }) {
  const mayAsk = can(useCurrentUser(), "analysis.run");
  const { load, reload, setData } = useLoad((signal) => getCopilot(incidentId, signal), "the conversation", incidentId);
  const { busy, notice, run } = useAction();
  const waiting = load.kind === "ready" && load.data.items.some((turn) => turn.status === "waiting");
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(reload, POLL_MS);
    return () => window.clearInterval(timer);
    // `reload` is new on every render and always does the same.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waiting]);
  const ask = (question: string, done?: () => void) =>
    void run(askCopilot(incidentId, question), "Asked. The answer appears here.", (thread) => {
      setData(thread);
      done?.();
    });

  return (
    <Loaded load={load} reload={reload} what="the conversation">
      {({ items, available }) => (
        <div className="copilot">
          <div className="copilot__turns" role="log" aria-label="Conversation">
            {items.length === 0 && (
              <Empty title={available ? "Ask about this incident" : "No language model is configured"} icon={<IconChat />}>
                {available
                  ? "The answer uses only the stored evidence of this incident, and every statement names its events."
                  : "ICD detects, correlates and scores without one. An administrator connects a model with ICD_ANALYSIS_BACKEND=openai_http; until then nobody answers here."}
              </Empty>
            )}
            {items.map((turn) => <Turn key={turn.turn_id} turn={turn} incidentId={incidentId} />)}
          </div>
          <NoticeLine notice={notice} />
          {mayAsk && available && (
            <>
              {items.length === 0 && (
                <div className="chips" role="group" aria-label="Example questions">
                  {EXAMPLES.map((text) => <button key={text} type="button" className="chips__item" disabled={busy || waiting} onClick={() => ask(text)}>{text}</button>)}
                </div>
              )}
              <form
                className="copilot__form"
                onSubmit={(event) => {
                  event.preventDefault();
                  const form = event.currentTarget;
                  ask(formText(form)("question"), () => form.reset());
                }}
              >
                <label className="sr-only" htmlFor="copilot-question">Question</label>
                <textarea id="copilot-question" name="question" rows={2} minLength={3} maxLength={500} required placeholder="Ask about the evidence of this incident" />
                <button type="submit" className="button--primary" disabled={busy || waiting}>{waiting ? "Answering…" : "Ask"}</button>
              </form>
            </>
          )}
          {!mayAsk && <p className="muted">Only a Security Analyst or Security Manager can ask. You can read the conversation.</p>}
          <p className="card__note">The Copilot explains. It sets no risk score, approves nothing and starts no action.</p>
        </div>
      )}
    </Loaded>
  );
}

function Turn({ turn, incidentId }: { turn: CopilotTurn; incidentId: string }) {
  return (
    <article className="turn">
      <p className="turn__question">
        <strong>{turn.asked_by}</strong> <time className="muted" dateTime={turn.asked_at}>{formatLocalDateTime(turn.asked_at)}</time>
        <br />
        {turn.question}
      </p>
      {turn.status === "waiting" && <p className="turn__answer" role="status">Reading the evidence…</p>}
      {(turn.status === "refused" || turn.status === "failed") && (
        <p className="turn__answer turn__answer--bad">
          <Badge tone="warn">{turn.status === "refused" ? "Answer not shown" : "No answer"}</Badge> {turn.problem}
        </p>
      )}
      {turn.status === "answered" && (
        <div className="turn__answer">
          <ul>
            {turn.statements.map((statement, index) => (
              <li key={index}>
                {statement.text}{" "}
                <Badge tone={statement.basis === "evidence" ? "ok" : "quiet"}>{statement.basis === "evidence" ? "Evidence" : "Interpretation"}</Badge>{" "}
                <span className="turn__cites">
                  {statement.cited_event_ids.map((id, cited) => (
                    <Link key={id} to={`/incidents/${encodeURIComponent(incidentId)}#event-${encodeURIComponent(id)}`} title={id}>[{cited + 1}]</Link>
                  ))}
                </span>
              </li>
            ))}
          </ul>
          <p className="card__note">Written by {turn.model_id ?? "a model"}. Check the cited events before you rely on it.</p>
        </div>
      )}
    </article>
  );
}
