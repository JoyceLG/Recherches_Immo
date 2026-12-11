<script setup lang="ts">
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Paginator, { type PageState } from 'primevue/paginator'
import ProgressSpinner from 'primevue/progressspinner'
import Select from 'primevue/select'
import { useToast } from 'primevue/usetoast'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '@/api/client'
import type {
  MapPoint,
  PropertyPage,
  PropertyStatus,
  PropertySummary,
  PropertyType,
  Search,
} from '@/api/types'
import PropertyCard from '@/components/PropertyCard.vue'
import PropertyMap from '@/components/PropertyMap.vue'
import { PROPERTY_TYPE_LABELS } from '@/utils/format'
import { STATUS_ORDER, STATUSES } from '@/utils/property'
import { initialResultsQuery, rememberResultsQuery } from '@/utils/resultsMemory'

type View = 'nouveaux' | 'a_consulter' | 'favoris' | 'tous' | 'ecartes' | 'pipeline' | 'carte'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const PAGE_SIZE = 24
// « Tous » : tout sauf les biens écartés, qui ont leur propre onglet (et peuvent être repris).
const ACTIVE_STATUSES = STATUS_ORDER.filter((s) => s !== 'ecarte').join(',')
const VIEW_STATUS: Record<View, string | undefined> = {
  nouveaux: 'nouveau',
  a_consulter: 'a_consulter',
  favoris: 'favori',
  tous: ACTIVE_STATUSES,
  ecartes: 'ecarte',
  pipeline: undefined,
  carte: ACTIVE_STATUSES,
}

// Sans paramètres dans l'URL (menu, lien « Résultats » de la fiche) : on reprend la dernière vue.
const initial = initialResultsQuery(route.query)
const searches = ref<Search[]>([])
const searchId = ref<number | null>(initial.recherche ? Number(initial.recherche) : null)
const view = ref<View>((initial.vue as View) || 'nouveaux')
const sort = ref<string>(initial.tri || 'recent')
const q = ref<string>(initial.q || '')
const propertyType = ref<PropertyType | null>((initial.type as PropertyType) || null)
const first = ref(0)

const items = ref<PropertySummary[]>([])
const points = ref<MapPoint[]>([])
const total = ref(0)
const counts = ref<Partial<Record<PropertyStatus, number>>>({})
const loading = ref(false)

const searchOptions = computed(() => [
  { id: null, name: 'Tous les biens' },
  ...searches.value.map((s) => ({ id: s.id, name: s.active ? s.name : `${s.name} (en pause)` })),
])
const typeOptions = Object.entries(PROPERTY_TYPE_LABELS).map(([value, label]) => ({ value, label }))
const sortOptions = [
  { value: 'recent', label: 'Plus récents' },
  { value: 'price_asc', label: 'Prix croissant' },
  { value: 'price_desc', label: 'Prix décroissant' },
  { value: 'price_drop', label: 'Baisses de prix' },
]
const count = (...statuses: PropertyStatus[]) =>
  statuses.reduce((n, s) => n + (counts.value[s] ?? 0), 0)
const tabs = computed<{ value: View; label: string; icon: string; count?: number }[]>(() => [
  { value: 'nouveaux', label: 'Nouveaux', icon: 'pi pi-sparkles', count: count('nouveau') },
  { value: 'a_consulter', label: 'À consulter', icon: 'pi pi-eye', count: count('a_consulter') },
  { value: 'favoris', label: 'Favoris', icon: 'pi pi-star', count: count('favori') },
  {
    value: 'tous',
    label: 'Tous',
    icon: 'pi pi-th-large',
    count: count(...STATUS_ORDER.filter((s) => s !== 'ecarte')),
  },
  { value: 'ecartes', label: 'Écartés', icon: 'pi pi-ban', count: count('ecarte') },
  { value: 'pipeline', label: 'Pipeline', icon: 'pi pi-sitemap' },
  { value: 'carte', label: 'Carte', icon: 'pi pi-map' },
])
const columns = computed(() =>
  STATUS_ORDER.map((s) => ({ status: s, meta: STATUSES[s], items: items.value.filter((p) => p.status === s) })),
)

function filters() {
  return {
    search_id: searchId.value,
    q: q.value,
    property_type: propertyType.value,
  }
}

async function load() {
  loading.value = true
  try {
    if (view.value === 'carte') {
      const [page, map] = await Promise.all([
        api.get<PropertyPage>('/properties', { ...filters(), limit: 1 }),
        api.get<MapPoint[]>('/properties/map', { ...filters(), status: VIEW_STATUS.carte }),
      ])
      counts.value = page.counts
      points.value = map
      return
    }
    const page = await api.get<PropertyPage>('/properties', {
      ...filters(),
      status: VIEW_STATUS[view.value],
      sort: sort.value,
      limit: view.value === 'pipeline' ? 200 : PAGE_SIZE,
      offset: view.value === 'pipeline' ? 0 : first.value,
    })
    items.value = page.items
    total.value = page.total
    counts.value = page.counts
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Erreur', detail: (e as ApiError).message, life: 5000 })
  } finally {
    loading.value = false
  }
}

async function setStatus(p: PropertySummary, status: PropertyStatus) {
  try {
    await api.patch(`/properties/${p.id}/status`, { status })
    toast.add({ severity: 'success', summary: STATUSES[status].label, detail: p.title ?? '', life: 2500 })
    await load()
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Erreur', detail: (e as ApiError).message, life: 5000 })
  }
}

