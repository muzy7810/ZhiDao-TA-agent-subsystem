<template><section><h2>操作审计</h2><p class="intro">只读查看账号、编组等操作记录，用于定位变更来源。</p><div class="toolbar"><el-input v-model="action" aria-label="操作类型" placeholder="操作类型，如 account_reset_password" clearable /><el-input-number v-model="userId" :precision="0" :controls="false" placeholder="操作人ID" aria-label="操作人ID" /><el-button @click="search">查询</el-button></div><el-alert v-if="error" :title="error" type="error" :closable="false" /><el-table :data="items" v-loading="loading"><el-table-column prop="created_at" label="时间" min-width="170"/><el-table-column prop="user_id" label="操作人ID" width="110"/><el-table-column prop="action" label="操作类型" min-width="180"/><el-table-column prop="target" label="对象" min-width="120"/></el-table><el-pagination v-model:current-page="page" :total="total" :page-size="20" layout="prev,pager,next,total" @current-change="load" /></section></template>
<script setup>
import { onMounted,ref } from 'vue'
import { http,detail } from '../api'
const items=ref([]),loading=ref(false),page=ref(1),total=ref(0),action=ref(''),userId=ref(null),error=ref('')
async function load(){loading.value=true;error.value='';try{const {data}=await http.get('/admin/logs',{params:{page:page.value,action:action.value,user_id:userId.value || undefined}});items.value=data.items;total.value=data.total}catch(e){error.value=detail(e,'审计记录加载失败')}finally{loading.value=false}}
function search(){page.value=1;load()}
onMounted(load)
</script>
<style scoped>h2{margin-top:0}.intro{color:#526176;font-size:14px}.toolbar{display:flex;gap:12px;margin:24px 0;flex-wrap:wrap}.toolbar .el-input{max-width:340px}.el-pagination{margin-top:24px}</style>
