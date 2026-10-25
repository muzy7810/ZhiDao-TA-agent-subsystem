<template>
  <el-container class="view view-faqview faq-page">
    <PageHeader
      title="常见问题"
      description="查阅助教审核的标准答案，减少重复排查。"
    ></PageHeader>

    <div class="el-main" v-loading="loading">
      <div class="search-bar">
        <el-input
          v-model="keyword"
          aria-label="搜索常见问题"
          placeholder="搜索常见问题（如：部署 / 进度 / 选型）"
          clearable
          style="max-width: 420px"
          @input="load"
        />
        <div class="tag-bar">
          <el-button
            v-if="keyword || activeTag"
            @click="
              keyword = '';
              activeTag = '';
              load();
            "
            >清除筛选</el-button
          >
          <el-button
            v-for="t in tagCloud"
            :key="t"
            :type="activeTag === t ? 'primary' : 'default'"
            :aria-pressed="activeTag === t"
            class="tag-item"
            @click="
              activeTag = activeTag === t ? '' : t;
              load();
            "
          >
            {{ t }}
          </el-button>
        </div>
      </div>

      <el-empty
        v-if="!items.length && !loading"
        description="暂无匹配的常见问题"
        :image-size="70"
      />
      <el-card v-for="f in items" :key="f.id" class="faq-card" shadow="never">
        <div class="q">
          <el-tag size="small" type="warning">问</el-tag>
          <span class="q-text">{{ f.question }}</span>
          <span class="freq" v-if="f.frequency"
            >已被提问 {{ f.frequency }} 次</span
          >
        </div>
        <div class="a" v-html="render(f.answer)"></div>
        <div class="tags">
          <el-tag v-for="t in f.tags" :key="t" size="small" effect="plain">{{
            t
          }}</el-tag>
        </div>
      </el-card>
    </div>
  </el-container>
</template>

<script setup>
import MarkdownIt from "markdown-it";
import { onMounted, ref } from "vue";
import { ElMessage } from "element-plus";
import { detail } from "../api";
import { searchFaq } from "../api/faq";

const loading = ref(false);
const keyword = ref("");
const activeTag = ref("");
const items = ref([]);
const tagCloud = ref([]);

let searchSequence = 0;
const md = new MarkdownIt({ html: false, linkify: true, breaks: true });
const render = (text) => md.render(text || "");

async function load() {
  const sequence = ++searchSequence;
  loading.value = true;
  try {
    const params = {};
    if (keyword.value.trim()) params.keyword = keyword.value.trim();
    if (activeTag.value) params.tag = activeTag.value;
    const { data } = await searchFaq(params);
    if (sequence !== searchSequence) return;
    items.value = data;
    const tags = new Set();
    for (const f of data) for (const t of f.tags || []) tags.add(t);
    if (!keyword.value.trim() && !activeTag.value) tagCloud.value = [...tags];
  } catch (e) {
    if (sequence === searchSequence)
      ElMessage.error(detail(e, "常见问题加载失败，请重试"));
  } finally {
    if (sequence === searchSequence) loading.value = false;
  }
}

onMounted(load);
</script>
