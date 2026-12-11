<script setup lang="ts">
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Tag from 'primevue/tag'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import { onMounted, ref } from 'vue'

import { api, ApiError } from '@/api/client'
import type { Search } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { formatInterval, formatPrice, PROPERTY_TYPE_LABELS } from '@/utils/format'
import { zoneSummary } from '@/utils/search'

const searches = ref<Search[]>([])
const loading = ref(true)
const auth = useAuthStore()
const confirm = useConfirm()
const toast = useToast()

const canEdit = (s: Search) => auth.isAdmin || s.owner_id === null || s.owner_id === auth.user?.id

async function load() {
  loading.value = true
  try {
    searches.value = await api.get<Search[]>('/searches')
  } finally {
    loading.value = false
  }
}

async function toggle(s: Search) {
  try {
    const updated = await api.patch<Search>(`/searches/${s.id}`, { active: !s.active })
    Object.assign(s, updated)
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Erreur', detail: (e as ApiError).message, life: 5000 })
  }
}

function remove(s: Search) {
  confirm.require({
    message: `Supprimer la recherche « ${s.name} » ?`,
    header: 'Confirmation',
    acceptProps: { label: 'Supprimer', severity: 'danger' },
    rejectProps: { label: 'Annuler', severity: 'secondary', outlined: true },
    accept: async () => {
      await api.delete(`/searches/${s.id}`)
      await load()
    },
  })
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Recherches</h1>
      <RouterLink to="/recherches/nouvelle"><Button label="Nouvelle recherche" icon="pi pi-plus" /></RouterLink>
    </div>
    <DataTable :value="searches" :loading="loading" striped-rows>
      <template #empty>Aucune recherche. Créez-en une pour commencer la veille.</template>
      <Column header="Nom">
        <template #body="{ data }">
          <RouterLink :to="`/recherches/${data.id}`"><strong>{{ data.name }}</strong></RouterLink>
        </template>
      </Column>
      <Column header="Biens">
        <template #body="{ data }">
          <Tag v-for="t in data.criteria.property_types" :key="t" :value="PROPERTY_TYPE_LABELS[t]" severity="secondary" class="mr" />
        </template>
      </Column>
      <Column header="Zone"><template #body="{ data }">{{ zoneSummary(data.criteria.zone) }}</template></Column>
      <Column header="Budget">
        <template #body="{ data }">
          <span v-if="data.criteria.price.max">≤ {{ formatPrice(data.criteria.price.max) }}</span>
          <span v-else class="muted">—</span>
        </template>
      </Column>
      <Column header="Fréquence"><template #body="{ data }">{{ formatInterval(data.check_interval_minutes) }}</template></Column>
      <Column header="État">
        <template #body="{ data }">
          <Tag :value="data.active ? 'Active' : 'En pause'" :severity="data.active ? 'success' : 'secondary'" />
        </template>
      </Column>
      <Column header="" body-class="actions">
        <template #body="{ data }">
          <RouterLink :to="{ path: '/resultats', query: { recherche: data.id, vue: 'tous' } }">
            <Button icon="pi pi-home" text rounded v-tooltip="'Voir les biens'" />
          </RouterLink>
          <template v-if="canEdit(data)">
            <Button :icon="data.active ? 'pi pi-pause' : 'pi pi-play'" text rounded v-tooltip="data.active ? 'Mettre en pause' : 'Activer'" @click="toggle(data)" />
            <RouterLink :to="`/recherches/${data.id}`"><Button icon="pi pi-pencil" text rounded v-tooltip="'Modifier'" /></RouterLink>
            <Button icon="pi pi-trash" text rounded severity="danger" v-tooltip="'Supprimer'" @click="remove(data)" />
          </template>
        </template>
      </Column>
    </DataTable>
  </div>
</template>

<style scoped>
.mr {
  margin-right: 0.25rem;
}
:deep(.actions) {
  white-space: nowrap;
  text-align: right;
}
</style>
