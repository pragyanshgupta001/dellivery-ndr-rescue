import { ShieldCheck } from "lucide-react";

import {
  formatAction,
  formatDate,
} from "../../lib/format";

import StatusBadge from "../StatusBadge";

import { EmptyState } from "../Feedback";

export default function TmsActionList({
  actions = [],
}) {
  return (
    <article className="panel">
      <div className="panel-heading">
        <h2>TMS actions</h2>
        <ShieldCheck size={20} />
      </div>

      {actions.length === 0 ? (
        <EmptyState
          message="No TMS write-back actions yet."
        />
      ) : (
        <div className="action-list">
          {actions.map((action) => (
            <div
              key={action.proposal_version}
              className="action-record"
            >
              <div className="action-record-header">
                <strong>
                  {formatAction(action.action_type)}
                </strong>

                <StatusBadge status={action.status} />
              </div>

              <dl className="action-details">
                <div>
                  <dt>Proposal version</dt>
                  <dd>{action.proposal_version}</dd>
                </div>

                <div>
                  <dt>Execution attempts</dt>
                  <dd>{action.attempts}</dd>
                </div>

                <div>
                  <dt>Completed at</dt>
                  <dd>
                    {formatDate(action.completed_at)}
                  </dd>
                </div>
              </dl>

              {action.status === "UNKNOWN" && (
                <div className="warning-banner">
                  The TMS outcome is uncertain. Do not
                  submit a different shipment action until
                  the original action is reconciled.
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </article>
  );
}