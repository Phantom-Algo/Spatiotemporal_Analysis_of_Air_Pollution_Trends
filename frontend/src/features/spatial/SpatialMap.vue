<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as L from 'leaflet'
import type { GridResponse, RegionCode, SpatialLayer } from './types'
import { regions } from './regions'
import { concentrationColor, differenceColor, summarizeDeltas } from './visualEncoding'
import 'leaflet/dist/leaflet.css'

const props = withDefaults(defineProps<{
  grid: GridResponse | null
  gridMax?: number
  layer?: SpatialLayer
  region?: RegionCode
}>(), {
  gridMax: 0,
  layer: 'concentration',
})

const container = ref<HTMLElement | null>(null)
const activeRegion = computed(() => props.region ?? props.grid?.region ?? 'BTH')
const regionName = computed(() => regions[activeRegion.value].name)
const visibleGrid = computed(() => props.grid?.region === activeRegion.value ? props.grid : null)
const differenceReady = computed(() => props.layer === 'difference' && visibleGrid.value?.baseMonth != null)
const deltaSummary = computed(() => differenceReady.value && visibleGrid.value
  ? summarizeDeltas(visibleGrid.value.points)
  : null)
const completeDifference = computed(() => differenceReady.value && deltaSummary.value?.missing === 0)
const highlightRising = ref(false)

let map: L.Map | null = null
let pointLayer: L.LayerGroup | null = null
let referenceLayer: L.LayerGroup | null = null
let resizeObserver: ResizeObserver | null = null

function boundsFor(region: RegionCode): L.LatLngBounds {
  const { south, west, north, east } = regions[region]
  return L.latLngBounds([south, west], [north, east])
}

function drawReference(region: RegionCode): void {
  if (!map || !referenceLayer) return
  referenceLayer.clearLayers()
  const { south, west, north, east, city } = regions[region]
  const lineStyle: L.PolylineOptions = { color: '#64748b', weight: 1, opacity: 0.5, interactive: false }

  for (let lat = Math.ceil(south); lat <= north; lat++) {
    L.polyline([[lat, west], [lat, east]], lineStyle).addTo(referenceLayer)
    if (lat < north) {
      L.marker([lat, west], {
        icon: L.divIcon({
          className: 'spatial-map__coordinate', html: `${lat}°N`,
          iconSize: [36, 16], iconAnchor: [-5, 8],
        }),
        interactive: false, keyboard: false,
      }).addTo(referenceLayer)
    }
  }
  for (let lng = Math.ceil(west); lng <= east; lng++) {
    L.polyline([[south, lng], [north, lng]], lineStyle).addTo(referenceLayer)
    if (lng < east) {
      L.marker([south, lng], {
        icon: L.divIcon({
          className: 'spatial-map__coordinate', html: `${lng}°E`,
          iconSize: [36, 16], iconAnchor: [18, -3],
        }),
        interactive: false, keyboard: false,
      }).addTo(referenceLayer)
    }
  }
  L.rectangle(boundsFor(region), {
    color: '#334155', weight: 2, fill: false, interactive: false,
  }).addTo(referenceLayer)
  L.marker([city.lat, city.lng], {
    icon: L.divIcon({
      className: 'spatial-map__city', html: city.name,
      iconSize: [56, 20], iconAnchor: [28, 10],
    }),
    interactive: false, keyboard: false,
  }).addTo(referenceLayer)
}

function showRegion(region: RegionCode): void {
  if (!map) return
  map.closePopup()
  drawReference(region)
  map.fitBounds(boundsFor(region), { padding: [20, 20] })
}

function drawPoints(): void {
  if (!map || !pointLayer) return
  map.closePopup()
  pointLayer.clearLayers()
  const grid = visibleGrid.value
  if (!grid) return
  const comparing = props.layer === 'difference'
  if (comparing && !completeDifference.value) return
  if (!comparing && props.gridMax <= 0) return
  const maxAbsoluteDelta = deltaSummary.value?.maxAbsoluteDelta ?? 0
  const precision = grid.pollutant === 'co' ? 3 : 2

  for (const point of grid.points) {
    const color = comparing
      ? differenceColor(point.delta!, maxAbsoluteDelta)
      : concentrationColor(point.value, props.gridMax)
    const dimmed = comparing && highlightRising.value && point.delta! <= 0
    const marker = L.circleMarker([point.lat, point.lng], {
      radius: 4,
      color: '#475569',
      weight: 0.75,
      opacity: dimmed ? 0.2 : 1,
      fillColor: color,
      fillOpacity: dimmed ? 0.1 : 0.85,
    })
    marker.on('click', () => {
      const details = document.createElement('div')
      details.className = 'spatial-map__details'
      const rows = [
        `格点 ${point.id}`,
        `东经 ${point.lng.toFixed(4)}° · 北纬 ${point.lat.toFixed(4)}°`,
        `${grid.month}：${point.value.toFixed(precision)} ${grid.unit}`,
      ]
      if (comparing) {
        rows.push(`${grid.baseMonth}：${point.baseValue!.toFixed(precision)} ${grid.unit}`)
        const delta = point.delta!
        rows.push(`差值：${delta > 0 ? '+' : ''}${delta.toFixed(precision)} ${grid.unit}`)
      }
      for (const row of rows) {
        const line = document.createElement('div')
        line.textContent = row
        details.appendChild(line)
      }
      marker.bindPopup(details).openPopup()
    })
    marker.addTo(pointLayer)
  }
}

function toggleRising(): void {
  highlightRising.value = !highlightRising.value
  drawPoints()
}

