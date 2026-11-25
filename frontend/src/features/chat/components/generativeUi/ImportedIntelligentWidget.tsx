import { useId, useState, type CSSProperties } from "react";
import { ChartNoAxesCombined, Music2, Sigma } from "lucide-react";
import type { ImportedChart, ImportedWidget } from "./importedIntelligentUi";
import type { ImportedSpotifyWidget } from "./importedSpotifyMarkup";

const panelStyle: CSSProperties = {
  background: "var(--panel-sheet, var(--panel-bg))",
  border: "1px solid var(--panel-border)",
  borderRadius: "var(--card-radius, var(--tile-radius, 0.75rem))",
  padding: "var(--card-pad, 0.75rem)",
  color: "var(--text)",
};

const seriesColors = ["#5381f7", "#25a67e", "#e08331", "#b16ce5", "#d65f83", "#389fae"];
const tickFormat = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 3 });

function canPlot(chart: ImportedChart) {
  return (chart.chartType === "line" || chart.chartType === "bar") &&
    chart.series.every(({ axis, suffix }) => axis === chart.series[0].axis && suffix === chart.series[0].suffix) &&
    chart.rows.some(({ cells }) => cells.some(({ value }) => value !== null));
}

function ChartPlot({ chart }: { chart: ImportedChart }) {
  const bars = chart.chartType === "bar";
  const values = chart.rows.flatMap(({ cells }) => cells.flatMap(({ value }) => value === null ? [] : [value]));
  const abs = Math.max(1e-300, ...values.map(Math.abs));
  const scaled = values.map((value) => value / abs);
  const low = bars ? Math.min(0, ...scaled) : Math.min(...scaled);
  const high = bars ? Math.max(0, ...scaled) : Math.max(...scaled);
  const left = 52;
  const top = 12;
  const width = 486;
  const height = 132;
  const slot = width / chart.rows.length;
  const x = (index: number) => bars ? left + slot * (index + 0.5)
    : left + (chart.rows.length === 1 ? width / 2 : width * index / (chart.rows.length - 1));
  const y = (value: number) => top + height * (high === low ? 0.5 : (high - value) / (high - low));
  const yTicks = high === low ? [low] : [high, (high + low) / 2, low];
  const xTicks = chart.rows.length <= 5
    ? chart.rows.map((_, index) => index)
    : [0, Math.floor((chart.rows.length - 1) / 2), chart.rows.length - 1];

  return (
    <svg role="img" aria-label={`${chart.title}, ${chart.chartType} chart`} viewBox="0 0 560 171" className="my-1 block w-full">
      {yTicks.map((tick) => (
        <g key={tick}>
          <line x1={left} x2={left + width} y1={y(tick)} y2={y(tick)} stroke="currentColor" opacity="0.18" />
          <text x={left - 7} y={y(tick) + 4} textAnchor="end" fontSize="13" fill="currentColor">{tickFormat.format(tick * abs)}{chart.series[0].suffix}</text>
        </g>
      ))}
      {chart.series.map((_, seriesIndex) => {
        const color = seriesColors[seriesIndex % seriesColors.length];
        const barWidth = Math.min(28, slot * 0.74 / chart.series.length);
        const points = chart.rows.map(({ cells }, index) => {
          const value = cells[seriesIndex].value;
          return value === null ? null : { x: x(index), y: y(value / abs) };
        });
        const path = points.flatMap((point, index) => point
          ? [`${points[index - 1] ? "L" : "M"}${point.x},${point.y}`]
          : []).join(" ");
        return (
          <g key={seriesIndex}>
            {!bars && <path d={path} fill="none" stroke={color} strokeWidth="2" />}
            {points.map((point, index) => point && (bars ? (
              <rect key={index} fill={color} x={point.x + (seriesIndex - chart.series.length / 2) * barWidth}
                width={barWidth} y={Math.min(point.y, y(0))} height={Math.abs(point.y - y(0))} rx="1" />
            ) : (
              <circle key={index} cx={point.x} cy={point.y} r="2.6" fill={color} />
            )))}
          </g>
        );
      })}
      {xTicks.map((index) => (
        <text key={index} x={x(index)} y="160" textAnchor={bars || xTicks.length === 1 ? "middle" : index === 0 ? "start" : index === chart.rows.length - 1 ? "end" : "middle"} fontSize="13" fill="currentColor">
          {chart.rows[index].label.length > 16 ? `${chart.rows[index].label.slice(0, 15)}…` : chart.rows[index].label}
        </text>
      ))}
    </svg>
  );
}

// This component also mounts in Markdown paragraphs and list items. Keep its
// elements valid in a phrasing context and expose table semantics to AT.
function ChartData({ chart }: { chart: ImportedChart }) {
  const cellClass = "table-cell px-2 py-1.5 align-top";
  return (
    <span className="block max-h-72 min-w-0 overflow-auto" tabIndex={0} role="region" aria-label={`${chart.title} data`}>
      <span role="table" aria-label={chart.title} className="table w-full border-collapse text-xs">
        <span role="row" className="table-row border-b border-[var(--panel-border)] text-[var(--muted)]">
          <span role="columnheader" className={cellClass}>{chart.xLabel}</span>
          {chart.series.map(({ label }, index) => <span key={index} role="columnheader" className={cellClass}>{label}</span>)}
        </span>
        {chart.rows.map(({ label, cells }, index) => (
          <span key={index} role="row" className="table-row border-b border-[var(--panel-border)] last:border-0">
            <span role="rowheader" className={cellClass}>{label}</span>
            {cells.map(({ display }, cell) => <span key={cell} role="cell" className={`${cellClass} tabular-nums`}>{display || "—"}</span>)}
          </span>
        ))}
      </span>
    </span>
  );
}

