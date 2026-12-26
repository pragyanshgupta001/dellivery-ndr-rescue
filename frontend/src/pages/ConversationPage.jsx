import {
  Link,
  useParams,
  useLocation,
} from "react-router-dom";

import {
  ArrowLeft,
  RefreshCw,
  Package,
} from "lucide-react";

import { opsApi } from "../api/ops";
import { useOpsQuery } from "../hooks/useOpsQuery";

import StatusBadge from "../components/StatusBadge";

import {
  LoadingState,
  ErrorState,
} from "../components/Feedback";

import ConversationMessages
  from "../components/ops/ConversationMessages";

import ShipmentTimeline
  from "../components/ops/ShipmentTimeline";

import TmsActionList
  from "../components/ops/TmsActionList";

import OperatorControls
  from "../components/ops/OperatorControls";

import {
  formatDate,
  formatReason,
  formatLanguage,
  formatAction,
} from "../lib/format";

export default function ConversationPage() {
  const { id } = useParams();

  const location = useLocation();

  const previousPath = location.state?.returnTo;

  const returnTo =
    typeof previousPath === "string" &&
    (
      previousPath === "/ops/ndrs" ||
      previousPath.startsWith("/ops/ndrs?")
    )
      ? previousPath
      : "/ops/ndrs";

  const query = useOpsQuery(
    ["ops", "conversation", id],

    (token, signal) =>
      opsApi.getConversation(
        token,
        id,
        signal
      ),

    {
      refetchInterval: 5000,
    }
  );

  const conversation = query.data;

  return (
    <section>
      <Link
        className="back-link"
        to={returnTo}
      >
        <ArrowLeft size={17} />
        Back to NDR queue
      </Link>

      {!conversation && query.isPending && (
        <LoadingState
          message="Loading conversation..."
        />
      )}

      {!conversation && query.isError && (
        <ErrorState
          message={query.error.message}
          onRetry={() => query.refetch()}
        />
      )}

      {conversation && (
        <>
          <div className="page-heading">
            <div>
              <div className="conversation-heading">
                <Package size={24} />

                <h1>{conversation.awb}</h1>

                <StatusBadge
                  status={conversation.status}
                />
              </div>

              <p>
                {conversation.brand}
                {" · "}
                {formatReason(
                  conversation.reason_code
                )}
              </p>
            </div>

            <button
              className="btn btn-secondary"
              onClick={() => query.refetch()}
              disabled={query.isFetching}
            >
              <RefreshCw
                size={17}
                className={
                  query.isFetching
                    ? "spin"
                    : ""
                }
              />

              Refresh
            </button>
          </div>

          {query.isError && (
            <div className="error-banner" role="alert">
              Unable to refresh this conversation.
              Operator actions are temporarily disabled
              until the latest state can be loaded.
            </div>
          )}

          <article className="panel conversation-summary">
            <dl className="summary-grid">
              <div>
                <dt>Language</dt>
                <dd>
                  {formatLanguage(
                    conversation.language
                  )}
                </dd>
              </div>

              <div>
                <dt>Current intent</dt>
                <dd>
                  {formatAction(
                    conversation.intent
                  )}
                </dd>
              </div>

              <div>
                <dt>Outcome</dt>
                <dd>
                  {formatAction(
                    conversation.outcome
                  )}
                </dd>
              </div>

              <div>
                <dt>Contacted at</dt>
                <dd>
                  {formatDate(
                    conversation.contacted_at
                  )}
                </dd>
              </div>

              <div>
                <dt>Resolved at</dt>
                <dd>
                  {formatDate(
                    conversation.resolved_at
                  )}
                </dd>
              </div>

              <div>
                <dt>Reminder sent</dt>
                <dd>
                  {conversation.reminder_sent
                    ? "Yes"
                    : "No"}
                </dd>
              </div>
            </dl>
          </article>

          <div className="conversation-layout">
            <div className="conversation-main">
              <ConversationMessages
                key={id}
                messages={conversation.messages}
              />

              <OperatorControls
                key={id}
                conversation={conversation}
                disabled={query.isError}
              />
            </div>

            <aside className="conversation-side">
              <TmsActionList
                actions={conversation.actions}
              />

              <ShipmentTimeline
                events={conversation.timeline}
              />
            </aside>
          </div>
        </>
      )}
    </section>
  );
}