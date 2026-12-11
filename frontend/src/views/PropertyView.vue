<script setup lang="ts">
import Button from 'primevue/button'
import Message from 'primevue/message'
import ProgressSpinner from 'primevue/progressspinner'
import Select from 'primevue/select'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import { computed, ref, watch } from 'vue'

import { api, ApiError } from '@/api/client'
import type { PropertyDetail, PropertyNote, PropertyStatus } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { lastResultsQuery } from '@/utils/resultsMemory'
import {
  formatArea,
  formatDate,
  formatDateTime,
  formatPrice,
  PROPERTY_TYPE_LABELS,
} from '@/utils/format'
import {
  FEATURE_LABELS,
  HEATING_LABELS,
  priceDropPct,
  STATUS_OPTIONS,
  STATUSES,
} from '@/utils/property'

const props = defineProps<{ id: string }>()
// Retour aux résultats avec la recherche et l'onglet choisis avant d'ouvrir la fiche.
const backTo = { path: '/resultats', query: lastResultsQuery() }
const auth = useAuthStore()
const toast = useToast()
const confirm = useConfirm()

const p = ref<PropertyDetail | null>(null)
const error = ref<string | null>(null)
const photoIndex = ref(0)
const newNote = ref('')
const editing = ref<{ id: number; body: string } | null>(null)

const drop = computed(() => (p.value ? priceDropPct(p.value) : null))
const status = computed(() => (p.value ? STATUSES[p.value.status] : null))
const features = computed(() => {
  const a = p.value?.attributes ?? {}
  const tags: { label: string; severity: 'success' | 'secondary' | 'warn' }[] = []
  for (const [key, present] of Object.entries(a.features ?? {})) {
    tags.push({ label: present ? FEATURE_LABELS[key] ?? key : `Sans ${(FEATURE_LABELS[key] ?? key).toLowerCase()}`, severity: present ? 'success' : 'secondary' })
  }
  for (const h of a.heating ?? []) tags.push({ label: `Chauffage ${HEATING_LABELS[h] ?? h}`, severity: 'secondary' })
  if (a.buildable !== undefined) tags.push({ label: a.buildable ? 'Constructible' : 'Non constructible', severity: a.buildable ? 'success' : 'warn' })
  if (a.serviced !== undefined) tags.push({ label: a.serviced ? 'Viabilisé' : 'À viabiliser', severity: a.serviced ? 'success' : 'warn' })
  if (a.works) tags.push({ label: 'Travaux à prévoir', severity: 'warn' })
  if (a.year_built) tags.push({ label: `Construit en ${a.year_built}`, severity: 'secondary' })
  if (a.offre === 'terrain_maison') tags.push({ label: 'Offre terrain + maison', severity: 'secondary' })
  return tags
})

// Courbe des prix (SVG simple, sans bibliothèque).
const chart = computed(() => {
  const pts = p.value?.price_history ?? []
  if (pts.length < 2) return null
  const w = 320, h = 80, pad = 6
  const xs = pts.map((x) => new Date(x.observed_at).getTime())
  const ys = pts.map((x) => x.price)
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)]
  const [y0, y1] = [Math.min(...ys), Math.max(...ys)]
  const sx = (x: number) => pad + ((x - x0) / Math.max(x1 - x0, 1)) * (w - 2 * pad)
  const sy = (y: number) => h - pad - ((y - y0) / Math.max(y1 - y0, 1)) * (h - 2 * pad)
  const d = pts.map((pt, i) => `${i ? 'L' : 'M'}${sx(xs[i]).toFixed(1)},${sy(pt.price).toFixed(1)}`).join(' ')
  return { w, h, d }
})

const canEdit = (n: PropertyNote) => auth.isAdmin || n.user_id === auth.user?.id
const hideImage = (e: Event) => ((e.target as HTMLImageElement).style.visibility = 'hidden')

async function load() {
  error.value = null
  try {
    p.value = await api.get<PropertyDetail>(`/properties/${props.id}`)
    photoIndex.value = 0
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : String(e)
  }
}

