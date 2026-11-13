<template>
  <section class="view">
    <PageHeader
      :title="missing ? '找不到这个页面' : '当前身份无法访问此页面'"
      :description="missing ? '链接可能已变更。你可以回到工作台继续。' : '请回到你的工作台，或退出后使用有权限的账号登录。'"
    />
    <RouterLink class="el-button el-button--primary" :to="homeFor(auth.user?.role)">返回工作台</RouterLink>
  </section>
</template>

<script setup>
import { homeFor } from '../roleAccess'
import { useAuthStore } from '../stores/auth'

defineProps({ missing: Boolean })
const auth = useAuthStore()
</script>
