import { createContext, useContext, useEffect, useState } from 'react'

// ============================================================
// 主题（浅色优先 + 深色可切换）
// ============================================================
export type Theme = 'light' | 'dark'

const KEY = 'usersim-theme'

export function readInitialTheme(): Theme {
  const saved = localStorage.getItem(KEY)
  if (saved === 'light' || saved === 'dark') return saved
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function applyTheme(t: Theme) {
  document.documentElement.setAttribute('data-theme', t)
  localStorage.setItem(KEY, t)
}

export const ThemeCtx = createContext<{ theme: Theme; toggle: () => void }>({
  theme: 'light',
  toggle: () => {},
})
export const useTheme = () => useContext(ThemeCtx)

// 读一个 CSS 变量当前解析值（图表把颜色喂给 recharts 时用；随主题变化重新读取）
export function cssVar(name: string): string {
  if (typeof window === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

// 让依赖 CSS 变量取色的组件在主题切换后重渲染
export function useThemeVersion(): Theme {
  const { theme } = useTheme()
  return theme
}

// ============================================================
// 尊重 prefers-reduced-motion
// ============================================================
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const on = () => setReduced(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return reduced
}

// 默认弹簧（apple-design §4：临界阻尼，无过冲）
export const SPRING = { type: 'spring', bounce: 0, duration: 0.4 } as const
// 动量弹簧（仅手势带速度时用）
export const SPRING_BOUNCE = { type: 'spring', bounce: 0.2, duration: 0.4 } as const

// ============================================================
// 领域常量（配色改为 CSS 变量，浅深自适应）
// ============================================================
// 默认值（与 system.toml [state] 一致）；启动时由 setDimConfig(/api/config) 注入实际值，
// 确保前端可视化的健康带区间与后端评测口径同步（v3 起距健康区间连续距离）。
export interface DimEntry {
  key: 'valence' | 'energy' | 'satiety' | 'stress'
  label: string; lo: number; hi: number
  target: number; cssVar: string; good: 'high' | 'low'
}
let _DIMS: DimEntry[] = [
  { key: 'valence', label: '心情', lo: 0.62, hi: 1.0, target: 0.72, cssVar: '--valence', good: 'high' },
  { key: 'energy', label: '精力', lo: 0.60, hi: 1.0, target: 0.70, cssVar: '--energy', good: 'high' },
  { key: 'satiety', label: '饱腹', lo: 0.30, hi: 0.70, target: 0.65, cssVar: '--satiety', good: 'high' },
  { key: 'stress', label: '压力', lo: 0.0, hi: 0.30, target: 0.30, cssVar: '--stress', good: 'low' },
]
let _BAND = 0.10
// 注入后组件需重新渲染读取最新值——故组件用 getDims()/getBand() 取值而非静态 import 快照。
export const getDims = (): DimEntry[] => _DIMS
export const getBand = (): number => _BAND
/** 启动时注入 /api/config 的 dims/band，同步前端可视化的健康带区间。 */
export function setDimConfig(dims: DimEntry[], band: number) {
  _DIMS = dims
  _BAND = band
}
// 兼容旧 import（静态快照，注入前的默认值；需最新值请用 getDims/getBand）
export const DIMS = _DIMS
export const BAND = _BAND

export const VERDICTS: Record<string, { label: string; cssVar: string; icon: string }> = {
  converged: { label: '收敛稳定', cssVar: '--good', icon: '●' },
  oscillating: { label: '欠阻尼振荡', cssVar: '--warning', icon: '◐' },
  diverged: { label: '发散失控', cssVar: '--critical', icon: '▲' },
}

export const KIND_META: Record<string, { label: string; cssVar: string }> = {
  template: { label: '模板', cssVar: '--energy' },
  disturbance: { label: '扰动', cssVar: '--critical' },
  recovery: { label: '恢复', cssVar: '--good' },
  series: { label: '系列', cssVar: '--series' },
}

export const SLOT_NAMES = ['上午', '下午', '晚上', '深夜']

export const BIG5_FACETS: { domain: string; cssVar: string; facets: string[] }[] = [
  { domain: '开放性', cssVar: '--persona', facets: ['想象力', '审美', '情感丰富', '尝新', '思辨', '价值开放'] },
  { domain: '尽责性', cssVar: '--energy', facets: ['胜任感', '条理性', '尽职', '成就追求', '自律', '审慎'] },
  { domain: '外向性', cssVar: '--satiety', facets: ['热情', '群居性', '果断', '活跃', '寻求刺激', '积极情绪'] },
  { domain: '宜人性', cssVar: '--valence', facets: ['信任', '直率', '利他', '顺从', '谦逊', '同理心'] },
  { domain: '神经质', cssVar: '--stress', facets: ['焦虑', '愤怒敌意', '抑郁', '自我意识', '冲动性', '脆弱'] },
]
export const PREF_CATEGORIES = ['饮食', '休息', '户外', '旅行', '运动', '居家', '社交', '文化', '音乐', '学习', '自然']
