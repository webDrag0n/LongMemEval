import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type AnalysisFigure, type AnalysisResult, type ExperimentInfo } from '../api'
import { useThemeVersion } from '../components/theme'

// 实验分区顺序（与 docs/evaluation/benchmark.md 的编号一致；global 放最后）
const SECTIONS: { key: string; label: string; desc: string }[] = [
  { key: 'E1_model_ladder', label: 'E1 · 主实验：固定 Harness 横评模型', desc: '控制 agent 框架与用户模型，比较助手基座模型能力阶梯' },
  { key: 'E2_agent_compare', label: 'E2 · 固定模型横评 Agent 框架', desc: '控制基座模型，比较不同 agent 实现（reference / openclaw / hermes …）' },
  { key: 'E3_memory_compare', label: 'E3 · 固定模型+Agent 横评 Memory 系统', desc: '控制模型与框架，比较外挂记忆系统（mem0 / graphiti / memu …）' },
  { key: 'E4_attribution', label: 'E4 · 子指标归因与失败分析', desc: '指标冗余、失败模式构成、敏感度与人工锚定' },
  { key: 'E5_persona_interaction', label: 'E5 · 模型 × 性格画像交互', desc: '哪类用户最难服务（本 benchmark 独有维度）' },
  { key: 'global', label: '全局诊断', desc: '实验格子覆盖度、效应量、指标可靠性' },
]

const fmt = (v: number | null | undefined, d = 3) =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : v.toFixed(d)

// ── 轻量 SVG 图元（不引额外依赖；PNG 可用时优先显示 PNG）────────────────

function BarCI({ data }: { data:any }) {
  const labels: string[] = data.labels ?? []
  const means: (number | null)[] = data.mean ?? []
  const lo: (number | null)[] = data.lo ?? means
  const hi: (number | null)[] = data.hi ?? means
  const max = Math.max(1e-9, ...means.map((v) => Math.abs(v ?? 0)), ...hi.map((v) => Math.abs(v ?? 0)))
  return (
    <div className="space-y-1.5">
      {labels.map((lab, i) => {
        const m = means[i]
        const pct = m === null || m === undefined ? 0 : (Math.abs(m) / max) * 100
        const loPct = lo[i] === null || lo[i] === undefined ? pct : (Math.abs(lo[i]!) / max) * 100
        const hiPct = hi[i] === null || hi[i] === undefined ? pct : (Math.abs(hi[i]!) / max) * 100
        return (
          <div key={lab} className="flex items-center gap-2 text-[10.5px]">
            <span className="w-32 shrink-0 truncate text-t3" title={lab}>{lab}</span>
            <div className="relative flex-1 h-3 rounded-full bg-[var(--hover)] overflow-hidden">
              <div className="absolute inset-y-0 left-0 rounded-full"
                style={{ width: `${pct}%`, background: 'var(--accent)', opacity: 0.85 }} />
              {/* CI 区间：半透明覆盖，直观表达不确定度 */}
              <div className="absolute inset-y-0" style={{
                left: `${loPct}%`, width: `${Math.max(0, hiPct - loPct)}%`,
                background: 'var(--text-1)', opacity: 0.18,
              }} />
            </div>
            <span className="w-24 text-right font-num text-t2 shrink-0">
              {fmt(m)}{data.n?.[i] !== undefined && <span className="text-t3"> (n={data.n[i]})</span>}
            </span>
          </div>
        )
      })}
    </div>
  )
}

