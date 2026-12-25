export type RegionCode = 'BTH' | 'YRD' | 'PRD'

export interface GridPoint {
  id: number
  lat: number
  lng: number
  value: number
  baseValue: number | null
  delta: number | null
}

export interface GridResponse {
  region: RegionCode
  month: string
  pollutant: string
  unit: string
  baseMonth: string | null
  points: GridPoint[]
}

export type SpatialLayer = 'concentration' | 'difference'