function ImportedChartCard({ chart }: { chart: ImportedChart }) {
  const titleId = useId();
  const [dataVisible, setDataVisible] = useState(false);
  const plotAvailable = canPlot(chart);
  const showData = dataVisible || !plotAvailable;
  return (
    <span role="group" aria-labelledby={titleId} className="not-prose my-2 inline-grid w-full max-w-[38rem] min-w-0 gap-2 align-top" style={panelStyle}>
      <span className="flex flex-wrap items-start justify-between gap-2 border-b border-[var(--panel-border)] pb-2">
        <span className="flex min-w-0 items-start gap-2">
          <ChartNoAxesCombined aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-[var(--muted)]" />
          <span className="min-w-0">
            <strong id={titleId} className="block text-sm font-semibold">{chart.title}</strong>
            {chart.description && <span className="block text-xs text-[var(--muted)]">{chart.description}</span>}
          </span>
        </span>
        {plotAvailable && (
          <button type="button" onClick={() => setDataVisible(!dataVisible)}
            className="rounded-md border border-[var(--panel-border)] px-2 py-1 text-xs hover:bg-[var(--panel-bg)]">
            {dataVisible ? "Show chart" : "Show data"}
          </button>
        )}
      </span>
      {showData ? <ChartData chart={chart} /> : (
        <>
          <ChartPlot chart={chart} />
          <span className="flex flex-wrap gap-x-4 gap-y-1 px-1 text-xs text-[var(--muted)]">
            {chart.series.map(({ label }, index) => (
              <span key={index} className="inline-flex items-center gap-1.5">
                <span aria-hidden="true" className="size-2 rounded-full" style={{ background: seriesColors[index % seriesColors.length] }} />
                {label}
              </span>
            ))}
          </span>
        </>
      )}
    </span>
  );
}

function SpotifyLink({ link, className }: { link: Extract<ImportedSpotifyWidget, { kind: "spotify-link" }>; className: string }) {
  return <a href={link.href} target="_blank" rel="noopener noreferrer" className={className}>{link.label}</a>;
}

function SpotifyPlaylist({ playlist }: { playlist: Extract<ImportedSpotifyWidget, { kind: "spotify-playlist" }> }) {
  const titleId = useId();
  return (
    <span role="group" aria-labelledby={titleId} className="not-prose my-2 inline-grid w-full max-w-[34rem] min-w-0 grid-cols-[auto_minmax(0,1fr)] items-start gap-3 align-top" style={panelStyle}>
      <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-[var(--panel-bg)] text-[var(--accent)]" aria-hidden="true">
        <Music2 className="size-5" />
      </span>
      <span className="min-w-0">
        <strong id={titleId} className="block break-words text-sm font-semibold">{playlist.title}</strong>
        {playlist.details.map((detail, index) => (
          <span key={index} className="mt-1 block break-words text-xs leading-relaxed text-[var(--muted)]">{detail}</span>
        ))}
        <SpotifyLink link={playlist.link} className="mt-2 inline-block rounded-md border border-[var(--panel-border)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--panel-bg)]" />
      </span>
    </span>
  );
}

export function ImportedIntelligentWidget({ widget }: { widget: ImportedWidget }) {
  if (widget.kind === "chart") return <ImportedChartCard chart={widget} />;
  if (widget.kind === "spotify-playlist") return <SpotifyPlaylist playlist={widget} />;
  if (widget.kind === "spotify-link") return <SpotifyLink link={widget} className="break-words text-blue-500 hover:underline" />;
  if (widget.kind === "spotify-emphasis") return <strong>{widget.text}</strong>;
  if (widget.kind === "spotify-badges") {
    return (
      <span className="not-prose my-1 inline-flex max-w-full flex-wrap gap-1.5 align-middle">
        {widget.labels.map((label, index) => (
          <span key={index} className="rounded-full border border-[var(--panel-border)] px-2 py-0.5 text-xs text-[var(--muted)]">{label}</span>
        ))}
      </span>
    );
  }
  if (widget.kind === "equation") {
    return (
      <span role="group" aria-label="Imported equation" className="not-prose my-1 inline-flex max-w-full min-w-0 items-start gap-2 align-middle" style={panelStyle}>
        <Sigma aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-[var(--muted)]" />
        <code className="min-w-0 whitespace-pre-wrap break-all text-xs">{widget.formula}</code>
      </span>
    );
  }
  return (
    <span className="not-prose inline-block max-w-full rounded-md border border-[var(--panel-border)] px-2 py-0.5 align-baseline text-xs text-[var(--muted)]">
      {widget.description || "Imported widget unavailable"}
    </span>
  );
}
