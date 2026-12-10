<script setup lang="ts">
import AutoComplete, { type AutoCompleteCompleteEvent } from 'primevue/autocomplete'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import MultiSelect from 'primevue/multiselect'
import Select from 'primevue/select'
import SelectButton from 'primevue/selectbutton'
import ToggleSwitch from 'primevue/toggleswitch'
import { useToast } from 'primevue/usetoast'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError } from '@/api/client'
import type { Commune, Search, SearchInput, Source, Zone } from '@/api/types'
import RangeInput from '@/components/RangeInput.vue'
import TriStateSelect from '@/components/TriStateSelect.vue'
import { INTERVAL_OPTIONS, PROPERTY_TYPE_LABELS } from '@/utils/format'
import { emptySearch, splitList, withDefaults } from '@/utils/search'

const props = defineProps<{ id?: string }>()
const router = useRouter()
const toast = useToast()

const form = ref<SearchInput>(emptySearch())
const sources = ref<Source[]>([])
const error = ref<string | null>(null)
const saving = ref(false)
const loaded = ref(false)
const isNew = computed(() => !props.id)

// --- Options -------------------------------------------------------------------------------
const typeOptions = ['maison', 'terrain', 'appartement', 'immeuble'].map((v) => ({
  value: v,
  label: PROPERTY_TYPE_LABELS[v],
}))
const zoneKinds = [
  { label: 'Communes', value: 'communes' },
  { label: 'Rayon', value: 'radius' },
  { label: 'Départements', value: 'departements' },
]
const energyClasses = ['A', 'B', 'C', 'D', 'E', 'F', 'G'].map((c) => ({ label: `${c} ou mieux`, value: c }))
const featureOptions = [
  { value: 'garage', label: 'Garage' },
  { value: 'piscine', label: 'Piscine' },
  { value: 'plain_pied', label: 'Plain-pied' },
  { value: 'sous_sol', label: 'Sous-sol' },
  { value: 'jardin', label: 'Jardin' },
  { value: 'assainissement_collectif', label: 'Tout-à-l’égout' },
]
const heatingOptions = [
  { value: 'gaz', label: 'Gaz' },
  { value: 'electrique', label: 'Électrique' },
  { value: 'pompe_a_chaleur', label: 'Pompe à chaleur' },
  { value: 'fioul', label: 'Fioul' },
  { value: 'bois', label: 'Bois / granulés' },
]
const onNewOptions = [
  { label: 'Immédiate', value: 'immediate' },
  { label: 'Résumé', value: 'digest' },
  { label: 'Aucune', value: 'off' },
]

// --- Zone ----------------------------------------------------------------------------------
const communeSuggestions = ref<Commune[]>([])
const selectedCommunes = ref<Commune[]>([])
const radiusCenter = ref<Commune | null>(null)
const departementsText = ref('49')
const postalCodesText = ref('')

async function searchCommunes(e: AutoCompleteCompleteEvent) {
  try {
    communeSuggestions.value = await api.get<Commune[]>('/geo/communes', { q: e.query })
  } catch {
    communeSuggestions.value = []
  }
}

const communeLabel = (c: Commune) => `${c.name} (${c.postal_codes[0] ?? c.departement ?? ''})`

function setZoneKind(kind: Zone['kind']) {
  const current = form.value.criteria.zone
  if (current.kind === kind) return
  if (kind === 'communes') form.value.criteria.zone = { kind, insee_codes: [], postal_codes: [], labels: {} }
  if (kind === 'radius') form.value.criteria.zone = { kind, label: '', lat: 0, lon: 0, radius_km: 15 }
  if (kind === 'departements') form.value.criteria.zone = { kind, codes: splitList(departementsText.value) }
}

