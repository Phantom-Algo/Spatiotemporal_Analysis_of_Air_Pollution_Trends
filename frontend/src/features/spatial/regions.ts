import type { RegionCode } from './types'

export interface RegionBounds {
  name: string
  west: number
  south: number
  east: number
  north: number
  // 仅用于断网时的地名参照，不参与格点定位或数据计算。
  city: { name: string; lat: number; lng: number }
}

export const regions: Record<RegionCode, RegionBounds> = {
  BTH: {
    name: '京津冀窗口', west: 113, south: 36, east: 120, north: 42,
    city: { name: '北京', lat: 39.825, lng: 116.235 },
  },
  YRD: {
    name: '长三角窗口', west: 116, south: 28, east: 122, north: 34,
    city: { name: '上海', lat: 31.23, lng: 121.47 },
  },
  PRD: {
    name: '珠三角窗口', west: 111, south: 21, east: 115, north: 24,
    city: { name: '广州', lat: 23.12884, lng: 113.259 },
  },
}
