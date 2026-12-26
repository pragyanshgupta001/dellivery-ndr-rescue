import {
  Link,
  useSearchParams,
} from "react-router-dom";

import {
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  MessageSquare,
  History,
} from "lucide-react";

import { opsApi } from "../api/ops";
import { useOpsQuery } from "../hooks/useOpsQuery";

import NdrFilters from "../components/ops/NdrFilters";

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
  const [searchParams, setSearchParams] =
    useSearchParams();

  const rawPage = Number(
    searchParams.get("page") || 1
  );

  const page =
    Number.isInteger(rawPage) && rawPage > 0
      ? Math.min(rawPage, 10000)
      : 1;

  const filters = {
    q: searchParams.get("q") || "",
    brand: searchParams.get("brand") || "",
    status: searchParams.get("status") || "",
    reason_code:
      searchParams.get("reason_code") || "",
  };

  const filterKey = JSON.stringify(filters);

  const query = useOpsQuery(
    ["ops", "ndrs", page, filters],

    (token, signal) =>
      opsApi.getNdrs(
        token,
        {
          page,
          per_page: PAGE_SIZE,
          ...filters,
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

  const queryString = searchParams.toString();

  const returnTo = queryString
    ? `/ops/ndrs?${queryString}`
    : "/ops/ndrs";

  function applyFilters(values) {
    const params = new URLSearchParams();

    Object.entries(values).forEach(([key, value]) => {
      if (value) {
        params.set(key, value);
      }
    });

    // Applying new filters resets pagination.
    setSearchParams(params);
  }

  function resetFilters() {
    setSearchParams({});
  }

  function changePage(nextPage) {
    const params = new URLSearchParams(
      searchParams
    );

    if (nextPage <= 1) {
      params.delete("page");
    } else {
      params.set("page", String(nextPage));
    }

    setSearchParams(params);
  }

  return (
    <section>
      <div className="page-heading">
        <div>
          <h1>NDR queue</h1>

          <p>
            Monitor failed shipments and manage customer
            recovery conversations.
          </p>
        </div>

        <button
          className="btn btn-secondary"
          onClick={() => query.refetch()}
          disabled={query.isFetching}
        >
          <RefreshCw
            size={17}
            className={query.isFetching ? "spin" : ""}
          />

          Refresh
        </button>
      </div>

      <NdrFilters
        key={filterKey}
        values={filters}
        onApply={applyFilters}
        onReset={resetFilters}
      />

      {!data && query.isPending && (
        <LoadingState message="Loading NDR cases..." />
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
              {formatNumber(data.total)} matching cases
            </strong>

            <span className="muted">
              Page {page} of {totalPages}
            </span>
          </div>

          {query.isError && (
            <div className="error-banner" role="alert">
              Refresh failed. Showing previously loaded
              records.
            </div>
          )}

          {data.items.length === 0 ? (
            <EmptyState
              message="No NDR cases match your filters."
            />
          ) : (
            <div className="table-scroll">
              <table className="ndr-table">
                <thead>
                  <tr>
                    <th>Shipment</th>
                    <th>Failure reason</th>
                    <th>Attempt</th>
                    <th>Attempted at</th>
                    <th>Conversation status</th>
                    <th>Actions</th>
                  </tr>
                </thead>

                <tbody>
                  {data.items.map((ndr) => (
                    <tr key={ndr.ndr_event_id}>
                      <td>
                        <div className="awb-cell">
                          {ndr.awb}
                        </div>

                        <span className="muted">
                          {ndr.brand}
                        </span>
                      </td>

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

                      <td>
                        <div className="table-actions">
                          {ndr.conversation_id && (
                            <Link
                              className="icon-button"
                              aria-label={`Open conversation for ${ndr.awb}`}
                              title="View conversation"
                              to={
                                `/ops/conversations/${ndr.conversation_id}`
                              }
                              state={{ returnTo }}
                            >
                              <MessageSquare size={18} />
                            </Link>
                          )}

                          <Link
                            className="icon-button"
                            aria-label={`Open timeline for ${ndr.awb}`}
                            title="View shipment timeline"
                            to={
                              `/ops/shipments/${ndr.shipment_id}/timeline`
                            }
                            state={{
                              returnTo,
                              awb: ndr.awb,
                            }}
                          >
                            <History size={18} />
                          </Link>
                        </div>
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
              onClick={() => changePage(page - 1)}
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
              onClick={() => changePage(page + 1)}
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