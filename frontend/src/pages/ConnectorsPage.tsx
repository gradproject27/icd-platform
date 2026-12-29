import { useState } from "react";
import { Link } from "react-router";
import type { Connector, ConnectorCreated, ConnectorInput, DatasetSource } from "../api/c1";
import { createConnector, listConnectors, renewToken, switchConnector, testConnector } from "../api/console";
import { API_BASE_URL } from "../api/client";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { counted } from "../components/count";
import { IconConnector } from "../components/icons";
import { Badge, Card, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow, Switch, type Tone } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { DATASET_LABELS, LIVE_SOURCES, PAGE_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";

const KIND_TEXT: Record<Connector["kind"], string> = { push: "Receives logs", webhook: "Sends notifications" };

/** What the last delivery says. "Not used yet" is not the same as healthy. */
function healthOf(item: Connector): [Tone, string] {
  if (!item.enabled) return ["quiet", "Switched off"];
  if (item.last_error) return ["bad", "Last attempt failed"];
  return item.last_ok_at ? ["ok", "Working"] : ["warn", "Not used yet"];
}

export function ConnectorsPage() {
  const mayManage = can(useCurrentUser(), "connectors.manage");
  const { load, reload } = useLoad(listConnectors, "the connectors");
  const { busy, notice, run } = useAction();
  const [adding, setAdding] = useState<Connector["kind"] | null>(null);
  const [made, setMade] = useState<ConnectorCreated | null>(null);
  return (
    <section>
      <PageHeader
        title={PAGE_LABELS.connectors}
        actions={
          mayManage && (
            <>
              <button type="button" onClick={() => setAdding("webhook")}>Add a webhook</button>
              <button type="button" className="button--primary" onClick={() => setAdding("push")}>Add a log source</button>
            </>
          )
        }
      >
        Servers push their logs in; ICD sends notifications out. A connector can never change a system or start a response.
      </PageHeader>
      <NoticeLine notice={adding ? null : notice} />
      <Loaded load={load} reload={reload} what="the connectors">
        {({ items }) => (
          <>
            <StatRow>
              <Stat label="Connectors" value={items.length} tone="accent" />
              <Stat label="Working" value={items.filter((item) => healthOf(item)[1] === "Working").length} note="The last delivery succeeded" tone="ok" />
              <Stat label="Failing" value={items.filter((item) => healthOf(item)[0] === "bad").length} tone="bad" />
              <Stat label="Deliveries" value={items.reduce((sum, item) => sum + item.delivered, 0)} note="Files in and messages out" tone="violet" />
            </StatRow>
            {items.length === 0 ? (
              <Empty title="No connector yet" icon={<IconConnector />}>
                {mayManage ? "Add a log source to let a server send its log by itself, or a webhook for your team chat." : "A Platform Administrator adds them."} A single file can always go through <Link to="/upload">Upload</Link>.
              </Empty>
            ) : (
              <ul className="rule-list" aria-label="Connectors">
                {items.map((item) => {
                  const [tone, text] = healthOf(item);
                  return (
                    <li key={item.connector_id} className={item.enabled ? "rule-card" : "rule-card rule-card--off"}>
                      <div className="rule-card__main">
                        <h2>{item.name}</h2>
                        <p className="rule-card__facts">
                          <Badge tone={tone}>{text}</Badge> <Badge tone="accent">{KIND_TEXT[item.kind]}</Badge>{" "}
                          {item.dataset_id && <Badge>{DATASET_LABELS[item.dataset_id]}</Badge>} {item.source_host && <span className="mono">{item.source_host}</span>}
                          {item.target && <span className="mono break">{item.target}</span>}
                        </p>
                        <p className="card__note">
                          {counted(item.delivered, "delivery", "deliveries")}. {item.last_ok_at && <>Last success <RelativeAbsoluteTime iso={item.last_ok_at} />. </>}
                          {item.last_error && item.last_error_at && <>Last failure <RelativeAbsoluteTime iso={item.last_error_at} />: {item.last_error} </>}
                          {item.test_waiting && "A test message is waiting to be sent."}
                        </p>
                      </div>
                      {mayManage && (
                        <div className="rule-card__side">
                          {item.kind === "webhook" ? (
                            <button type="button" disabled={busy || !item.enabled} aria-label={`Send a test to ${item.name}`} onClick={() => void run(testConnector(item.connector_id), "The test message goes out within a few seconds. Refresh to see what came of it.", reload)}>Send a test</button>
                          ) : (
                            <button type="button" disabled={busy} aria-label={`New token for ${item.name}`} onClick={() => void run(renewToken(item.connector_id), "The old token no longer works.", (answer) => { setMade(answer); reload(); })}>New token</button>
                          )}
                          <Switch label={`${item.name} is switched on`} on={item.enabled} disabled={busy} onChange={(on) => void run(switchConnector(item.connector_id, on), `${item.name} is switched ${on ? "on" : "off"}.`, reload)} />
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            <p><button type="button" onClick={reload}>Refresh</button></p>
            <Card title="Other sources and tools">
              <p>
                ICD reads four live formats: {LIVE_SOURCES.map((key) => DATASET_LABELS[key]).join(", ")}. Firewalls, endpoint tools and cloud services are not connected directly; what
                Wazuh reports about them arrives through the Wazuh source.
              </p>
            </Card>
          </>
        )}
      </Loaded>
      {adding && (
        <Dialog title={adding === "push" ? "Add a log source" : "Add a webhook"} onClose={() => setAdding(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              const body: ConnectorInput =
                adding === "push"
                  ? { kind: "push", name: text("name"), dataset_id: text("dataset") as DatasetSource, source_host: text("host") || null }
                  : { kind: "webhook", name: text("name"), url: text("url"), format: text("format") as "json" | "text" };
              void run(createConnector(body), `${body.name} is added.`, (answer) => {
                setAdding(null);
                if (answer.token) setMade(answer);
                reload();
              });
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">Name<input name="name" maxLength={120} required autoFocus /></label>
            {adding === "push" ? (
              <>
                <label className="field">Kind of log<select name="dataset">{LIVE_SOURCES.map((key) => <option key={key} value={key}>{DATASET_LABELS[key]}</option>)}</select></label>
                <label className="field">Host name of the server<input name="host" className="mono" maxLength={253} placeholder="Needed when the log does not name its host" /></label>
              </>
            ) : (
              <>
                <label className="field">Address of the webhook<input name="url" type="url" className="mono" required maxLength={2000} /></label>
                <label className="field">Format<select name="format"><option value="text">Text message for a team chat</option><option value="json">JSON for another program</option></select></label>
                <p className="card__note">Notifications name the incident and what happened. They hold no log lines.</p>
              </>
            )}
            <button type="submit" className="button--primary" disabled={busy}>Add</button>
          </form>
        </Dialog>
      )}
      {made?.token && <TokenDialog made={made} token={made.token} onClose={() => setMade(null)} />}
    </section>
  );
}

function TokenDialog({ made, token, onClose }: { made: ConnectorCreated; token: string; onClose: () => void }) {
  const address = new URL(`${API_BASE_URL}/ingest/${made.connector.connector_id}`, window.location.origin).href;
  return (
    <Dialog title={`Token for ${made.connector.name}`} onClose={onClose} className="dialog--wide">
      <div className="stack">
        <p role="alert"><strong>Copy the token now.</strong> ICD keeps only a fingerprint of it and cannot show it again.</p>
        <pre className="code-block" aria-label="Token">{token}</pre>
        <h3>On the server</h3>
        <p>Save the token in a file that only root can read, for example <code>/etc/icd-token</code>. Then send the new lines of the log, for example every five minutes:</p>
        <pre className="code-block">{`curl --fail --data-binary @new-lines.log \\
  -H "Authorization: Bearer $(cat /etc/icd-token)" \\
  ${address}`}</pre>
        <p className="card__note">Send only lines that were not sent before. The token can do nothing but add logs of this kind.</p>
        <button type="button" className="button--primary" onClick={onClose}>I have copied it</button>
      </div>
    </Dialog>
  );
}
