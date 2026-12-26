import { useState } from "react";

import {
  RefreshCw,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";

import { opsApi } from "../api/ops";

import { useOpsQuery } from "../hooks/useOpsQuery";

import StatusBadge from "../components/StatusBadge";

import {
  LoadingState,
  ErrorState,
  EmptyState,
} from "../components/Feedback";

import {
  formatDate,
  formatNumber,
  formatReason,
} from "../lib/format";

const PAGE_SIZE = 20;

export default function NdrQueuePage() {
  const [page, setPage] = useState(1);

  const query = useOpsQuery(
    ["ops", "ndrs", page],
    (token, signal) =>
      opsApi.getNdrs(
        token,
        {
          page,
          per_page: PAGE_SIZE,
        },
        signal
      )
  );

  const data = query.data;

  const totalPages = Math.max(
    1,
    Math.ceil(
      (data?.total || 0) / PAGE_SIZE
    )
  );

  return (
    <section>
      <div className="page-heading">
        <div>
          <h1>NDR queue</h1>

          <p>
            Review failed shipments and their recovery
            status.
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

      {!data && query.isPending && (
        <LoadingState
          message="Loading NDR cases..."
        />
      )}

      {!data && query.isError && (
        <ErrorState
          message={query.error.message}
          onRetry={() => query.refetch()}
        />
      )}

      {data && (
        <article className="panel queue-panel">
          <div className="table-heading">
            <strong>
              {formatNumber(data.total)} NDR cases
            </strong>

            <span className="muted">
              Page {page} of {totalPages}
            </span>
          </div>

          {query.isError && (
            <div
              className="error-banner"
              role="alert"
            >
              Refresh failed. Showing previously loaded
              records.
            </div>
          )}

          {data.items.length === 0 ? (
            <EmptyState
              message="No NDR cases on this page."
            />
          ) : (
            <div className="table-scroll">
              <table className="ndr-table">
                <thead>
                  <tr>
                    <th>AWB</th>
                    <th>Brand</th>
                    <th>Failure reason</th>
                    <th>Attempt</th>
                    <th>Last attempt</th>
                    <th>Conversation status</th>
                  </tr>
                </thead>

                <tbody>
                  {data.items.map((ndr) => (
                    <tr key={ndr.ndr_event_id}>
                      <td className="awb-cell">
                        {ndr.awb}
                      </td>

                      <td>{ndr.brand}</td>

                      <td>
                        {formatReason(ndr.reason_code)}
                      </td>

                      <td>{ndr.attempt_no}</td>

                      <td>
                        {formatDate(ndr.attempted_at)}
                      </td>

                      <td>
                        <StatusBadge
                          status={
                            ndr.conversation_status
                          }
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="pagination">
            <button
              className="btn btn-secondary"
              disabled={page <= 1}
              onClick={() =>
                setPage((previous) => previous - 1)
              }
            >
              <ChevronLeft size={17} />
              Previous
            </button>

            <span>
              {page} / {totalPages}
            </span>

            <button
              className="btn btn-secondary"
              disabled={page >= totalPages}
              onClick={() =>
                setPage((previous) => previous + 1)
              }
            >
              Next
              <ChevronRight size={17} />
            </button>
          </div>
        </article>
      )}
    </section>
  );
}