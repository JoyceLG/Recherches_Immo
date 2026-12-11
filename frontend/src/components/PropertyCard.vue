<script setup lang="ts">
import Button from 'primevue/button'
import Select from 'primevue/select'
import Tag from 'primevue/tag'
import { computed } from 'vue'

import type { PropertyStatus, PropertySummary } from '@/api/types'
import { formatDate, formatPrice, PROPERTY_TYPE_LABELS } from '@/utils/format'
import { priceDropPct, propertyFacts, STATUS_OPTIONS, STATUSES } from '@/utils/property'

const props = defineProps<{ property: PropertySummary; compact?: boolean }>()
const emit = defineEmits<{ status: [value: PropertyStatus] }>()

const drop = computed(() => priceDropPct(props.property))
const facts = computed(() => propertyFacts(props.property))
const status = computed(() => STATUSES[props.property.status])
const hideImage = (e: Event) => ((e.target as HTMLImageElement).style.visibility = 'hidden')
</script>

<template>
  <article class="card" :class="{ compact, inactive: !property.is_active }">
    <RouterLink :to="`/biens/${property.id}`" class="photo" :aria-label="property.title ?? 'Voir le bien'">
      <img
        v-if="property.photo"
        :src="property.photo"
        alt=""
        loading="lazy"
        referrerpolicy="no-referrer"
        @error="hideImage"
      />
      <i v-else class="pi pi-image placeholder" />
      <Tag v-if="!compact" :value="status.label" :severity="status.severity" :icon="status.icon" class="status-tag" />
    </RouterLink>
    <div class="body">
      <div class="price-row">
        <strong class="price">{{ formatPrice(property.price) }}</strong>
        <Tag v-if="drop" :value="`−${drop} %`" severity="success" icon="pi pi-arrow-down" />
      </div>
      <RouterLink :to="`/biens/${property.id}`" class="title">
        {{ property.title || PROPERTY_TYPE_LABELS[property.property_type] }}
      </RouterLink>
      <div v-if="facts" class="muted small">{{ facts }}</div>
      <div class="small">
        <i class="pi pi-map-marker muted" />
        {{ property.city ?? 'Lieu inconnu' }} <span class="muted">{{ property.postal_code }}</span>
      </div>
      <div class="badges">
        <Tag :value="PROPERTY_TYPE_LABELS[property.property_type]" severity="secondary" />
        <Tag v-if="property.offer === 'terrain_maison'" value="Terrain + maison" severity="secondary" />
        <Tag v-if="property.sources_count > 1" :value="`${property.sources_count} sites`" severity="info" icon="pi pi-clone" />
        <Tag v-if="property.notes_count" :value="String(property.notes_count)" severity="secondary" icon="pi pi-comment" />
        <Tag v-if="!property.is_active" value="Retirée" severity="danger" />
      </div>
      <ul v-if="property.to_check.length && !compact" class="to-check">
        <li v-for="c in property.to_check" :key="c"><i class="pi pi-question-circle" /> {{ c }}</li>
      </ul>
      <Button
        v-if="property.status === 'ecarte'"
        label="Reprendre"
        icon="pi pi-replay"
        size="small"
        outlined
        @click="emit('status', 'a_consulter')"
      />
      <div class="footer">
        <span class="muted small">Vu le {{ formatDate(property.first_seen_at) }}</span>
        <Select
          :model-value="property.status"
          :options="STATUS_OPTIONS"
          option-label="label"
          option-value="value"
          size="small"
          aria-label="Statut de suivi"
          @update:model-value="(v: PropertyStatus) => emit('status', v)"
        />
      </div>
    </div>
  </article>
</template>

<style scoped>
.card {
  background: #fff;
  border: 1px solid var(--app-border);
  border-radius: 12px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.card.inactive {
  opacity: 0.65;
}
.photo {
  position: relative;
  display: block;
  aspect-ratio: 4 / 3;
  background: #e2e8f0;
}
.compact .photo {
  aspect-ratio: 16 / 9;
}
.photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.placeholder {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 2rem;
  color: #94a3b8;
}
.status-tag {
  position: absolute;
  top: 0.5rem;
  left: 0.5rem;
}
.body {
  padding: 0.75rem 0.9rem 0.9rem;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  flex: 1;
}
.price-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}
.price {
  font-size: 1.15rem;
}
.title {
  color: inherit;
  font-weight: 600;
  text-decoration: none;
  line-height: 1.3;
}
.title:hover {
  text-decoration: underline;
}
.small {
  font-size: 0.85rem;
}
.badges {
  display: flex;
  flex-wrap: wrap;
  gap: 0.3rem;
}
.to-check {
  list-style: none;
  margin: 0;
  padding: 0.4rem 0.5rem;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 8px;
  font-size: 0.8rem;
  color: #92400e;
}
.footer {
  margin-top: auto;
  padding-top: 0.4rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}
</style>
