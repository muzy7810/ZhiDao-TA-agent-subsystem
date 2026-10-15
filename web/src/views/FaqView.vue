<template>
  <el-container class="faq-page">
    <el-header class="page-header">
      <div>
        <span class="brand">智导 · 常见问题</span>
      </div>
      <div>
        <router-link to="/chat" class="back-link">← 返回会话</router-link>
        <span class="who">{{ auth.user?.real_name }}</span>
        <el-button link type="danger" @click="onLogout">退出</el-button>
      </div>
    </el-header>

    <el-main v-loading="loading">
      <div class="search-bar">
        <el-input
          v-model="keyword"
          placeholder="搜索常见问题（如：部署 / 进度 / 选型）"
          clearable
          style="max-width: 420px"
          @input="load"
        />
        <div class="tag-bar">
          <el-tag
            v-for="t in tagCloud"
            :key="t"
            :effect="activeTag === t ? 'dark' : 'plain'"
            class="tag-item"
            @click="activeTag = activeTag === t ? '' : t; load()"
          >
            {{ t }}
          </el-tag>
        </div>
      </div>

      <el-empty v-if="!items.length && !loading" description="暂无匹配的常见问题" :image-size="70" />
      <el-card v-for="f in items" :key="f.id" class="faq-card" shadow="never">
        <div class="q">
          <el-tag size="small" type="warning">问</el-tag>
          <span class="q-text">{{ f.question }}</span>
          <span class="freq" v-if="f.frequency">已被提问 {{ f.frequency }} 次</span>
        </div>
        <div class="a" v-html="render(f.answer)"></div>
        <div class="tags">
          <el-tag v-for="t in f.tags" :key="t" size="small" effect="plain">{{ t }}</el-tag>
        </div>
      </el-card>
    </el-main>
  </el-container>
</template>

<script setup>
import MarkdownIt from 'markdown-it'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { searchFaq } from '../api/faq'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const loading = ref(false)
const keyword = ref('')
const activeTag = ref('')
const items = ref([])
const tagCloud = ref([])

const md = new MarkdownIt({ html: false, linkify: true, breaks: true })
const render = (text) => md.render(text || '')

async function load() {
  loading.value = true
  try {
    const params = {}
    if (keyword.value.trim()) params.keyword = keyword.value.trim()
    if (activeTag.value) params.tag = activeTag.value
    const { data } = await searchFaq(params)
    items.value = data
    const tags = new Set()
    for (const f of data) for (const t of f.tags || []) tags.add(t)
    tagCloud.value = [...tags]
  } finally {
    loading.value = false
  }
}

function onLogout() {
  auth.logout()
  router.push('/login')
}

onMounted(load)
</script>

<style scoped>
.faq-page { min-height: 100vh; background: #f5f7fa; }
.page-header {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.brand { font-weight: 700; }
.back-link { font-size: 13px; margin-right: 12px; color: #409eff; text-decoration: none; }
.who { font-size: 13px; color: #606266; margin-right: 10px; }
.search-bar { margin-bottom: 16px; }
.tag-bar { margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; }
.tag-item { cursor: pointer; }
.faq-card { margin-bottom: 12px; }
.q { display: flex; align-items: center; gap: 8px; }
.q-text { font-weight: 600; }
.freq { font-size: 12px; color: #909399; margin-left: auto; }
.a { margin-top: 8px; line-height: 1.7; }
.a :deep(pre) { background: #f6f8fa; border-radius: 6px; padding: 10px; overflow-x: auto; }
.tags { margin-top: 8px; display: flex; gap: 6px; }
</style>
