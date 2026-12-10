<script setup lang="ts">
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Tag from 'primevue/tag'
import { onBeforeUnmount, onMounted, ref } from 'vue'

import { api } from '@/api/client'
import type { JobRun, Source } from '@/api/types'
import { formatDateTime, JOB_STATUS } from '@/utils/format'

const runs = ref<JobRun[]>([])
const sources = ref<Source[]>([])
const pending = ref(0)
const loading = ref(false)
let timer: ReturnType<typeof setInterval> | undefined

const sourceName = (id: number | null) => sources.value.find((s) => s.id === id)?.name ?? '—'
const duration = (r: JobRun) =>
  r.finished_at ? `${Math.max(0, Math.round((+new Date(r.finished_at) - +new Date(r.started_at)) / 1000))} s` : '…'

async function load() {
  loading.value = true
  try {
    const [r, s, p] = await Promise.all([
      api.get<JobRun[]>('/jobs/runs', { limit: 200 }),
      api.get<Source[]>('/sources'),
      api.get<unknown[]>('/jobs/pending'),
    ])
    runs.value = r
    sources.value = s
    pending.value = p.length
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
  timer = setInterval(load, 15000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Journal des collectes</h1>
      <div class="row">
        <Tag v-if="pending" :value="`${pending} demande(s) en attente`" severity="info" />
        <Button icon="pi pi-refresh" text rounded :loading="loading" v-tooltip="'Actualiser'" @click="load" />
      </div>
    </div>
    <DataTable :value="runs" striped-rows paginator :rows="25" size="small">
      <template #empty>Aucune exécution pour l'instant.</template>
      <Column header="Début"><template #body="{ data }">{{ formatDateTime(data.started_at) }}</template></Column>
      <Column header="Source"><template #body="{ data }">{{ sourceName(data.source_id) }}</template></Column>
      <Column header="Déclenchement"><template #body="{ data }">{{ data.trigger === 'manual' ? 'Manuel' : 'Planifié' }}</template></Column>
      <Column header="Statut">
        <template #body="{ data }"><Tag :value="JOB_STATUS[data.status].label" :severity="JOB_STATUS[data.status].severity" /></template>
      </Column>
      <Column field="items_found" header="Trouvées" />
      <Column field="items_new" header="Nouvelles" />
      <Column field="items_updated" header="Mises à jour" />
      <Column header="Durée"><template #body="{ data }">{{ duration(data) }}</template></Column>
      <Column header="Message"><template #body="{ data }"><span class="pre">{{ data.message }}</span></template></Column>
    </DataTable>
  </div>
</template>
