<script setup lang="ts">
import InputNumber from 'primevue/inputnumber'

import type { Range } from '@/api/types'

defineProps<{ label: string; suffix?: string; currency?: boolean; id: string }>()
const model = defineModel<Range>({ required: true })
</script>

<template>
  <div class="field">
    <label :for="`${id}-min`">{{ label }}</label>
    <div class="row nowrap">
      <InputNumber
        v-model="model.min"
        :input-id="`${id}-min`"
        placeholder="min"
        :suffix="suffix"
        :mode="currency ? 'currency' : 'decimal'"
        currency="EUR"
        locale="fr-FR"
        :max-fraction-digits="0"
        :min="0"
        fluid
      />
      <span class="muted">à</span>
      <InputNumber
        v-model="model.max"
        :input-id="`${id}-max`"
        placeholder="max"
        :suffix="suffix"
        :mode="currency ? 'currency' : 'decimal'"
        currency="EUR"
        locale="fr-FR"
        :max-fraction-digits="0"
        :min="0"
        fluid
      />
    </div>
  </div>
</template>

<style scoped>
.nowrap {
  flex-wrap: nowrap;
}
</style>
