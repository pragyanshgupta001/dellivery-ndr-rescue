import { useState } from "react";

import {
  Search,
  RotateCcw,
  Filter,
} from "lucide-react";

const statuses = [
  ["", "All statuses"],
  ["UNCONTACTED", "Not contacted"],
  ["ACTIVE", "Active"],
  ["AWAITING_CONFIRMATION", "Awaiting confirmation"],
  ["ACTION_PENDING", "TMS action pending"],
  ["HANDOFF", "Human takeover"],
  ["RESOLVED", "Resolved"],
  ["OPTED_OUT", "Opted out"],
  ["CLOSED", "Closed"],
];

const reasons = [
  ["", "All failure reasons"],
  ["CUSTOMER_NOT_REACHABLE", "Customer unreachable"],
  ["ADDRESS_ISSUE", "Address issue"],
  ["FUTURE_DELIVERY_REQUESTED", "Future delivery requested"],
  ["CUSTOMER_REFUSED", "Customer refused"],
  ["COD_NOT_READY", "COD not ready"],
];

const emptyFilters = {
  q: "",
  brand: "",
  status: "",
  reason_code: "",
};

export default function NdrFilters({
  values,
  onApply,
  onReset,
}) {
  const [draft, setDraft] = useState(values);

  function updateField(field, value) {
    setDraft((previous) => ({
      ...previous,
      [field]: value,
    }));
  }

  function handleSubmit(event) {
    event.preventDefault();

    onApply({
      ...draft,
      q: draft.q.trim(),
      brand: draft.brand.trim(),
    });
  }

  function handleReset() {
    setDraft({ ...emptyFilters });
    onReset();
  }

  return (
    <form
      className="panel ndr-filters"
      onSubmit={handleSubmit}
    >
      <div className="filters-grid">
        <div className="filter-field">
          <label htmlFor="awb-search">
            Search AWB
          </label>

          <div className="search-input">
            <Search size={18} />

            <input
              id="awb-search"
              placeholder="Enter AWB number"
              value={draft.q}
              maxLength={64}
              onChange={(event) =>
                updateField("q", event.target.value)
              }
            />
          </div>
        </div>

        <div className="filter-field">
          <label htmlFor="brand-filter">
            Brand
          </label>

          <input
            id="brand-filter"
            placeholder="e.g. Wakefit"
            value={draft.brand}
            maxLength={100}
            onChange={(event) =>
              updateField("brand", event.target.value)
            }
          />
        </div>

        <div className="filter-field">
          <label htmlFor="status-filter">
            Conversation status
          </label>

          <select
            id="status-filter"
            value={draft.status}
            onChange={(event) =>
              updateField("status", event.target.value)
            }
          >
            {statuses.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>

        <div className="filter-field">
          <label htmlFor="reason-filter">
            Failure reason
          </label>

          <select
            id="reason-filter"
            value={draft.reason_code}
            onChange={(event) =>
              updateField(
                "reason_code",
                event.target.value
              )
            }
          >
            {reasons.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="filter-actions">
        <button
          type="button"
          className="btn btn-secondary"
          onClick={handleReset}
        >
          <RotateCcw size={16} />
          Reset
        </button>

        <button
          type="submit"
          className="btn btn-primary"
        >
          <Filter size={16} />
          Apply filters
        </button>
      </div>
    </form>
  );
}