onMounted(() => {
  if (!container.value) return
  map = L.map(container.value, { preferCanvas: true, zoomControl: true })
  map.attributionControl.addAttribution('数据：CAQRA 再分析数据')
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; OpenStreetMap contributors',
    errorTileUrl: 'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=',
  }).addTo(map)
  referenceLayer = L.layerGroup().addTo(map)
  pointLayer = L.layerGroup().addTo(map)
  showRegion(activeRegion.value)
  drawPoints()

  resizeObserver = new ResizeObserver(() => map?.invalidateSize())
  resizeObserver.observe(container.value)
})

watch(activeRegion, (region, previousRegion) => {
  if (region === previousRegion) return
  highlightRising.value = false
  showRegion(region)
  drawPoints()
})

watch([() => props.grid, () => props.gridMax, () => props.layer], () => {
  highlightRising.value = false
  drawPoints()
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  map?.remove()
  map = null
  pointLayer = null
  referenceLayer = null
})
</script>

<template>
  <section class="spatial-map" :aria-label="`${regionName}格点地图`">
    <div ref="container" class="spatial-map__canvas" />
    <div class="spatial-map__region">{{ regionName }}</div>
    <div v-if="visibleGrid && props.layer === 'concentration' && props.gridMax > 0" class="spatial-map__legend">
      <div>浓度 · {{ visibleGrid.unit }}</div>
      <div class="spatial-map__scale spatial-map__scale--concentration" />
      <div class="spatial-map__scale-labels">
        <span>0</span><span>{{ props.gridMax.toFixed(visibleGrid.pollutant === 'co' ? 3 : 2) }}</span>
      </div>
    </div>
    <template v-if="visibleGrid && props.layer === 'difference' && completeDifference && deltaSummary">
      <div class="spatial-map__statistics">
        <button type="button" :aria-pressed="highlightRising" :disabled="deltaSummary.rise === 0" @click="toggleRising">
          升高 {{ deltaSummary.rise }}
        </button>
        <span>降低 {{ deltaSummary.fall }}</span>
        <span>持平 {{ deltaSummary.flat }}</span>
      </div>
      <div class="spatial-map__legend">
        <div>{{ visibleGrid.month }} − {{ visibleGrid.baseMonth }} · {{ visibleGrid.unit }}</div>
        <div v-if="deltaSummary.maxAbsoluteDelta > 0" class="spatial-map__scale spatial-map__scale--difference" />
        <div v-else class="spatial-map__scale spatial-map__scale--zero" />
        <div class="spatial-map__scale-labels">
          <span v-if="deltaSummary.maxAbsoluteDelta > 0">−{{ deltaSummary.maxAbsoluteDelta.toFixed(visibleGrid.pollutant === 'co' ? 3 : 2) }}</span>
          <span>0</span>
          <span v-if="deltaSummary.maxAbsoluteDelta > 0">+{{ deltaSummary.maxAbsoluteDelta.toFixed(visibleGrid.pollutant === 'co' ? 3 : 2) }}</span>
        </div>
      </div>
    </template>
    <div v-if="visibleGrid && ((props.layer === 'concentration' && props.gridMax <= 0) || (props.layer === 'difference' && !completeDifference))" class="spatial-map__notice">
      {{ props.layer === 'difference' ? '差值数据未就绪' : '浓度色标未就绪' }}
    </div>
  </section>
</template>

<style>
.spatial-map {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 360px;
  background: #f1f5f9;
}

.spatial-map__canvas {
  width: 100%;
  height: 100%;
  min-height: 360px;
  background: #f1f5f9;
}

.spatial-map__region {
  position: absolute;
  z-index: 1000;
  top: 12px;
  left: 52px;
  padding: 5px 9px;
  border-radius: 4px;
  background: rgb(255 255 255 / 90%);
  color: #1e293b;
  font-size: 13px;
  pointer-events: none;
}

.spatial-map__details {
  line-height: 1.6;
}

.spatial-map__legend,
.spatial-map__statistics,
.spatial-map__notice {
  position: absolute;
  z-index: 1000;
  border-radius: 4px;
  background: rgb(255 255 255 / 94%);
  color: #1e293b;
  font: 12px/1.4 sans-serif;
}

.spatial-map__legend {
  bottom: 22px;
  left: 12px;
  min-width: 178px;
  padding: 8px 10px;
  pointer-events: none;
}

.spatial-map__scale {
  height: 10px;
  margin-top: 6px;
  border-radius: 2px;
}

.spatial-map__scale--concentration {
  background: linear-gradient(to right, rgb(219 234 254), rgb(30 58 138));
}

.spatial-map__scale--difference {
  background: linear-gradient(to right, rgb(29 78 216), rgb(226 232 240) 50%, rgb(194 65 12));
}

.spatial-map__scale--zero {
  background: rgb(226 232 240);
}

.spatial-map__scale-labels {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-top: 3px;
}

.spatial-map__statistics {
  top: 12px;
  right: 12px;
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 6px 8px;
}

.spatial-map__statistics button {
  border: 0;
  border-radius: 3px;
  padding: 3px 5px;
  background: #fff1e6;
  color: #9a3412;
  cursor: pointer;
}

.spatial-map__statistics button[aria-pressed='true'] {
  background: #c2410c;
  color: #fff;
}

.spatial-map__statistics button:disabled {
  opacity: 0.5;
  cursor: default;
}

.spatial-map__notice {
  bottom: 22px;
  left: 12px;
  padding: 8px 10px;
}

.spatial-map__coordinate {
  color: #334155;
  font: 11px/16px sans-serif;
  white-space: nowrap;
  text-shadow: 0 1px 2px #fff, 0 -1px 2px #fff;
  pointer-events: none;
}

.spatial-map__city {
  border-radius: 3px;
  background: rgb(255 255 255 / 85%);
  color: #0f172a;
  font: 600 12px/20px sans-serif;
  text-align: center;
  white-space: nowrap;
  pointer-events: none;
}
</style>
