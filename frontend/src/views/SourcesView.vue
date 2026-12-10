<script setup lang="ts">
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import ToggleSwitch from 'primevue/toggleswitch'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import { computed, onMounted, ref } from 'vue'

import { api, ApiError } from '@/api/client'
import type { ConnectorInfo, Source, SourceTestResult } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { formatDateTime, formatInterval, formatPrice, INTERVAL_OPTIONS, SOURCE_KIND_LABELS } from '@/utils/format'

const auth = useAuthStore()
const toast = useToast()
const confirm = useConfirm()

const sources = ref<Source[]>([])
const connectors = ref<ConnectorInfo[]>([])
const loading = ref(true)

const CONFIG_TEMPLATES: Record<string, Record<string, unknown>> = {
  email_alert: { parser: 'generic', sender_filters: ['exemple.fr'], listing_url_regex: 'exemple\\.fr/annonce/(\\d+)' },
  html_list: {
    start_urls: ['https://www.agence-exemple.fr/vente/maison/maine-et-loire'],
    item_selector: '.annonce',
    link_selector: 'a[href]',
    fields: { title: '.titre', price: '.prix', surface: '.surface', location: '.ville', image: 'img@src' },
    external_id_regex: '(\\d{4,})(?:\\D*)$',
    next_page_selector: 'a.page-suivante',
    max_pages: 3,
    min_delay_s: 5,
  },
}

async function load() {
  loading.value = true
  try {
    ;[sources.value, connectors.value] = await Promise.all([
      api.get<Source[]>('/sources'),
      api.get<ConnectorInfo[]>('/sources/connectors'),
    ])
  } finally {
    loading.value = false
  }
}
onMounted(load)

function notifyError(e: unknown) {
  toast.add({ severity: 'error', summary: 'Erreur', detail: e instanceof ApiError ? e.message : String(e), life: 6000 })
}

async function patch(source: Source, changes: Partial<Source>) {
  try {
    Object.assign(source, await api.patch<Source>(`/sources/${source.id}`, changes))
  } catch (e) {
    notifyError(e)
    await load()
  }
}

async function runNow(source: Source) {
  try {
    await api.post(`/sources/${source.id}/run`)
    toast.add({ severity: 'info', summary: 'Collecte demandée', detail: `${source.name} sera collectée dans la minute.`, life: 4000 })
  } catch (e) {
    notifyError(e)
  }
}

// --- Test ----------------------------------------------------------------------------------
const testing = ref<number | null>(null)
const testResult = ref<SourceTestResult | null>(null)
const testedSource = ref<Source | null>(null)

async function test(source: Source) {
  testing.value = source.id
  try {
    testResult.value = await api.post<SourceTestResult>(`/sources/${source.id}/test`)
    testedSource.value = source
  } catch (e) {
    notifyError(e)
  } finally {
    testing.value = null
  }
}

// --- Création / modification ---------------------------------------------------------------
interface EditState {
  id: number | null
  code: string
  name: string
  connector: string
  website: string
  notes: string
  interval_minutes: number
  configText: string
}
const editing = ref<EditState | null>(null)
const editError = ref<string | null>(null)
const saving = ref(false)

const connectorInfo = computed(() => connectors.value.find((c) => c.key === editing.value?.connector))

function openCreate() {
  editError.value = null
  editing.value = {
    id: null, code: '', name: '', connector: 'html_list', website: '', notes: '', interval_minutes: 360,
    configText: JSON.stringify(CONFIG_TEMPLATES.html_list, null, 2),
  }
}

function openEdit(s: Source) {
  editError.value = null
  editing.value = {
    id: s.id, code: s.code, name: s.name, connector: s.connector, website: s.website ?? '',
    notes: s.notes ?? '', interval_minutes: s.interval_minutes, configText: JSON.stringify(s.config, null, 2),
  }
}

function onConnectorChange(key: string) {
  if (editing.value) editing.value.configText = JSON.stringify(CONFIG_TEMPLATES[key] ?? {}, null, 2)
}