function zoneFromInputs(): Zone {
  const zone = form.value.criteria.zone
  if (zone.kind === 'communes') {
    return {
      kind: 'communes',
      insee_codes: selectedCommunes.value.map((c) => c.insee),
      postal_codes: splitList(postalCodesText.value),
      labels: Object.fromEntries(selectedCommunes.value.map((c) => [c.insee, c.name])),
    }
  }
  if (zone.kind === 'radius' && radiusCenter.value?.lat != null && radiusCenter.value.lon != null) {
    return {
      ...zone,
      label: radiusCenter.value.name,
      lat: radiusCenter.value.lat,
      lon: radiusCenter.value.lon,
    }
  }
  if (zone.kind === 'departements') return { kind: 'departements', codes: splitList(departementsText.value) }
  return zone
}

function hydrateZone(zone: Zone) {
  if (zone.kind === 'communes') {
    selectedCommunes.value = zone.insee_codes.map((code) => ({
      insee: code,
      name: zone.labels?.[code] ?? code,
      postal_codes: [],
      departement: null,
      lat: null,
      lon: null,
    }))
    postalCodesText.value = zone.postal_codes.join(', ')
  } else if (zone.kind === 'radius') {
    radiusCenter.value = { insee: '', name: zone.label, postal_codes: [], departement: null, lat: zone.lat, lon: zone.lon }
  } else {
    departementsText.value = zone.codes.join(', ')
  }
}

// --- Mots-clés (saisie texte) ----------------------------------------------------------------
const includeText = ref('')
const excludeText = ref('')
const pluText = ref('')

// --- Chargement / enregistrement ----------------------------------------------------------
onMounted(async () => {
  sources.value = await api.get<Source[]>('/sources')
  if (props.id) {
    const s = await api.get<Search>(`/searches/${props.id}`)
    form.value = {
      name: s.name,
      active: s.active,
      criteria: withDefaults(s.criteria),
      check_interval_minutes: s.check_interval_minutes,
      source_ids: s.source_ids,
      notify: s.notify,
    }
  }
  const c = form.value.criteria
  hydrateZone(c.zone)
  includeText.value = c.keywords.include.join(', ')
  excludeText.value = c.keywords.exclude.join(', ')
  pluText.value = c.land.plu_zones.join(', ')
  loaded.value = true
})

const allSources = computed({
  get: () => form.value.source_ids === null,
  set: (v: boolean) => {
    form.value.source_ids = v ? null : sources.value.filter((s) => s.enabled).map((s) => s.id)
  },
})

async function save() {
  error.value = null
  saving.value = true
  const payload: SearchInput = {
    ...form.value,
    criteria: {
      ...form.value.criteria,
      zone: zoneFromInputs(),
      keywords: { include: splitList(includeText.value), exclude: splitList(excludeText.value) },
      land: { ...form.value.criteria.land, plu_zones: splitList(pluText.value) },
    },
  }
  try {
    if (isNew.value) await api.post<Search>('/searches', payload)
    else await api.patch<Search>(`/searches/${props.id}`, payload)
    toast.add({ severity: 'success', summary: 'Recherche enregistrée', life: 3000 })
    await router.push('/recherches')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : String(e)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } finally {
    saving.value = false
  }
}

const hasTerrain = computed(() => form.value.criteria.property_types.includes('terrain'))
const hasHouse = computed(() => form.value.criteria.property_types.some((t) => t !== 'terrain'))
</script>

