import { Link } from "react-router-dom";

import {
  Package,
  MessageSquare,
  CircleCheck,
  TrendingUp,
  RefreshCw,
  ArrowRight,
  Clock,
  Headset,
} from "lucide-react";

import { opsApi } from "../api/ops";

import { useOpsQuery } from "../hooks/useOpsQuery";

import MetricCard from "../components/MetricCard";

import {
  LoadingState,
  ErrorState,
} from "../components/Feedback";

import {
  formatNumber,
  formatMinutes,
  formatDate,
} from "../lib/format";

export default function OverviewPage() {
  const query = useOpsQuery(
    ["ops", "metrics"],
    (token, signal) =>
      opsApi.getMetrics(token, signal)
  );

  const metrics = query.data;

  const recoveryRate = Math.min(
    100,
    Math.max(
      0,
      Number(metrics?.rescued_pct) || 0
    )
  );

  return (
    <section>
      <div className="page-heading">
        <div>
          <h1>Overview</h1>

          <p>
            Monitor delivery recovery and customer
            conversations.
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

      {!metrics && query.isPending && (
        <LoadingState />
      )}

      {!metrics && query.isError && (
        <ErrorState
          message={query.error.message}
          onRetry={() => query.refetch()}
        />
      )}

      {metrics && (
        <>
          <p className="refresh-caption">
            Last updated:{" "}
            {formatDate(query.dataUpdatedAt)}
          </p>

          {query.isError && (
            <div className="error-banner" role="alert">
              Refresh failed. Showing the last
              successfully loaded data.
            </div>
          )}

          <div className="metrics-grid">
            <MetricCard
              label="Total NDRs"
              value={formatNumber(metrics.total_ndrs)}
              icon={Package}
            />

            <MetricCard
              label="Contacted"
              value={formatNumber(metrics.contacted)}
              icon={MessageSquare}
              tone="blue"
            />

            <MetricCard
              label="Resolved"
              value={formatNumber(metrics.resolved)}
              icon={CircleCheck}
              tone="green"
            />

            <MetricCard
              label="Recovery rate"
              value={`${recoveryRate.toFixed(2)}%`}
              icon={TrendingUp}
              tone="green"
              description="Of contacted NDR cases"
            />
          </div>

          <div className="overview-grid">
            <article className="panel">
              <div className="panel-heading">
                <h2>Recovery performance</h2>

                <TrendingUp size={20} />
              </div>

              <div className="progress-label">
                <span>Confirmed recovery actions</span>

                <strong>
                  {formatNumber(metrics.rescued)}
                  {" / "}
                  {formatNumber(metrics.contacted)}
                </strong>
              </div>

              <div
                className="progress-track"
                role="progressbar"
                aria-label="Confirmed recovery rate"
                aria-valuenow={recoveryRate}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="progress-fill"
                  style={{
                    width: `${recoveryRate}%`,
                  }}
                />
              </div>

              <p className="muted">
                Successful TMS recovery actions, not
                verified final deliveries.
              </p>

              <div className="resolution-grid">
                <div>
                  <span>Median resolution time</span>

                  <strong>
                    {formatMinutes(
                      metrics.median_resolution_minutes
                    )}
                  </strong>
                </div>

                <div>
                  <span>Average resolution time</span>

                  <strong>
                    {formatMinutes(
                      metrics.average_resolution_minutes
                    )}
                  </strong>
                </div>
              </div>
            </article>

            <article className="panel">
              <div className="panel-heading">
                <h2>Needs attention</h2>
              </div>

              <div className="attention-item">
                <div className="metric-icon icon-amber">
                  <Clock size={20} />
                </div>

                <div className="attention-label">
                  <Link
                    className="attention-link"
                    to="/ops/ndrs?status=ACTION_PENDING"
                    >
                    Pending TMS actions
                    </Link>

                  <span>
                    Awaiting confirmed outcome
                  </span>
                </div>

                <strong>
                  {formatNumber(metrics.pending_actions)}
                </strong>
              </div>

              <div className="attention-item">
                <div className="metric-icon icon-amber">
                  <Headset size={20} />
                </div>

                <div className="attention-label">
                  <Link
                    className="attention-link"
                    to="/ops/ndrs?status=HANDOFF"
                    >
                    Human takeover
                    </Link>
                  <span>Requires operator supervision</span>
                </div>

                <strong>
                  {formatNumber(metrics.human_takeover)}
                </strong>
              </div>

              <Link
                to="/ops/ndrs"
                className="text-link"
              >
                View NDR queue
                <ArrowRight size={17} />
              </Link>
            </article>
          </div>
        </>
      )}
    </section>
  );
}