function GroupedBar({ data }: { data: any }) {
  const labels: string[] = data.labels ?? []
  const series: { name: string; values: (number | null)[] }[] = data.series ?? []
  const palette = ['var(--accent)', 'var(--good)', 'var(--warning)', 'var(--critical)']
  const max = Math.max(1e-9, ...series.flatMap((s) => s.values.map((v) => Math.abs(v ?? 0))))
  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap gap-3">
        {series.map((s, i) => (
          <span key={s.name} className="flex items-center gap-1 text-[10px] text-t3">
            <span className="inline-block h-2 w-2 rounded-sm" style={{ background: palette[i % palette.length] }} />
            {s.name}
          </span>
        ))}
      </div>
      {labels.map((lab, li) => (
        <div key={lab} className="flex items-center gap-2 text-[10.5px]">
          <span className="w-32 shrink-0 truncate text-t3" title={lab}>{lab}</span>
          <div className="flex-1 space-y-0.5">
            {series.map((s, si) => {
              const v = s.values[li]
              return (
                <div key={s.name} className="flex items-center gap-1.5">
                  <div className="relative flex-1 h-2 rounded-full bg-[var(--hover)] overflow-hidden">
                    <div className="absolute inset-y-0 left-0 rounded-full"
                      style={{ width: v === null || v === undefined ? '0%' : `${(Math.abs(v) / max) * 100}%`, background: palette[si % palette.length], opacity: 0.85 }} />
                  </div>
                  <span className="w-14 text-right font-num text-t3 shrink-0">{fmt(v)}</span>
                </div>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}

function StackedBar({ data }: { data: any }) {
  const labels: string[] = data.labels ?? []
  const series: { name: string; values: (number | null)[] }[] = data.series ?? []
  // 第一条固定为"无失败"（绿），其余按严重度渐变到红
  const color = (i: number) => (i === 0 ? 'var(--good)'
    : `color-mix(in srgb, var(--critical) ${Math.min(100, 35 + i * 14)}%, var(--warning))`)
  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap gap-2.5">
        {series.map((s, i) => (
          <span key={s.name} className="flex items-center gap-1 text-[10px] text-t3">
            <span className="inline-block h-2 w-2 rounded-sm" style={{ background: color(i) }} />
            {s.name}
          </span>
        ))}
      </div>
      {labels.map((lab, li) => {
        const total = series.reduce((a, s) => a + (s.values[li] ?? 0), 0) || 1
        return (
          <div key={lab} className="flex items-center gap-2 text-[10.5px]">
            <span className="w-32 shrink-0 truncate text-t3" title={lab}>{lab}</span>
            <div className="flex-1 flex h-3.5 rounded-full overflow-hidden bg-[var(--hover)]">
              {series.map((s, si) => {
                const v = s.values[li] ?? 0
                if (v <= 0) return null
                return (
                  <div key={s.name} title={`${s.name}: ${(v * 100).toFixed(0)}%`}
                    style={{ width: `${(v / total) * 100}%`, background: color(si), opacity: 0.85 }} />
                )
              })}
            </div>
            <span className="w-14 text-right font-num text-t3 shrink-0">
              n={data.n?.[lab] ?? '—'}
            </span>
          </div>
        )
      })}
    </div>
  )
}

function Heatmap({ data }: { data: any }) {
  const rows: string[] = data.rows ?? []
  const cols: string[] = data.cols ?? []
  const values: (number | null)[][] = data.values ?? []
  const flat = values.flat().filter((v): v is number => typeof v === 'number')
  const min = Math.min(...flat, 0)
  const max = Math.max(...flat, 0)
  const bg = (v: number | null) => {
    if (v === null || v === undefined) return 'var(--hover)'
    const span = max - min || 1
    const t = (v - min) / span
    return `color-mix(in srgb, var(--good) ${Math.round(t * 100)}%, var(--critical))`
  }
  return (
    <div className="overflow-x-auto">
      <table className="text-[10px] border-separate" style={{ borderSpacing: 2 }}>
        <thead>
          <tr>
            <th />
            {cols.map((c) => (
              <th key={c} className="px-1 py-0.5 text-t3 font-medium text-left max-w-[90px] truncate" title={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={r}>
              <td className="pr-2 text-t3 whitespace-nowrap max-w-[150px] truncate" title={r}>{r}</td>
              {cols.map((c, ci) => {
                const v = values[ri]?.[ci] ?? null
                return (
                  <td key={c} className="text-center font-num rounded"
                    style={{
                      background: `color-mix(in srgb, ${bg(v)} 28%, transparent)`,
                      color: v === null ? 'var(--text-3)' : 'var(--text-1)',
                      minWidth: 44, padding: '3px 5px',
                    }}
                    title={`${r} × ${c} = ${v === null ? '缺' : v}`}>
                    {v === null ? '—' : v.toFixed(2)}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function MultiLine({ data }: { data: any }) {
  useThemeVersion()
  const series: { name: string; x: number[]; y: number[] }[] = data.series ?? []
  const W = 420
  const H = 150
  const pad = { l: 30, r: 8, t: 8, b: 18 }
  const allX = series.flatMap((s) => s.x)
  const allY = series.flatMap((s) => s.y)
  if (!allX.length) return <div className="text-[11px] text-t3">无数据点</div>
  const xMin = Math.min(...allX)
  const xMax = Math.max(...allX)
  const yMin = Math.min(...allY, 0)
  const yMax = Math.max(...allY, 1e-9)
  const sx = (x: number) => pad.l + ((x - xMin) / (xMax - xMin || 1)) * (W - pad.l - pad.r)
  const sy = (y: number) => H - pad.b - ((y - yMin) / (yMax - yMin || 1)) * (H - pad.t - pad.b)
  const palette = ['var(--accent)', 'var(--good)', 'var(--warning)', 'var(--critical)', 'var(--valence)']
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ maxHeight: 180 }}>
        <line x1={pad.l} y1={H - pad.b} x2={W - pad.r} y2={H - pad.b} stroke="var(--edge)" strokeWidth={0.6} />
        <line x1={pad.l} y1={pad.t} x2={pad.l} y2={H - pad.b} stroke="var(--edge)" strokeWidth={0.6} />
        <text x={2} y={pad.t + 6} fontSize={7} fill="var(--text-3)">{yMax.toFixed(2)}</text>
        <text x={2} y={H - pad.b} fontSize={7} fill="var(--text-3)">{yMin.toFixed(2)}</text>
        {series.map((s, i) => (
          <polyline key={s.name} fill="none" strokeWidth={1.3}
            stroke={palette[i % palette.length]}
            points={s.x.map((x, k) => `${sx(x)},${sy(s.y[k])}`).join(' ')} />
        ))}
      </svg>
      <div className="flex flex-wrap gap-2.5 mt-1">
        {series.map((s, i) => (
          <span key={s.name} className="flex items-center gap-1 text-[10px] text-t3">
            <span className="inline-block h-0.5 w-3" style={{ background: palette[i % palette.length] }} />
            {s.name}
          </span>
        ))}
      </div>
      <div className="text-[10px] text-t3 mt-0.5">{data.xlabel} → {data.ylabel}</div>
    </div>
  )
}

function Scatter({ data }: { data: any }) {
  const pts: { x: number; y: number; label?: string }[] = data.points ?? []
  if (!pts.length) return <div className="text-[11px] text-t3">无数据点</div>
  const W = 380
  const H = 160
  const pad = { l: 32, r: 10, t: 10, b: 20 }
  const xs = pts.map((p) => p.x)
  const ys = pts.map((p) => p.y)
  const xMin = Math.min(...xs)
  const xMax = Math.max(...xs)
  const yMin = Math.min(...ys)
  const yMax = Math.max(...ys)
  const sx = (x: number) => pad.l + ((x - xMin) / (xMax - xMin || 1)) * (W - pad.l - pad.r)
  const sy = (y: number) => H - pad.b - ((y - yMin) / (yMax - yMin || 1)) * (H - pad.t - pad.b)
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ maxHeight: 190 }}>
        <line x1={pad.l} y1={H - pad.b} x2={W - pad.r} y2={H - pad.b} stroke="var(--edge)" strokeWidth={0.6} />
        <line x1={pad.l} y1={pad.t} x2={pad.l} y2={H - pad.b} stroke="var(--edge)" strokeWidth={0.6} />
        {pts.map((p, i) => (
          <g key={i}>
            <circle cx={sx(p.x)} cy={sy(p.y)} r={3.2} fill="var(--accent)" opacity={0.85} />
            <text x={sx(p.x) + 4.5} y={sy(p.y) - 3} fontSize={6.5} fill="var(--text-3)">{p.label}</text>
          </g>
        ))}
      </svg>
      <div className="text-[10px] text-t3">
        {data.xlabel} → {data.ylabel}
        {data.spearman !== undefined && data.spearman !== null && (
          <span className="ml-2 font-num">Spearman ρ = {data.spearman}</span>
        )}
      </div>
    </div>
  )
}

function Waterfall({ data }: { data: any }) {
  const labels: string[] = data.labels ?? []
  const values: number[] = data.values ?? []
  const max = Math.max(1e-9, ...values)
  return (
    <div className="space-y-1">
      {labels.map((lab, i) => (
        <div key={lab} className="flex items-center gap-2 text-[10.5px]">
          <span className="w-36 shrink-0 truncate text-t3" title={lab}>{lab}</span>
          <div className="relative flex-1 h-2.5 rounded-full bg-[var(--hover)] overflow-hidden">
            <div className="absolute inset-y-0 left-0 rounded-full"
              style={{ width: `${(values[i] / max) * 100}%`, background: 'var(--critical)', opacity: 0.8 }} />
          </div>
          <span className="w-12 text-right font-num text-t2 shrink-0">{fmt(values[i], 2)}</span>
        </div>
      ))}
      <div className="text-[10px] text-t3 pt-1">{data.ylabel}</div>
    </div>
  )
}

function Radar({ data }: { data: any }) {
  const axes: string[] = data.axes ?? []
  const series: { name: string; values: (number | null)[] }[] = data.series ?? []
  const R = 62
  const C = 78
  const palette = ['var(--accent)', 'var(--good)', 'var(--warning)', 'var(--critical)']
  const pt = (i: number, v: number) => {
    const a = (i / axes.length) * Math.PI * 2 - Math.PI / 2
    return [C + Math.cos(a) * R * v, C + Math.sin(a) * R * v]
  }
  return (
    <div className="flex items-center gap-3 flex-wrap">
      <svg viewBox={`0 0 ${C * 2} ${C * 2}`} style={{ width: 170, height: 170 }}>
        {[0.25, 0.5, 0.75, 1].map((r) => (
          <polygon key={r} fill="none" stroke="var(--edge)" strokeWidth={0.5}
            points={axes.map((_, i) => pt(i, r).join(',')).join(' ')} />
        ))}
        {series.map((s, si) => (
          <polygon key={s.name} fill={palette[si % palette.length]} fillOpacity={0.12}
            stroke={palette[si % palette.length]} strokeWidth={1.3}
            points={axes.map((_, i) => pt(i, s.values[i] ?? 0).join(',')).join(' ')} />
        ))}
        {axes.map((a, i) => {
          const [x, y] = pt(i, 1.17)
          return <text key={a} x={x} y={y} fontSize={6.5} fill="var(--text-3)" textAnchor="middle">{a}</text>
        })}
      </svg>
      <div className="space-y-1">
        {series.map((s, i) => (
          <div key={s.name} className="flex items-center gap-1.5 text-[10px] text-t3">
            <span className="inline-block h-2 w-2 rounded-sm" style={{ background: palette[i % palette.length] }} />
            {s.name}
          </div>
        ))}
      </div>
    </div>
  )
}

function Line({ data }: { data: any }) {
  const xs: (string | number)[] = data.x ?? []
  const ys: number[] = data.y ?? []
  const max = Math.max(1e-9, ...ys)
  return (
    <div className="space-y-1">
      {xs.map((x, i) => (
        <div key={String(x)} className="flex items-center gap-2 text-[10.5px]">
          <span className="w-28 shrink-0 truncate text-t3" title={String(x)}>{String(x)}</span>
          <div className="relative flex-1 h-2.5 rounded-full bg-[var(--hover)] overflow-hidden">
            <div className="absolute inset-y-0 left-0 rounded-full"
              style={{ width: `${(ys[i] / max) * 100}%`, background: 'var(--accent)', opacity: 0.85 }} />
          </div>
          <span className="w-14 text-right font-num text-t2 shrink-0">{fmt(ys[i], 3)}</span>
        </div>
      ))}
      {data.note && <div className="text-[10px] font-num pt-1" style={{ color: 'var(--accent)' }}>{data.note}</div>}
    </div>
  )
}

const RENDERERS: Record<string, (p: { data: any }) => JSX.Element> = {
  bar: BarCI, bar_ci: BarCI, grouped_bar: GroupedBar, stacked_bar: StackedBar,
  heatmap: Heatmap, multiline: MultiLine, line: Line, scatter: Scatter,
  waterfall: Waterfall, radar: Radar,
}

// ── 图位卡：数据不足时仍渲染同尺寸占位（不隐藏）─────────────────────────

function FigureCard({ fig, mode, bust }: { fig: AnalysisFigure; mode: 'auto' | 'png' | 'svg'; bust: number }) {
  const [pngFailed, setPngFailed] = useState(false)
  useEffect(() => { setPngFailed(false) }, [bust])
  const empty = fig.status === 'empty' || fig.data === null
  const Renderer = RENDERERS[fig.kind]
  const usePng = !empty && mode !== 'svg' && !!fig.png && !pngFailed

  return (
    <div className="rounded-xl border border-edge bg-surface overflow-hidden flex flex-col"
      style={{ minHeight: 232 }}>
      <div className="px-3.5 py-2.5 border-b border-edge flex items-start justify-between gap-2">
        <div>
          <div className="text-[12px] font-semibold text-t1 leading-tight">{fig.title}</div>
          <div className="text-[9.5px] text-t3 font-num mt-0.5">{fig.id}</div>
        </div>
        <span className="text-[9.5px] px-1.5 py-0.5 rounded-full font-semibold shrink-0"
          style={{
            background: empty ? 'color-mix(in srgb, var(--text-3) 14%, transparent)'
              : 'color-mix(in srgb, var(--good) 15%, transparent)',
            color: empty ? 'var(--text-3)' : 'var(--good)',
          }}>
          {empty ? '数据不足' : fig.status === 'no_render' ? '已绘（前端）' : '就绪'}
        </span>
      </div>
      <div className="flex-1 p-3.5">
        {empty ? (
          <div className="h-full min-h-[140px] rounded-lg border border-dashed border-edge
                          flex flex-col items-center justify-center gap-1.5 px-4 text-center">
            <span className="text-[11px] text-t3">暂无足够数据绘制该图</span>
            {fig.missing.map((m, i) => (
              <span key={i} className="text-[10px] leading-snug" style={{ color: 'var(--warning)' }}>· {m}</span>
            ))}
          </div>
        ) : usePng ? (
          <img src={api.analysisPlotUrl(fig.id, bust)} alt={fig.title}
            className="w-full rounded-lg bg-white" onError={() => setPngFailed(true)} />
        ) : Renderer ? (
          <Renderer data={fig.data} />
        ) : (
          <pre className="text-[9px] text-t3 overflow-auto max-h-[150px]">
            {JSON.stringify(fig.data, null, 1)}
          </pre>
        )}
      </div>
    </div>
  )
}

function ExperimentBadge({ info }: { info: ExperimentInfo | undefined }) {
  if (!info) return null
  const tone = info.sufficient ? '--good' : '--warning'
  return (
    <div className="rounded-lg border px-3 py-2 mb-3 text-[10.5px] leading-relaxed"
      style={{
        borderColor: `color-mix(in srgb, var(${tone}) 35%, transparent)`,
        background: `color-mix(in srgb, var(${tone}) 7%, transparent)`,
      }}>
      <span className="font-semibold" style={{ color: `var(${tone})` }}>
        {info.sufficient ? '统计充分' : '统计不足'}
      </span>
      <span className="text-t2 ml-2 font-num">
        n={info.n_runs} · {info.vary ?? '—'} 档位={info.levels.length} · 最薄格 {info.min_seeds_per_level} seed
      </span>
      {info.missing.length > 0 && (
        <div className="mt-1" style={{ color: 'var(--warning)' }}>
          {info.missing.map((m, i) => <div key={i}>· {m}</div>)}
        </div>
      )}
    </div>
  )
}

// 分组汇总表（WMR / UUS / Recovery 的 bootstrap CI，可切换分组维度）
const SUMMARY_FIELDS: { key: string; label: string; scale?: number; d?: number }[] = [
  { key: 'wmr', label: 'WMR', d: 3 },
  { key: 'uus', label: 'UUS', d: 1 },
  { key: 'recovery_success', label: '恢复成功率', d: 3 },
  { key: 'recovery_latency_p50_days', label: '恢复时延 p50(天)', d: 2 },
  { key: 'session_mean_rounds', label: '平均往返轮', d: 2 },
  { key: 'est_tokens', label: '估算 token', d: 0 },
  { key: 'benchmark_score', label: 'benchmark', d: 1 },
]

function SummaryTable({ res }: { res: AnalysisResult }) {
  const dims = ['assistant_model', 'harness', 'memory_system', 'persona', 'user_model']
  const [dim, setDim] = useState('assistant_model')
  const sum = res.summaries?.[dim]
  const groups = sum ? Object.keys(sum.groups) : []
  return (
    <div className="rounded-xl border border-edge bg-surface overflow-hidden">
      <div className="px-4 py-3 border-b border-edge flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-t1">分组汇总（mean + bootstrap 95% CI）</span>
        <div className="flex flex-wrap gap-1.5 ml-auto">
          {dims.map((d) => (
            <button key={d} onClick={() => setDim(d)}
              className={`rounded-lg border px-2 py-0.5 text-[10.5px] font-num transition-colors ${
                dim === d
                  ? 'border-[color-mix(in_srgb,var(--accent)_50%,transparent)] bg-[color-mix(in_srgb,var(--accent)_15%,transparent)] text-[var(--accent)]'
                  : 'border-edge text-t2 hover:text-t1'}`}>
              {d}
            </button>
          ))}
        </div>
      </div>
      {!groups.length ? (
        <div className="px-4 py-6 text-[11px] text-t3">该维度无可解析的分组（meta.json 缺少对应因子）。</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="text-t3 border-b border-edge">
                <th className="text-left px-4 py-2 font-medium">指标</th>
                {groups.map((g) => (
                  <th key={g} className="text-right px-3 py-2 font-medium max-w-[130px] truncate" title={g}>{g}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-edge">
                <td className="px-4 py-1.5 text-t2">episode 数</td>
                {groups.map((g) => (
                  <td key={g} className="text-right px-3 py-1.5 font-num text-t2">{sum!.groups[g].n}</td>
                ))}
              </tr>
              {SUMMARY_FIELDS.map((f) => (
                <tr key={f.key} className="border-b border-edge">
                  <td className="px-4 py-1.5 text-t2">{f.label}</td>
                  {groups.map((g) => {
                    const s = sum!.groups[g][f.key]
                    if (!s || s.mean === null) return <td key={g} className="text-right px-3 py-1.5 text-t3">—</td>
                    return (
                      <td key={g} className="text-right px-3 py-1.5 font-num text-t1">
                        {fmt(s.mean, f.d)}
                        {!s.degenerate && (
                          <span className="text-t3 text-[9.5px] ml-1">
                            [{fmt(s.lo, f.d)},{fmt(s.hi, f.d)}]
                          </span>
                        )}
                        {s.degenerate && <span className="text-t3 text-[9.5px] ml-1">n={s.n}</span>}
                      </td>
                    )
                  })}
                </tr>
              ))}
              <tr className="border-b border-edge last:border-0">
                <td className="px-4 py-1.5 text-t2">保真度 valid 占比</td>
                {groups.map((g) => (
                  <td key={g} className="text-right px-3 py-1.5 font-num text-t2">
                    {((sum!.groups[g].fidelity_share?.valid ?? 0) * 100).toFixed(0)}%
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
          <div className="px-4 py-2.5 border-t border-edge text-[10px] text-t3 leading-relaxed">
            指标可靠性 ICC(1)：
            {Object.entries(sum!.icc).map(([k, v]) => (
              <span key={k} className="font-num ml-2">{k}={v === null ? '—' : v}</span>
            ))}
            　（&gt;0.7 表示同配置重复 seed 结果一致，指标非噪声）
          </div>
        </div>
      )}
    </div>
  )
}

// ── 主面板 ────────────────────────────────────────────────────────────────

export default function AnalysisPanel() {
  useThemeVersion()
  const [res, setRes] = useState<AnalysisResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [mode, setMode] = useState<'auto' | 'png' | 'svg'>('auto')
  const [bandSweep, setBandSweep] = useState(true)
  const [bust, setBust] = useState(() => Date.now())
  const pollRef = useRef<number | null>(null)

  const load = () => api.analysis().then((r) => {
    setRes(r)
    setBust(Date.now())
    return r
  }).catch((e) => { setErr(String(e)); return null })

  useEffect(() => { load() }, [])

  // 分析任务运行中轮询
  useEffect(() => {
    const running = res?.job?.status === 'running'
    if (!running) {
      if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null }
      return
    }
    pollRef.current = window.setInterval(load, 2000)
    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [res?.job?.status])

  const start = () => {
    setErr(null)
    setBusy(true)
    api.runAnalysis({ plots: true, band_sweep: bandSweep ? [0.08, 0.10, 0.12] : [] })
      .then((r) => {
        setBusy(false)
        if (!r.started) setErr(r.error || '启动失败')
        else load()
      })
      .catch((e) => { setBusy(false); setErr(String(e)) })
  }

  const grouped = useMemo(() => {
    const figs = Object.values(res?.figures ?? {})
    const by: Record<string, AnalysisFigure[]> = {}
    for (const s of SECTIONS) by[s.key] = []
    for (const f of figs) (by[f.experiment] ??= []).push(f)
    for (const k of Object.keys(by)) by[k].sort((a, b) => a.id.localeCompare(b.id))
    return by
  }, [res])

  const job = res?.job
  const fs = res?.figure_summary

  return (
    <div className="space-y-5">
      {/* 控制条 */}
      <div className="rounded-xl border border-edge bg-surface p-4 space-y-3">
        <div className="flex items-baseline gap-3 flex-wrap">
          <span className="text-sm font-semibold text-t1">论文级分析与画图</span>
          <span className="text-[10.5px] text-t3">
            离线重算全量 runs/（0 LLM，不烧 token）；四类实验矩阵 + 子指标归因 + 失败分析
          </span>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <button onClick={start} disabled={busy || job?.status === 'running'}
            className="rounded-lg px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
            style={{ background: 'var(--accent)' }}>
            {job?.status === 'running' ? '分析中…' : busy ? '启动中…' : '一键运行整体分析'}
          </button>
          <label className="flex items-center gap-1.5 text-[10.5px] text-t2">
            <input type="checkbox" checked={bandSweep} onChange={(e) => setBandSweep(e.target.checked)} />
            band 敏感度扫描（0.08 / 0.10 / 0.12，耗时 ×3）
          </label>
          <div className="flex gap-1.5 ml-auto">
            {(['auto', 'png', 'svg'] as const).map((m) => (
              <button key={m} onClick={() => setMode(m)}
                className={`rounded-lg border px-2 py-0.5 text-[10.5px] font-num transition-colors ${
                  mode === m
                    ? 'border-[color-mix(in_srgb,var(--accent)_50%,transparent)] bg-[color-mix(in_srgb,var(--accent)_15%,transparent)] text-[var(--accent)]'
                    : 'border-edge text-t2 hover:text-t1'}`}
                title={m === 'png' ? '优先服务端 matplotlib 图' : m === 'svg' ? '强制前端矢量绘制' : '有 PNG 用 PNG，否则前端绘'}>
                {m}
              </button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap gap-x-5 gap-y-1 text-[10.5px] font-num text-t3">
          <span>episode：{res?.n_episodes ?? 0}</span>
          <span>图位：{fs?.total ?? 0}　就绪 {fs?.ready ?? 0}　数据不足 {fs?.empty ?? 0}
            {fs?.rendered !== undefined && `　已出 PNG ${fs.rendered}`}</span>
          <span>matplotlib：{res?.has_matplotlib ? '可用' : '不可用（前端矢量绘制）'}</span>
          {job?.finished_at && <span>上次完成：{new Date(job.finished_at).toLocaleString()}</span>}
        </div>
        {job?.status === 'failed' && (
          <div className="text-[11px] rounded-lg px-3 py-2"
            style={{ color: 'var(--critical)', background: 'color-mix(in srgb, var(--critical) 8%, transparent)' }}>
            分析失败：{job.error}
          </div>
        )}
        {err && (
          <div className="text-[11px] rounded-lg px-3 py-2"
            style={{ color: 'var(--critical)', background: 'color-mix(in srgb, var(--critical) 8%, transparent)' }}>
            {err}
          </div>
        )}
        {!res?.available && job?.status !== 'running' && (
          <div className="text-[11px] text-t3">
            还没有分析结果——下方图位已全部列出（均为「数据不足」占位）。点击上方按钮即可生成。
          </div>
        )}
        {(res?.skipped?.length ?? 0) > 0 && (
          <details className="text-[10.5px] text-t3">
            <summary className="cursor-pointer">跳过的 run（{res!.skipped!.length}）</summary>
            <div className="mt-1 space-y-0.5 max-h-24 overflow-y-auto font-num">
              {res!.skipped!.map((s, i) => (
                <div key={i}>{s.run_dir.split('/').pop()} — {s.reason}</div>
              ))}
            </div>
          </details>
        )}
      </div>

      {res && res.available && <SummaryTable res={res} />}

      {/* 分实验图位：所有图位始终渲染 */}
      {SECTIONS.map((s) => (
        <div key={s.key}>
          <div className="flex items-baseline gap-3 mb-2 flex-wrap">
            <span className="text-sm font-semibold text-t1">{s.label}</span>
            <span className="text-[10.5px] text-t3">{s.desc}</span>
          </div>
          {s.key !== 'global' && <ExperimentBadge info={res?.experiments?.[s.key]} />}
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {(grouped[s.key] ?? []).map((f) => (
              <FigureCard key={f.id} fig={f} mode={mode} bust={bust} />
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