async function setStatus(value: PropertyStatus) {
  try {
    p.value = await api.patch<PropertyDetail>(`/properties/${props.id}/status`, { status: value })
    toast.add({ severity: 'success', summary: `Statut : ${STATUSES[value].label}`, life: 2500 })
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Erreur', detail: (e as ApiError).message, life: 5000 })
  }
}

async function addNote() {
  if (!newNote.value.trim()) return
  try {
    await api.post(`/properties/${props.id}/notes`, { body: newNote.value })
    newNote.value = ''
    await load()
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Erreur', detail: (e as ApiError).message, life: 5000 })
  }
}

async function saveNote() {
  if (!editing.value) return
  await api.patch(`/properties/${props.id}/notes/${editing.value.id}`, { body: editing.value.body })
  editing.value = null
  await load()
}

function removeNote(n: PropertyNote) {
  confirm.require({
    message: 'Supprimer cette note ?',
    header: 'Confirmation',
    acceptProps: { label: 'Supprimer', severity: 'danger' },
    rejectProps: { label: 'Annuler', severity: 'secondary', outlined: true },
    accept: async () => {
      await api.delete(`/properties/${props.id}/notes/${n.id}`)
      await load()
    },
  })
}

watch(() => props.id, load, { immediate: true })
</script>

<template>
  <div class="page">
    <RouterLink :to="backTo" class="back"><i class="pi pi-arrow-left" /> Résultats</RouterLink>
    <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>
    <div v-else-if="!p" class="center"><ProgressSpinner /></div>

    <template v-else>
      <div class="page-header">
        <div>
          <h1>{{ p.title || PROPERTY_TYPE_LABELS[p.property_type] }}</h1>
          <div class="muted">
            <i class="pi pi-map-marker" /> {{ p.city ?? 'Lieu inconnu' }} {{ p.postal_code }}
          </div>
        </div>
        <div class="price-box">
          <div class="price">{{ formatPrice(p.price) }}</div>
          <div v-if="drop" class="small">
            <Tag :value="`−${drop} %`" severity="success" icon="pi pi-arrow-down" />
            <span class="muted"> au lieu de {{ formatPrice(p.previous_price) }}</span>
          </div>
        </div>
      </div>

      <div class="layout">
        <div class="main">
          <div class="gallery">
            <img
              v-if="p.photos.length"
              :src="p.photos[photoIndex]"
              alt=""
              referrerpolicy="no-referrer"
              class="hero"
              @error="hideImage"
            />
            <div v-else class="hero empty"><i class="pi pi-image" /></div>
            <div v-if="p.photos.length > 1" class="thumbs">
              <button
                v-for="(url, i) in p.photos"
                :key="url"
                type="button"
                :class="{ active: i === photoIndex }"
                :aria-label="`Photo ${i + 1}`"
                @click="photoIndex = i"
              >
                <img :src="url" alt="" loading="lazy" referrerpolicy="no-referrer" @error="hideImage" />
              </button>
            </div>
          </div>

          <section class="panel">
            <h2>Caractéristiques</h2>
            <dl class="facts">
              <dt>Type</dt><dd>{{ PROPERTY_TYPE_LABELS[p.property_type] }}</dd>
              <dt>Surface habitable</dt><dd>{{ formatArea(p.living_area) }}</dd>
              <dt>Terrain</dt><dd>{{ formatArea(p.land_area) }}</dd>
              <dt>Pièces</dt><dd>{{ p.rooms ?? '—' }}</dd>
              <dt>Chambres</dt><dd>{{ p.bedrooms ?? '—' }}</dd>
              <dt>DPE / GES</dt><dd>{{ p.dpe ?? '?' }} / {{ p.ges ?? '?' }}</dd>
              <dt>Première annonce</dt><dd>{{ formatDate(p.first_seen_at) }}</dd>
              <dt>Dernière mise à jour</dt><dd>{{ formatDate(p.last_seen_at) }}</dd>
            </dl>
            <div v-if="features.length" class="tags">
              <Tag v-for="f in features" :key="f.label" :value="f.label" :severity="f.severity" />
            </div>
            <p v-if="p.description" class="description">{{ p.description }}</p>
          </section>

          <section class="panel">
            <h2>Annonces ({{ p.listings.length }})</h2>
            <ul class="listings">
              <li v-for="l in p.listings" :key="l.id">
                <div>
                  <strong>{{ l.source_name }}</strong>
                  <Tag v-if="l.status === 'removed'" value="Retirée" severity="danger" class="ml" />
                  <div class="muted small">
                    Vue du {{ formatDate(l.first_seen_at) }} au {{ formatDate(l.last_seen_at) }}
                  </div>
                </div>
                <div class="right">
                  <strong>{{ formatPrice(l.price) }}</strong>
                  <a v-if="l.url" :href="l.url" target="_blank" rel="noopener noreferrer" class="small">
                    Voir l'annonce <i class="pi pi-external-link" />
                  </a>
                </div>
              </li>
            </ul>
          </section>
        </div>

        <aside class="side">
          <section class="panel">
            <h2>Suivi du foyer</h2>
            <Select
              :model-value="p.status"
              :options="STATUS_OPTIONS"
              option-label="label"
              option-value="value"
              fluid
              aria-label="Statut de suivi"
              @update:model-value="setStatus"
            />
            <Button
              v-if="p.status === 'ecarte'"
              label="Reprendre ce bien"
              icon="pi pi-replay"
              outlined
              fluid
              class="mt"
              @click="setStatus('a_consulter')"
            />
            <p v-if="p.status_changed_at" class="muted small">
              <Tag :value="status?.label" :severity="status?.severity" :icon="status?.icon" />
              par {{ p.status_changed_by ?? '—' }} le {{ formatDateTime(p.status_changed_at) }}
            </p>
            <details v-if="p.status_history.length > 1" class="small">
              <summary>Historique ({{ p.status_history.length }})</summary>
              <ul>
                <li v-for="h in [...p.status_history].reverse()" :key="h.changed_at">
                  {{ STATUSES[h.status].label }} — {{ h.user_name ?? '—' }}, {{ formatDateTime(h.changed_at) }}
                </li>
              </ul>
            </details>
          </section>

          <section class="panel">
            <h2>Notes</h2>
            <div v-for="n in p.notes" :key="n.id" class="note">
              <div class="muted small">{{ n.user_name ?? 'Ancien membre' }} · {{ formatDateTime(n.created_at) }}</div>
              <template v-if="editing?.id === n.id">
                <Textarea v-model="editing.body" auto-resize rows="2" fluid />
                <div class="row">
                  <Button label="Enregistrer" size="small" @click="saveNote" />
                  <Button label="Annuler" size="small" text @click="editing = null" />
                </div>
              </template>
              <template v-else>
                <p class="note-body">{{ n.body }}</p>
                <div v-if="canEdit(n)" class="row">
                  <Button icon="pi pi-pencil" text rounded size="small" aria-label="Modifier" @click="editing = { id: n.id, body: n.body }" />
                  <Button icon="pi pi-trash" text rounded size="small" severity="danger" aria-label="Supprimer" @click="removeNote(n)" />
                </div>
              </template>
            </div>
            <form class="grid" @submit.prevent="addNote">
              <Textarea v-model="newNote" auto-resize rows="2" placeholder="Ajouter une note pour le foyer…" fluid />
              <Button type="submit" label="Ajouter" icon="pi pi-plus" size="small" :disabled="!newNote.trim()" />
            </form>
          </section>

          <section class="panel">
            <h2>Recherches</h2>
            <p v-if="!p.matches.length" class="muted small">Ne correspond à aucune recherche active.</p>
            <div v-for="m in p.matches" :key="m.search_id" class="match">
              <RouterLink :to="{ path: '/resultats', query: { recherche: m.search_id, vue: 'tous' } }">
                {{ m.search_name }}
              </RouterLink>
              <ul v-if="m.to_check.length" class="to-check">
                <li v-for="c in m.to_check" :key="c"><i class="pi pi-question-circle" /> {{ c }}</li>
              </ul>
              <div v-else class="small ok"><i class="pi pi-check" /> Tous les critères sont vérifiés</div>
            </div>
          </section>

          <section class="panel">
            <h2>Historique des prix</h2>
            <svg v-if="chart" :viewBox="`0 0 ${chart.w} ${chart.h}`" class="chart" role="img" aria-label="Évolution du prix">
              <path :d="chart.d" fill="none" stroke="var(--p-primary-600)" stroke-width="2" />
            </svg>
            <ul class="prices small">
              <li v-for="h in [...p.price_history].reverse()" :key="h.observed_at">
                <strong>{{ formatPrice(h.price) }}</strong> <span class="muted">{{ formatDate(h.observed_at) }}</span>
              </li>
            </ul>
          </section>
        </aside>
      </div>
    </template>
  </div>
