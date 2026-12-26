export default function MetricCard({
  label,
  value,
  icon: Icon,
  description,
  tone = "neutral",
}) {
  return (
    <article className="metric-card">
      <div className="metric-card-header">
        <span>{label}</span>

        {Icon && (
          <div className={`metric-icon icon-${tone}`}>
            <Icon size={19} />
          </div>
        )}
      </div>

      <strong className="metric-value">
        {value}
      </strong>

      {description && (
        <p className="metric-description">
          {description}
        </p>
      )}
    </article>
  );
}