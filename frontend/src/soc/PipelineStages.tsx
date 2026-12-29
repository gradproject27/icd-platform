import type { JobFigures } from "../api/c1";
import { durationText } from "../components/duration";
import { Badge, type Tone } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { JOB_KIND_LABELS } from "../labels";

/** What a stage's own jobs say about it. A stage without jobs is idle, not healthy. */
function stateOf(job: JobFigures): [tone: Tone, text: string] {
  if (job.failed > 0) return ["warn", "Had failures"];
  if (job.running > 0) return ["ok", "Working"];
  if (job.queued > 0) return ["warn", "Waiting"];
  return job.done > 0 ? ["ok", "Up to date"] : ["quiet", "Nothing to do"];
}

export function PipelineStages({ jobs }: { jobs: JobFigures[] }) {
  return (
    <ul className="stages">
      {jobs.map((job) => {
        const [tone, text] = stateOf(job);
        return (
          <li key={job.kind} className="stages__item">
            <h3>{JOB_KIND_LABELS[job.kind]}</h3>
            <Badge tone={tone}>{text}</Badge>
            <dl className="facts">
              <dt>Waiting</dt>
              <dd>{job.queued}</dd>
              <dt>Finished</dt>
              <dd>{job.done}</dd>
              <dt>Failed</dt>
              <dd>{job.failed}</dd>
              <dt>Median</dt>
              <dd>{durationText(job.median_seconds)}</dd>
              <dt>95% under</dt>
              <dd>{durationText(job.p95_seconds)}</dd>
            </dl>
            {job.oldest_queued_at && (
              <p className="card__note">
                Oldest waiting: <RelativeAbsoluteTime iso={job.oldest_queued_at} />
              </p>
            )}
          </li>
        );
      })}
    </ul>
  );
}
