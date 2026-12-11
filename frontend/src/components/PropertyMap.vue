<script setup lang="ts">
// Carte des biens : fond Plan IGN (Géoplateforme), un point par bien coloré selon son statut.
// Les biens sont situés au centre de leur commune : plusieurs biens peuvent se superposer.
import 'leaflet/dist/leaflet.css'

import L from 'leaflet'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import type { MapPoint } from '@/api/types'
import { formatPrice } from '@/utils/format'
import { STATUSES } from '@/utils/property'

const props = defineProps<{ points: MapPoint[] }>()
const router = useRouter()
const el = ref<HTMLDivElement | null>(null)
let map: L.Map | null = null
let layer: L.LayerGroup | null = null

const IGN_PLAN =
  'https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0' +
  '&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM&FORMAT=image/png' +
  '&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}'

// Popup construite avec des nœuds DOM (textContent) : les titres viennent des annonces.
function popup(p: MapPoint): HTMLElement {
  const box = document.createElement('div')
  const price = document.createElement('strong')
  price.textContent = formatPrice(p.price)
  const title = document.createElement('div')
  title.textContent = p.title ?? 'Sans titre'
  const status = document.createElement('div')
  status.textContent = STATUSES[p.status].label
  status.style.color = STATUSES[p.status].color
  const link = document.createElement('a')
  link.href = `/biens/${p.id}`
  link.textContent = 'Voir la fiche'
  link.addEventListener('click', (e) => {
    e.preventDefault()
    void router.push(`/biens/${p.id}`)
  })
  box.append(price, title, status, link)
  return box
}

function draw() {
  if (!map || !layer) return
  layer.clearLayers()
  // Décalage léger des points d'une même commune pour qu'ils restent cliquables.
  const seen = new Map<string, number>()
  const latlngs: L.LatLngExpression[] = []
  for (const p of props.points) {
    const key = `${p.lat.toFixed(4)},${p.lon.toFixed(4)}`
    const n = seen.get(key) ?? 0
    seen.set(key, n + 1)
    const angle = n * 2.4
    const radius = n === 0 ? 0 : 0.002 * Math.sqrt(n)
    const lat = p.lat + radius * Math.sin(angle)
    const lon = p.lon + radius * Math.cos(angle) * 1.5
    latlngs.push([lat, lon])
    L.circleMarker([lat, lon], {
      radius: 8,
      color: '#fff',
      weight: 2,
      fillColor: STATUSES[p.status].color,
      fillOpacity: 0.9,
    })
      .bindPopup(() => popup(p))
      .addTo(layer)
  }
  if (latlngs.length) map.fitBounds(L.latLngBounds(latlngs), { padding: [30, 30], maxZoom: 13 })
}

onMounted(() => {
  if (!el.value) return
  map = L.map(el.value, { scrollWheelZoom: true }).setView([47.47, -0.55], 9)
  L.tileLayer(IGN_PLAN, {
    maxZoom: 18,
    attribution: '© IGN – Géoplateforme',
  }).addTo(map)
  layer = L.layerGroup().addTo(map)
  draw()
})

watch(() => props.points, draw)

onBeforeUnmount(() => {
  map?.remove()
  map = null
})
</script>

<template>
  <div ref="el" class="map" />
</template>

<style scoped>
.map {
  height: min(70vh, 640px);
  border-radius: 12px;
  border: 1px solid var(--app-border);
  z-index: 0;
}
</style>
