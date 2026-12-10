<script setup lang="ts">
import SelectButton from 'primevue/selectbutton'

defineProps<{ label: string }>()
const model = defineModel<boolean | null>({ required: true })
const options = [
  { label: 'Indifférent', value: null },
  { label: 'Oui', value: true },
  { label: 'Non', value: false },
]
</script>

<template>
  <div class="field">
    <label>{{ label }}</label>
    <SelectButton v-model="model" :options="options" option-label="label" option-value="value" :allow-empty="false" />
  </div>
</template>
