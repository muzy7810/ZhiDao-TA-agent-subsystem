<template>
  <div class="page-heading">
    <div class="page-heading-copy">
      <h1>{{ title }}</h1>
      <p v-if="description">{{ description }}</p>
      <slot />
    </div>
    <div v-if="$slots.actions" class="page-heading-actions">
      <slot name="actions" />
    </div>
  </div>
</template>
<script setup>
defineProps({ title: String, description: String });
</script>