async function saveEdit() {
  const e = editing.value
  if (!e) return
  editError.value = null
  let config: Record<string, unknown>
  try {
    config = JSON.parse(e.configText)
  } catch {
    editError.value = 'La configuration n’est pas un JSON valide.'
    return
  }
  saving.value = true
  try {
    const common = { name: e.name, website: e.website || null, notes: e.notes || null, interval_minutes: e.interval_minutes, config }
    if (e.id === null) {
      const kind = connectors.value.find((c) => c.key === e.connector)?.kind
      await api.post('/sources', { ...common, code: e.code, connector: e.connector, kind })
    } else {
      await api.patch(`/sources/${e.id}`, common)
    }
    editing.value = null
    await load()
  } catch (err) {
    editError.value = err instanceof ApiError ? err.message : String(err)
  } finally {
    saving.value = false
  }
}

function remove(s: Source) {
  confirm.require({
    message: `Supprimer la source « ${s.name} » et ses annonces collectées ?`,
    header: 'Confirmation',
    acceptProps: { label: 'Supprimer', severity: 'danger' },
    rejectProps: { label: 'Annuler', severity: 'secondary', outlined: true },
    accept: async () => {
      await api.delete(`/sources/${s.id}`)
      await load()
    },
  })
}

const statusOf = (s: Source) => {
  if (s.auto_disabled) return { label: 'Désactivée (erreurs)', severity: 'danger' }
  if (s.last_error) return { label: 'Erreur', severity: 'warn' }
  if (s.last_success_at) return { label: 'OK', severity: 'success' }
  return { label: 'Jamais collectée', severity: 'secondary' }
}
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>Sources</h1>
      <Button v-if="auth.isAdmin" label="Nouvelle source" icon="pi pi-plus" @click="openCreate" />
    </div>
    <Message severity="info" :closable="false" class="mb">
      <strong>Alertes e-mail :</strong> créez une alerte sur chaque portail (Leboncoin, SeLoger…) avec
      l'adresse de la boîte dédiée, puis activez la source correspondante.
      <strong>Sites web :</strong> indiquez une page de résultats déjà filtrée et les sélecteurs CSS
      des annonces, puis utilisez « Tester ».
    </Message>

    <DataTable :value="sources" :loading="loading" striped-rows>
      <Column header="Source">
        <template #body="{ data }">
          <strong>{{ data.name }}</strong>
          <div class="muted small">
            <a v-if="data.website" :href="data.website" target="_blank" rel="noopener noreferrer">{{ data.website }}</a>
          </div>
          <div v-if="data.notes" class="muted small">{{ data.notes }}</div>
        </template>
      </Column>
      <Column header="Type"><template #body="{ data }"><Tag :value="SOURCE_KIND_LABELS[data.kind]" severity="secondary" /></template></Column>
      <Column header="Active">
        <template #body="{ data }">
          <ToggleSwitch :model-value="data.enabled" :disabled="!auth.isAdmin" @update:model-value="(v: boolean) => patch(data, { enabled: v })" />
        </template>
      </Column>
      <Column header="Fréquence">
        <template #body="{ data }">
          <Select v-if="auth.isAdmin" :model-value="data.interval_minutes" :options="INTERVAL_OPTIONS" option-label="label" option-value="value" size="small" @update:model-value="(v: number) => patch(data, { interval_minutes: v })" />
          <span v-else>{{ formatInterval(data.interval_minutes) }}</span>
        </template>
      </Column>
      <Column header="Dernière collecte">
        <template #body="{ data }">
          <Tag :value="statusOf(data).label" :severity="statusOf(data).severity" />
          <div class="muted small">{{ formatDateTime(data.last_run_at) }}</div>
          <div v-if="data.last_error" class="error small" :title="data.last_error">{{ data.last_error.slice(0, 120) }}</div>
        </template>
      </Column>
      <Column header="" body-class="actions">
        <template #body="{ data }">
          <Button icon="pi pi-play" text rounded v-tooltip="'Collecter maintenant'" :disabled="!data.enabled" @click="runNow(data)" />
          <template v-if="auth.isAdmin">
            <Button icon="pi pi-bolt" text rounded v-tooltip="'Tester la configuration'" :loading="testing === data.id" @click="test(data)" />
            <Button icon="pi pi-pencil" text rounded v-tooltip="'Modifier'" @click="openEdit(data)" />
            <Button icon="pi pi-trash" text rounded severity="danger" v-tooltip="'Supprimer'" @click="remove(data)" />
          </template>
        </template>
      </Column>
    </DataTable>

    <Dialog :visible="testResult !== null" modal :header="`Test : ${testedSource?.name ?? ''}`" :style="{ width: 'min(760px, 95vw)' }" @update:visible="testResult = null">
      <template v-if="testResult">
        <Message :severity="testResult.ok ? 'success' : 'warn'" :closable="false">
          {{ testResult.ok ? `${testResult.items} annonce(s) reconnue(s).` : 'Aucune annonce reconnue.' }}
          <div v-if="testResult.message" class="pre">{{ testResult.message }}</div>
        </Message>
        <DataTable v-if="testResult.sample.length" :value="testResult.sample" size="small" class="mt">
          <Column field="title" header="Titre" />
          <Column header="Prix"><template #body="{ data }">{{ formatPrice(data.price as number | null) }}</template></Column>
          <Column field="living_area" header="Surface" />
          <Column field="land_area" header="Terrain" />
          <Column field="city" header="Ville" />
        </DataTable>
      </template>
    </Dialog>

    <Dialog :visible="editing !== null" modal :header="editing?.id ? 'Modifier la source' : 'Nouvelle source'" :style="{ width: 'min(820px, 95vw)' }" @update:visible="editing = null">
      <form v-if="editing" class="grid" @submit.prevent="saveEdit">
        <Message v-if="editError" severity="error" :closable="false" class="pre">{{ editError }}</Message>
        <div class="grid grid-2">
          <div v-if="editing.id === null" class="field">
            <label for="code">Code</label>
            <InputText id="code" v-model="editing.code" required placeholder="agence_angers_centre" />
            <small>Minuscules, chiffres et « _ ».</small>
          </div>
          <div class="field">
            <label for="sname">Nom</label>
            <InputText id="sname" v-model="editing.name" required />
          </div>
          <div v-if="editing.id === null" class="field">
            <label for="connector">Connecteur</label>
            <Select v-model="editing.connector" input-id="connector" :options="connectors" option-label="label" option-value="key" @update:model-value="onConnectorChange" />
          </div>
          <div class="field">
            <label for="website">Site</label>
            <InputText id="website" v-model="editing.website" placeholder="https://" />
          </div>
          <div class="field">
            <label for="sinterval">Fréquence (minutes)</label>
            <InputNumber v-model="editing.interval_minutes" input-id="sinterval" :min="15" :max="10080" />
          </div>
        </div>
        <div class="field">
          <label for="notes">Notes</label>
          <InputText id="notes" v-model="editing.notes" />
        </div>
        <div class="field">
          <label for="config">Configuration (JSON)</label>
          <Textarea id="config" v-model="editing.configText" rows="14" class="mono" spellcheck="false" />
        </div>
        <div v-if="connectorInfo" class="help">
          <p class="muted">{{ connectorInfo.description }}</p>
          <ul>
            <li v-for="(prop, name) in connectorInfo.config_schema.properties" :key="name">
              <code>{{ name }}</code><span v-if="connectorInfo.config_schema.required?.includes(String(name))"> *</span>
              <span v-if="prop.description"> — {{ prop.description }}</span>
            </li>
          </ul>
        </div>
        <div class="row end">
          <Button label="Annuler" severity="secondary" outlined @click="editing = null" />
          <Button type="submit" label="Enregistrer" :loading="saving" />
        </div>
      </form>
    </Dialog>
  </div>
</template>

<style scoped>
.mb {
  margin-bottom: 1rem;
}
.mt {
  margin-top: 1rem;
}
.small {
  font-size: 0.8rem;
}
.error {
  color: #b91c1c;
}
.mono {
  font-family: ui-monospace, monospace;
  font-size: 0.85rem;
}
.help {
  font-size: 0.85rem;
}
.help ul {
  margin: 0;
  padding-left: 1.2rem;
}
.end {
  justify-content: flex-end;
}
:deep(.actions) {
  white-space: nowrap;
  text-align: right;
}
</style>
