import type { GridPoint } from './types'

type Rgb = readonly [number, number, number]

const neutral: Rgb = [226, 232, 240]
const concentrationLow: Rgb = [219, 234, 254]
const concentrationHigh: Rgb = [30, 58, 138]
const decrease: Rgb = [29, 78, 216]
const increase: Rgb = [194, 65, 12]

function blend(start: Rgb, end: Rgb, amount: number): string {
  const ratio = Math.max(0, Math.min(1, amount))
  const red = Math.round(start[0] + (end[0] - start[0]) * ratio)
  const green = Math.round(start[1] + (end[1] - start[1]) * ratio)
  const blue = Math.round(start[2] + (end[2] - start[2]) * ratio)
  return `rgb(${red}, ${green}, ${blue})`
}

export function concentrationColor(value: number, gridMax: number): string {
  return blend(concentrationLow, concentrationHigh, gridMax > 0 ? value / gridMax : 0)
}

export function differenceColor(delta: number, maxAbsoluteDelta: number): string {
  if (maxAbsoluteDelta === 0 || delta === 0) return blend(neutral, neutral, 0)
  return delta < 0
    ? blend(neutral, decrease, -delta / maxAbsoluteDelta)
    : blend(neutral, increase, delta / maxAbsoluteDelta)
}

export interface DeltaSummary {
  rise: number
  fall: number
  flat: number
  missing: number
  maxAbsoluteDelta: number
}

export function summarizeDeltas(points: readonly GridPoint[]): DeltaSummary {
  const summary: DeltaSummary = { rise: 0, fall: 0, flat: 0, missing: 0, maxAbsoluteDelta: 0 }
  for (const point of points) {
    const delta = point.delta
    if (delta === null) {
      summary.missing++
      continue
    }
    if (delta > 0) summary.rise++
    else if (delta < 0) summary.fall++
    else summary.flat++
    summary.maxAbsoluteDelta = Math.max(summary.maxAbsoluteDelta, Math.abs(delta))
  }
  return summary
}
