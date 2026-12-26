import {
  Link,
  useParams,
  useLocation,
} from "react-router-dom";

import {
  ArrowLeft,
  RefreshCw,
} from "lucide-react";

import { opsApi } from "../api/ops";

import { useOpsQuery } from "../hooks/useOpsQuery";

import ShipmentTimeline
  from "../components/ops/ShipmentTimeline";

import {
  LoadingState,
  ErrorState,
} from "../components/Feedback";

export default function ShipmentTimelinePage() {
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
    ["ops", "timeline", id],

    (token, signal) =>
      opsApi.getTimeline(
        token,
        id,
        signal
      )
  );

  return (
    <section>
      <Link
        className="back-link"
        to={returnTo}
      >
        <ArrowLeft size={17} />
        Back to NDR queue
      </Link>

      <div className="page-heading">
        <div>
          <h1>Shipment timeline</h1>

          <p>
            {location.state?.awb
              ? `AWB ${location.state.awb}`
              : `Shipment reference: ${id}`}
          </p>
        </div>

        <button
          className="btn btn-secondary"
          disabled={query.isFetching}
          onClick={() => query.refetch()}
        >
          <RefreshCw
            size={17}
            className={
              query.isFetching ? "spin" : ""
            }
          />

          Refresh
        </button>
      </div>

      {!query.data && query.isPending && (
        <LoadingState
          message="Loading shipment timeline..."
        />
      )}

      {!query.data && query.isError && (
        <ErrorState
          message={query.error.message}
          onRetry={() => query.refetch()}
        />
      )}

      {query.data && (
        <>
          {query.isError && (
            <div className="error-banner" role="alert">
              Refresh failed. Showing the last
              successfully loaded timeline.
            </div>
          )}

          <ShipmentTimeline
            events={query.data}
          />
        </>
      )}
    </section>
  );
}