import { Bar, BarChart, CartesianGrid, Cell, LabelList, Pie, PieChart, ResponsiveContainer, Text, Tooltip, XAxis, YAxis } from "recharts";

export const palette = ["#2454A6", "#146B58", "#7247A3", "#B16A14", "#A83946", "#63738C"];
export const formatCount = value => value == null ? "Unavailable" : Number(value).toLocaleString();
export const formatLatency = value => value == null ? "Unavailable" : value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.round(value)} ms`;
const tick = { fill: "#25395A", fontSize: 12 };
const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format;
const tooltip = { borderColor: "#E5E9F0", borderRadius: 8, color: "#142650" };
const categoryTick = horizontal => ({ x, y, payload }) => <Text x={x} y={y} width={horizontal ? 192 : 86}
  fill={tick.fill} fontSize={tick.fontSize} lineHeight={14} textAnchor={horizontal ? "end" : "middle"}
  verticalAnchor={horizontal ? "middle" : "start"}>{payload.value}</Text>;

export function ChartPanel({ title, subtitle, children }) {
  return <section className="mc-surface mc-chart">
    <h2>{title}</h2>{subtitle && <p className="mc-muted">{subtitle}</p>}
    {children}
  </section>;
}

export function MetricGrid({ items }) {
  return <div className="mc-kpis">{items.map(([title, value, hint]) =>
    <article className="mc-kpi" key={title}><h2>{title}</h2><strong>{value}</strong>{hint && <p>{hint}</p>}</article>)}</div>;
}

export function Columns({ title, subtitle, data, series, horizontal = false, score = false, stacked = false,
  unit = "Count", format = formatCount }) {
  const rows = data ?? [];
  const available = rows.some(row => series.some(item => row[item.key] != null));
  const height = horizontal ? Math.max(180, rows.length * (series.length > 1 ? 42 : 37) + 45) : 260;
  const axis = { type: "number", tick, tickLine: false, domain: score ? [0, 100] : [0, "auto"],
    allowDecimals: unit === "Latency (ms)", tickFormatter: value => unit === "Latency (ms)" ? formatLatency(value) : compact(value) };
  return <ChartPanel title={title} subtitle={subtitle}>
    {!available ? <p className="mc-chart-empty">No recorded data for this view.</p> : <>
      <div role="img" aria-label={`${title} · ${unit}`} style={{ height }} className="mc-chart-fit">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart data={rows} layout={horizontal ? "vertical" : "horizontal"} margin={{ top: 18, right: horizontal ? 76 : 16, left: 0, bottom: horizontal ? 6 : 10 }}>
            <CartesianGrid stroke="#E5E9F0" horizontal={!horizontal} vertical={horizontal} />
            {horizontal ? <><XAxis {...axis} /><YAxis width={198} type="category" dataKey="name" tick={categoryTick(true)} tickLine={false} interval={0} /></> :
              <><XAxis dataKey="name" tick={categoryTick(false)} tickLine={false} interval={0} height={43} />
                <YAxis {...axis} width={54} /></>}
            <Tooltip contentStyle={tooltip} formatter={format} cursor={{ fill: "#E5E9F0", opacity: 0.55 }} />
            {series.map(({ key, name, color }, index) => <Bar dataKey={key} name={name} stackId={stacked ? "total" : undefined}
              key={key} fill={color ?? palette[index % palette.length]} maxBarSize={42} isAnimationActive={false}>
              {!stacked && <LabelList dataKey={key} position={horizontal ? "right" : "top"} formatter={value => value == null ? "" : format(value)} fill="#142650" fontSize={12} />}
            </Bar>)}
          </BarChart>
        </ResponsiveContainer>
      </div>
      {series.length > 1 && <ul className="mc-series-key">{series.map(({ key, name, color }, index) =>
        <li key={key}><span style={{ background: color ?? palette[index % palette.length] }} />{name}</li>)}</ul>}
      <p className="mc-axis-caption">{unit}{score && " · 0–100"}{rows.some(row => series.some(item => row[item.key] == null)) && " · Missing values unavailable"}</p>
    </>}
  </ChartPanel>;
}

export function Donut({ title, subtitle, data, unit = "Records" }) {
  const rows = (data ?? []).filter(row => row.value > 0);
  const total = rows.reduce((sum, row) => sum + row.value, 0);
  return <ChartPanel title={title} subtitle={subtitle}>
    {total === 0 ? <p className="mc-chart-empty">No recorded data for this view.</p> : <div className="mc-donut-layout">
      <div className="mc-donut" role="img" aria-label={`${title}: ${formatCount(total)} ${unit.toLowerCase()}`}>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}><PieChart>
          <Pie data={rows} dataKey="value" nameKey="name" innerRadius="65%" outerRadius="92%" paddingAngle={2} isAnimationActive={false}>
            {rows.map((row, index) => <Cell key={row.name} fill={row.color ?? palette[index % palette.length]} />)}
          </Pie>
          <Tooltip contentStyle={tooltip} formatter={value => formatCount(value)} />
          <text x="50%" y="49%" textAnchor="middle" fill="#142650" fontWeight={750} fontSize={23}>{formatCount(total)}</text>
          <text x="50%" y="62%" textAnchor="middle" fill="#405273" fontSize={11}>{unit}</text>
        </PieChart></ResponsiveContainer>
      </div>
      <ul className="mc-chart-key">{rows.map((row, index) => <li key={row.name}>
        <span aria-hidden="true" style={{ background: row.color ?? palette[index % palette.length] }} />
        <span>{row.name}</span><strong>{formatCount(row.value)}</strong>
      </li>)}</ul>
    </div>}
  </ChartPanel>;
}
