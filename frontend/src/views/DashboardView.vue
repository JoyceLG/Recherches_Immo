<script setup lang="ts">
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Message from 'primevue/message'
import Tag from 'primevue/tag'
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/client'
import type { JobRun, ListingPage, Search, Source } from '@/api/types'
import { formatDateTime, JOB_STATUS } from '@/utils/format'

const sources = ref<Source[]>([])
const searches = ref<Search[]>([])
const runs = ref<JobRun[]>([])
const listingsTotal = ref(0)
const loading = ref(true)

const sourceName = (id: number | null) => sources.value.find((s) => s.id === id)?.name ?? '—'
const enabledSources = computed(() => sources.value.filter((s) => s.enabled).length)
const failingSources = computed(() => sources.value.filter((s) => s.last_error))

onMounted(async () => {
  try {
    const [s, se, r, l] = await Promise.all([
      api.get<Source[]>('/sources'),
      api.get<Search[]>('/searches'),
      api.get<JobRun[]>('/jobs/runs', { limit: 8 }),
      api.get<ListingPage>('/listings', { limit: 1 }),
    ])
    sources.value = s
    searches.value = se
    runs.value = r
    listingsTotal.value = l.total
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Tableau de bord</h1>
    </div>

    <Message v-if="!loading && enabledSources === 0" severity="info" :closable="false" class="mb">
      Aucune source active. Créez vos alertes sur les portails avec l'adresse de la boîte dédiée,
      puis activez les sources correspondantes.
      <RouterLink to="/sources">Configurer les sources</RouterLink>
    </Message>
    <Message v-for="s in failingSources" :key="s.id" severity="warn" :closable="false" class="mb">
      <strong>{{ s.name }}</strong> : {{ s.last_error }}
      <span v-if="s.auto_disabled"> (source désactivée automatiquement)</span>
    </Message>

    <div class="grid grid-4 mb">
      <div class="panel">
        <div class="muted">Annonces collectées</div>
        <div class="stat">{{ listingsTotal }}</div>
      </div>
      <div class="panel">
        <div class="muted">Recherches actives</div>
        <div class="stat">{{ searches.filter((s) => s.active).length }}</div>
      </div>
      <div class="panel">
        <div class="muted">Sources actives</div>
        <div class="stat">{{ enabledSources }} / {{ sources.length }}</div>
      </div>
    </div>

    <div class="panel">
      <div class="page-header">
        <h2>Dernières collectes</h2>
        <RouterLink to="/journal"><Button label="Tout le journal" text size="small" /></RouterLink>
      </div>
      <DataTable :value="runs" :loading="loading" size="small">
        <template #empty>Aucune collecte pour l'instant.</template>
        <Column header="Date"><template #body="{ data }">{{ formatDateTime(data.started_at) }}</template></Column>
        <Column header="Source"><template #body="{ data }">{{ sourceName(data.source_id) }}</template></Column>
        <Column header="Statut">
          <template #body="{ data }">
            <Tag :value="JOB_STATUS[data.status].label" :severity="JOB_STATUS[data.status].severity" />
          </template>
        </Column>
        <Column field="items_found" header="Trouvées" />
        <Column field="items_new" header="Nouvelles" />
      </DataTable>
    </div>

    <p class="muted">
      Les métriques de marché (prix au m², tendance, comparaison avec les ventes DVF) arriveront au
      lot 3.
    </p>
  </div>
</template>

<style scoped>
.mb {
  margin-bottom: 1rem;
}
h2 {
  margin: 0;
  font-size: 1.1rem;
}
</style>
