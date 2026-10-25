<template>
  <router-view v-if="route.meta.public" />
  <WorkspaceShell v-else :key="auth.user?.id"><router-view /></WorkspaceShell>
</template>
<script setup>
import { useRoute } from "vue-router";
import WorkspaceShell from "./layouts/WorkspaceShell.vue";
import { useAuthStore } from "./stores/auth";
const route = useRoute(),
  auth = useAuthStore();
</script>