<template>
  <div class="page">
    <div class="page-header">
      <h1>{{ isNew ? 'Nouvelle recherche' : 'Modifier la recherche' }}</h1>
      <RouterLink to="/recherches"><Button label="Retour" icon="pi pi-arrow-left" text /></RouterLink>
    </div>

    <Message v-if="error" severity="error" :closable="false" class="pre mb">{{ error }}</Message>

    <form v-if="loaded" class="panel" @submit.prevent="save">
      <section>
        <h2>Général</h2>
        <div class="grid grid-2">
          <div class="field">
            <label for="name">Nom</label>
            <InputText id="name" v-model="form.name" required maxlength="120" placeholder="ex. Maison 4 ch. sud Angers" />
          </div>
          <div class="field">
            <label for="interval">Vérification et alertes</label>
            <Select v-model="form.check_interval_minutes" input-id="interval" :options="INTERVAL_OPTIONS" option-label="label" option-value="value" />
          </div>
          <div class="field">
            <label>Active</label>
            <ToggleSwitch v-model="form.active" />
          </div>
        </div>
      </section>

      <section>
        <h2>Type de bien et zone</h2>
        <div class="grid grid-2">
          <div class="field">
            <label for="types">Types de biens</label>
            <MultiSelect v-model="form.criteria.property_types" input-id="types" :options="typeOptions" option-label="label" option-value="value" display="chip" />
          </div>
          <div class="field">
            <label>Zone</label>
            <SelectButton :model-value="form.criteria.zone.kind" :options="zoneKinds" option-label="label" option-value="value" :allow-empty="false" @update:model-value="setZoneKind" />
          </div>
        </div>
        <div class="grid grid-2 mt">
          <template v-if="form.criteria.zone.kind === 'communes'">
            <div class="field">
              <label for="communes">Communes</label>
              <AutoComplete v-model="selectedCommunes" input-id="communes" multiple :suggestions="communeSuggestions" :option-label="communeLabel" placeholder="Tapez un nom ou un code postal" fluid @complete="searchCommunes" />
            </div>
            <div class="field">
              <label for="cps">Codes postaux (facultatif)</label>
              <InputText id="cps" v-model="postalCodesText" placeholder="49000, 49100" />
              <small>Séparés par des virgules.</small>
            </div>
          </template>
          <template v-else-if="form.criteria.zone.kind === 'radius'">
            <div class="field">
              <label for="center">Autour de</label>
              <AutoComplete v-model="radiusCenter" input-id="center" :suggestions="communeSuggestions" :option-label="communeLabel" placeholder="Commune de référence" fluid @complete="searchCommunes" />
            </div>
            <div class="field">
              <label for="radius">Rayon</label>
              <InputNumber v-model="form.criteria.zone.radius_km" input-id="radius" suffix=" km" :min="1" :max="200" />
            </div>
          </template>
          <div v-else class="field">
            <label for="deps">Départements</label>
            <InputText id="deps" v-model="departementsText" placeholder="49, 53" />
            <small>Numéros séparés par des virgules.</small>
          </div>
        </div>
      </section>

      <section>
        <h2>Budget et surfaces</h2>
        <div class="grid grid-2">
          <RangeInput id="price" v-model="form.criteria.price" label="Prix" currency />
          <RangeInput v-if="hasHouse" id="living" v-model="form.criteria.living_area" label="Surface habitable" suffix=" m²" />
          <div v-if="hasHouse" class="field">
            <label for="rooms">Pièces (min.)</label>
            <InputNumber v-model="form.criteria.rooms_min" input-id="rooms" :min="0" :max="30" />
          </div>
          <div v-if="hasHouse" class="field">
            <label for="bedrooms">Chambres (min.)</label>
            <InputNumber v-model="form.criteria.bedrooms_min" input-id="bedrooms" :min="0" :max="20" />
          </div>
        </div>
      </section>

      <section>
        <h2>Terrain</h2>
        <div class="grid grid-2">
          <RangeInput id="land" v-model="form.criteria.land.area" label="Surface du terrain" suffix=" m²" />
          <template v-if="hasTerrain">
            <TriStateSelect v-model="form.criteria.land.buildable" label="Constructible" />
            <TriStateSelect v-model="form.criteria.land.serviced" label="Viabilisé" />
            <div class="field">
              <label for="plu">Zones PLU acceptées</label>
              <InputText id="plu" v-model="pluText" placeholder="U, AU" />
              <small>Vérifiées à partir du lot 3 (Géoportail de l'urbanisme).</small>
            </div>
          </template>
        </div>
      </section>

      <section v-if="hasHouse">
        <h2>Énergie et état</h2>
        <div class="grid grid-2">
          <div class="field">
            <label for="dpe">DPE maximal</label>
            <Select v-model="form.criteria.energy.dpe_max" input-id="dpe" :options="energyClasses" option-label="label" option-value="value" show-clear placeholder="Indifférent" />
          </div>
          <div class="field">
            <label for="ges">GES maximal</label>
            <Select v-model="form.criteria.energy.ges_max" input-id="ges" :options="energyClasses" option-label="label" option-value="value" show-clear placeholder="Indifférent" />
          </div>
          <div class="field">
            <label for="year">Construit après</label>
            <InputNumber v-model="form.criteria.energy.year_built_min" input-id="year" :use-grouping="false" :min="1500" :max="2100" />
          </div>
          <div class="field">
            <div class="row"><Checkbox v-model="form.criteria.energy.include_unknown" input-id="unknown" binary /><label for="unknown">Garder les annonces sans DPE</label></div>
            <div class="row"><Checkbox v-model="form.criteria.energy.exclude_works" input-id="works" binary /><label for="works">Exclure les biens à rénover</label></div>
          </div>
        </div>
      </section>

      <section v-if="hasHouse">
        <h2>Équipements</h2>
        <div class="grid grid-2">
          <div class="field">
            <label for="features">Indispensables</label>
            <MultiSelect v-model="form.criteria.features_required" input-id="features" :options="featureOptions" option-label="label" option-value="value" display="chip" placeholder="Aucun" />
          </div>
          <div class="field">
            <label for="heating">Chauffage accepté</label>
            <MultiSelect v-model="form.criteria.heating" input-id="heating" :options="heatingOptions" option-label="label" option-value="value" display="chip" placeholder="Tous" />
          </div>
        </div>
      </section>

      <section>
        <h2>Mots-clés et risques</h2>
        <div class="grid grid-2">
          <div class="field">
            <label for="kw-in">Doit contenir</label>
            <InputText id="kw-in" v-model="includeText" placeholder="ex. vue dégagée" />
          </div>
          <div class="field">
            <label for="kw-out">Exclure si contient</label>
            <InputText id="kw-out" v-model="excludeText" placeholder="viager, en l'état" />
            <small>Séparés par des virgules.</small>
          </div>
          <div class="field">
            <div class="row"><Checkbox v-model="form.criteria.risks.exclude_flood_zones" input-id="flood" binary /><label for="flood">Exclure les zones inondables</label></div>
            <div class="row"><Checkbox v-model="form.criteria.risks.exclude_clay_shrink_high" input-id="clay" binary /><label for="clay">Exclure l'aléa argiles fort</label></div>
            <small>Données Géorisques, appliquées à partir du lot 3.</small>
          </div>
        </div>
      </section>

      <section>
        <h2>Sources et alertes</h2>
        <div class="grid grid-2">
          <div class="field">
            <div class="row"><Checkbox v-model="allSources" input-id="all-sources" binary /><label for="all-sources">Toutes les sources actives</label></div>
            <MultiSelect v-if="!allSources" v-model="form.source_ids" :options="sources" option-label="name" option-value="id" display="chip" placeholder="Choisir les sources" />
          </div>
          <div class="field">
            <label for="channels">Canaux</label>
            <MultiSelect v-model="form.notify.channels" input-id="channels" :options="[{ label: 'E-mail', value: 'email' }, { label: 'Telegram', value: 'telegram' }]" option-label="label" option-value="value" display="chip" />
          </div>
          <div class="field">
            <label>Alerte pour un nouveau bien</label>
            <SelectButton v-model="form.notify.on_new" :options="onNewOptions" option-label="label" option-value="value" :allow-empty="false" />
          </div>
          <div class="field">
            <label for="drop">Alerte si le prix baisse d'au moins</label>
            <InputNumber v-model="form.notify.price_drop_min_pct" input-id="drop" suffix=" %" :min="0" :max="100" :max-fraction-digits="1" />
          </div>
        </div>
        <p class="muted">Les envois d'alertes (e-mail, Telegram) sont activés au lot 2.</p>
      </section>

      <div class="row end mt">
        <RouterLink to="/recherches"><Button label="Annuler" severity="secondary" outlined /></RouterLink>
        <Button type="submit" label="Enregistrer" icon="pi pi-check" :loading="saving" />
      </div>
    </form>
  </div>
</template>

<style scoped>
.mt {
  margin-top: 1rem;
}
.mb {
  margin-bottom: 1rem;
}
.end {
  justify-content: flex-end;
}
</style>
