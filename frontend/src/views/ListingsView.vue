<script setup lang="ts">
import Column from 'primevue/column'
import DataTable, { type DataTablePageEvent } from 'primevue/datatable'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import Tag from 'primevue/tag'
import { onMounted, ref, watch } from 'vue'

import { api } from '@/api/client'
import type { Listing, ListingPage, Source } from '@/api/types'
import { formatArea, formatDateTime, formatPrice, PROPERTY_TYPE_LABELS } from '@/utils/format'

const rows = ref<Listing[]>([])
const total = ref(0)
const loading = ref(false)
const first = ref(0)
const pageSize = ref(25)
const q = ref('')
const propertyType = ref<string | null>(null)
const sourceId = ref<number | null>(null)
const sources = ref<Source[]>([])

const hideImage = (e: Event) => ((e.target as HTMLImageElement).style.visibility = 'hidden')
const typeOptions = Object.entries(PROPERTY_TYPE_LABELS).map(([value, label]) => ({ value, label }))
const sourceName = (id: number) => sources.value.find((s) => s.id === id)?.name ?? `#${id}`

async function load() {
  loading.value = true
  try {
    const page = await api.get<ListingPage>('/listings', {
      q: q.value,
      property_type: propertyType.value,
      source_id: sourceId.value,
      limit: pageSize.value,
      offset: first.value,
    })
    rows.value = page.items
    total.value = page.total
  } finally {
    loading.value = false
  }
}

function onPage(e: DataTablePageEvent) {
  first.value = e.first
  pageSize.value = e.rows
  void load()
}

let timer: ReturnType<typeof setTimeout> | undefined
watch([q, propertyType, sourceId], () => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    first.value = 0
    void load()
  }, 300)
})

onMounted(async () => {
  sources.value = await api.get<Source[]>('/sources')
  await load()
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Annonces collectées</h1>
      <span class="muted">{{ total }} annonce(s)</span>
    </div>
    <p class="muted">
      Vue brute des annonces, par source. Les annonces d'un même bien publiées sur plusieurs sites
      sont regroupées dans les <RouterLink to="/resultats">Résultats</RouterLink>, avec le suivi du
      foyer et la fiche détaillée.
    </p>
    <div class="row filters">
      <IconField>
        <InputIcon class="pi pi-search" />
        <InputText v-model="q" placeholder="Titre, ville, code postal" />
      </IconField>
      <Select v-model="propertyType" :options="typeOptions" option-label="label" option-value="value" placeholder="Type" show-clear />
      <Select v-model="sourceId" :options="sources" option-label="name" option-value="id" placeholder="Source" show-clear />
    </div>
    <DataTable
      :value="rows"
      :loading="loading"
      lazy
      paginator
      :rows="pageSize"
      :first="first"
      :total-records="total"
      :rows-per-page-options="[25, 50, 100]"
      striped-rows
      @page="onPage"
    >
      <template #empty>Aucune annonce pour l'instant.</template>
      <Column header="">
        <template #body="{ data }">
          <img v-if="data.photos[0]" :src="data.photos[0]" class="thumb" alt="" loading="lazy" referrerpolicy="no-referrer" @error="hideImage" />
          <div v-else class="thumb" />
        </template>
      </Column>
      <Column header="Annonce">
        <template #body="{ data }">
          <a v-if="data.url" :href="data.url" target="_blank" rel="noopener noreferrer">{{ data.title || 'Sans titre' }}</a>
          <span v-else>{{ data.title || 'Sans titre' }}</span>
          <div class="muted small">{{ sourceName(data.source_id) }}</div>
        </template>
      </Column>
      <Column header="Type">
        <template #body="{ data }"><Tag :value="PROPERTY_TYPE_LABELS[data.property_type]" severity="secondary" /></template>
      </Column>
      <Column header="Prix">
        <template #body="{ data }">
          <strong>{{ formatPrice(data.price) }}</strong>
          <div v-if="data.price_changed_at" class="small"><Tag value="Prix modifié" severity="warn" /></div>
        </template>
      </Column>
      <Column header="Surface"><template #body="{ data }">{{ formatArea(data.living_area) }}</template></Column>
      <Column header="Terrain"><template #body="{ data }">{{ formatArea(data.land_area) }}</template></Column>
      <Column header="Lieu">
        <template #body="{ data }">{{ data.city ?? '—' }} <span class="muted">{{ data.postal_code }}</span></template>
      </Column>
      <Column header="Vue le"><template #body="{ data }">{{ formatDateTime(data.first_seen_at) }}</template></Column>
    </DataTable>
  </div>
</template>

<style scoped>
.filters {
  margin-bottom: 1rem;
}
.small {
  font-size: 0.8rem;
}
</style>