function onPage(e: PageState) {
  first.value = e.first
  void load()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function syncUrl() {
  const query: Record<string, string> = { vue: view.value }
  if (searchId.value != null) query.recherche = String(searchId.value)
  if (sort.value !== 'recent') query.tri = sort.value
  if (q.value) query.q = q.value
  if (propertyType.value) query.type = propertyType.value
  rememberResultsQuery(query)
  void router.replace({ query })
}

let timer: ReturnType<typeof setTimeout> | undefined
watch([searchId, view, sort, q, propertyType], () => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    first.value = 0
    syncUrl()
    void load()
  }, 250)
})

// Clic sur « Résultats » dans le menu alors qu'on y est déjà : on remet la vue dans l'URL.
watch(
  () => route.query,
  (query) => {
    if (!Object.keys(query).length) syncUrl()
  },
)

onMounted(async () => {
  syncUrl()
  searches.value = await api.get<Search[]>('/searches')
  // Recherche supprimée entre-temps : retour à « Tous les biens ».
  if (searchId.value !== null && !searches.value.some((s) => s.id === searchId.value)) {
    searchId.value = null
    return
  }
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Résultats</h1>
      <Select
        v-model="searchId"
        :options="searchOptions"
        option-label="name"
        option-value="id"
        aria-label="Recherche"
        class="search-select"
      />
    </div>

    <nav class="tabs" aria-label="Vues">
      <button
        v-for="t in tabs"
        :key="t.value"
        type="button"
        class="tab"
        :class="{ active: view === t.value }"
        @click="view = t.value"
      >
        <i :class="t.icon" />
        <span>{{ t.label }}</span>
        <span v-if="t.count !== undefined" class="count">{{ t.count }}</span>
      </button>
    </nav>

    <div class="row filters">
      <IconField>
        <InputIcon class="pi pi-search" />
        <InputText v-model="q" placeholder="Titre, ville, code postal, description" />
      </IconField>
      <Select v-model="propertyType" :options="typeOptions" option-label="label" option-value="value" placeholder="Type" show-clear />
      <Select v-if="view !== 'carte' && view !== 'pipeline'" v-model="sort" :options="sortOptions" option-label="label" option-value="value" aria-label="Tri" />
      <span v-if="view !== 'carte' && view !== 'pipeline'" class="muted">{{ total }} bien(s)</span>
    </div>

    <Message v-if="!loading && searchId === null && !searches.length" severity="info" :closable="false" class="mb">
      Créez une recherche pour ne voir que les biens qui correspondent à vos critères.
      <RouterLink to="/recherches/nouvelle">Nouvelle recherche</RouterLink>
    </Message>

    <div v-if="loading && !items.length && view !== 'carte'" class="center"><ProgressSpinner /></div>

    <template v-else-if="view === 'carte'">
      <PropertyMap :points="points" />
      <p class="muted small">
        {{ points.length }} bien(s) situé(s) au centre de leur commune (les adresses exactes sont
        rarement publiées). Les biens écartés ne sont pas affichés.
      </p>
    </template>

    <div v-else-if="view === 'pipeline'" class="pipeline">
      <section v-for="col in columns" :key="col.status" class="column">
        <h2 :style="{ borderColor: col.meta.color }">
          <i :class="col.meta.icon" :style="{ color: col.meta.color }" />
          {{ col.meta.label }} <span class="muted">{{ col.items.length }}</span>
        </h2>
        <PropertyCard
          v-for="p in col.items"
          :key="p.id"
          :property="p"
          compact
          @status="(s) => setStatus(p, s)"
        />
        <p v-if="!col.items.length" class="muted small empty">Aucun bien</p>
      </section>
    </div>

    <template v-else>
      <p v-if="view === 'ecartes' && items.length" class="muted">
        Biens écartés par le foyer. « Reprendre » les remet dans l'onglet <em>À consulter</em>.
      </p>
      <p v-if="!items.length" class="muted">Aucun bien dans cette vue pour l'instant.</p>
      <div class="cards">
        <PropertyCard v-for="p in items" :key="p.id" :property="p" @status="(s) => setStatus(p, s)" />
      </div>
      <Paginator v-if="total > PAGE_SIZE" :rows="PAGE_SIZE" :total-records="total" :first="first" @page="onPage" />
    </template>
  </div>
</template>

<style scoped>
.search-select {
  min-width: 16rem;
}
.tabs {
  display: flex;
  gap: 0.25rem;
  border-bottom: 1px solid var(--app-border);
  margin-bottom: 1rem;
  overflow-x: auto;
}
.tab {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.6rem 0.9rem;
  border: none;
  border-bottom: 2px solid transparent;
  background: none;
  color: #334155;
  font: inherit;
  cursor: pointer;
  white-space: nowrap;
}
.tab.active {
  border-bottom-color: var(--p-primary-600);
  color: var(--p-primary-800);
  font-weight: 600;
}
.count {
  background: #f1f5f9;
  border-radius: 999px;
  padding: 0 0.5rem;
  font-size: 0.8rem;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  align-items: center;
  margin-bottom: 1rem;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 1rem;
  margin-bottom: 1rem;
}
.pipeline {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(240px, 1fr);
  gap: 0.75rem;
  overflow-x: auto;
  padding-bottom: 0.5rem;
}
.column {
  background: #eef2f5;
  border-radius: 12px;
  padding: 0.6rem;
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
  align-self: start;
}
.column h2 {
  font-size: 0.95rem;
  margin: 0;
  padding: 0.25rem 0.25rem 0.5rem;
  border-bottom: 3px solid;
}
.center {
  display: grid;
  place-items: center;
  padding: 3rem;
}
.small {
  font-size: 0.85rem;
}
.empty {
  text-align: center;
}
.mb {
  margin-bottom: 1rem;
}
</style>
