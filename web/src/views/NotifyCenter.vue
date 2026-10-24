<template>
  <section class="notifications"><router-link v-if="student" to="/chat">← 返回会话</router-link><h2>{{student?'站内提醒':'已发送提醒'}}</h2><p>{{student?'查看教师与助教发送给你的提醒，已读状态仅影响自己。':'查看当前指导范围内的组提醒及固定收件人数。'}}</p><div class="toolbar"><el-checkbox v-if="student" v-model="unreadOnly" @change="search">仅看未读</el-checkbox><el-button @click="load">刷新</el-button></div><el-alert v-if="error" :title="error" type="error" :closable="false" /><el-empty v-if="!loading && !items.length" description="暂无提醒" /><el-card v-for="n in items" :key="n.id" shadow="never" class="card" v-loading="loading"><h3>{{n.title}} <el-tag v-if="student" :type="n.read_at?'info':'warning'">{{n.read_at?'已读':'未读'}}</el-tag></h3><p class="content">{{n.content}}</p><p>{{n.sender_name}} · {{new Date(n.created_at).toLocaleString('zh-CN')}}<span v-if="!student"> · {{n.recipients}}位收件人</span></p><el-button v-if="student && !n.read_at" :disabled="busy" @click="read(n)">标记已读</el-button></el-card><el-pagination v-model:current-page="page" :total="total" :page-size="20" layout="prev,pager,next,total" @current-change="load" /></section>
</template>
<script setup>
import { computed,onMounted,ref } from 'vue'
import { http,detail } from '../api'
import { useAuthStore } from '../stores/auth'
const auth=useAuthStore(),student=computed(()=>auth.user?.role==='student')
const items=ref([]),page=ref(1),total=ref(0),unreadOnly=ref(false),loading=ref(false),busy=ref(false),error=ref('')
async function load(){loading.value=true;error.value='';try{const {data}=await http.get('/notifications',{params:{page:page.value,unread_only:unreadOnly.value}});items.value=data.items;total.value=data.total}catch(e){error.value=detail(e,'提醒加载失败')}finally{loading.value=false}}
function search(){page.value=1;load()}
async function read(n){busy.value=true;try{await http.patch('/notifications/'+n.id+'/read');window.dispatchEvent(new Event('notifications-changed'));await load()}catch(e){error.value=detail(e,'更新已读失败')}finally{busy.value=false}}
onMounted(load)
</script>
<style scoped>.notifications{max-width:1000px;margin:0 auto;padding:24px}.card{margin:20px 0}.content{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8}.toolbar{margin:20px 0;display:flex;gap:20px}p{color:#526176;font-size:14px}h3{font-size:17px}a{color:#125cbd}</style>