</template>

<style scoped>
.back {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  margin-bottom: 0.75rem;
  text-decoration: none;
}
.price-box {
  text-align: right;
}
.price {
  font-size: 1.6rem;
  font-weight: 700;
}
.layout {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(280px, 1fr);
  gap: 1rem;
  align-items: start;
}
@media (max-width: 900px) {
  .layout {
    grid-template-columns: 1fr;
  }
}
.main,
.side {
  display: grid;
  gap: 1rem;
}
h2 {
  margin: 0 0 0.75rem;
  font-size: 1.05rem;
}
.gallery {
  display: grid;
  gap: 0.5rem;
}
.hero {
  width: 100%;
  aspect-ratio: 16 / 10;
  object-fit: cover;
  border-radius: 12px;
  background: #e2e8f0;
}
.hero.empty {
  display: grid;
  place-items: center;
  font-size: 3rem;
  color: #94a3b8;
}
.thumbs {
  display: flex;
  gap: 0.4rem;
  overflow-x: auto;
}
.thumbs button {
  border: 2px solid transparent;
  border-radius: 8px;
  padding: 0;
  background: none;
  cursor: pointer;
  flex: 0 0 auto;
}
.thumbs button.active {
  border-color: var(--p-primary-600);
}
.thumbs img {
  width: 88px;
  height: 64px;
  object-fit: cover;
  border-radius: 6px;
  display: block;
}
.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 0.35rem 1rem;
  margin: 0 0 0.75rem;
}
.facts dt {
  color: var(--app-muted);
}
.facts dd {
  margin: 0;
  font-weight: 600;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.3rem;
}
.description {
  white-space: pre-line;
  line-height: 1.5;
}
.listings {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.6rem;
}
.listings li {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 0.6rem;
  border-bottom: 1px solid var(--app-border);
}
.listings li:last-child {
  border-bottom: none;
}
.right {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.2rem;
}
.small {
  font-size: 0.85rem;
}
.ml {
  margin-left: 0.4rem;
}
.mt {
  margin-top: 0.5rem;
}
.note {
  border-bottom: 1px solid var(--app-border);
  padding-bottom: 0.5rem;
  margin-bottom: 0.5rem;
}
.note-body {
  white-space: pre-line;
  margin: 0.25rem 0;
}
.row {
  display: flex;
  gap: 0.25rem;
}
.match + .match {
  margin-top: 0.75rem;
}
.to-check {
  list-style: none;
  margin: 0.35rem 0 0;
  padding: 0.4rem 0.5rem;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 8px;
  font-size: 0.8rem;
  color: #92400e;
}
.ok {
  color: #15803d;
  margin-top: 0.25rem;
}
.chart {
  width: 100%;
  height: 80px;
}
.prices {
  list-style: none;
  margin: 0.5rem 0 0;
  padding: 0;
}
.center {
  display: grid;
  place-items: center;
  padding: 3rem;
}
</style>
