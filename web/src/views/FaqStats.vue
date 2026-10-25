<template>
  <section v-loading="loading" class="view view-faqstats">
    <PageHeader
      title="共性问题"
      description="从已审核题库发现共同堵点，安排集中讲解；答案维护由助教负责。"
    />
    <el-alert
      v-if="error"
      :title="error"
      type="error"
      :closable="false"
    /><el-button v-if="error" @click="load">重新加载</el-button>
    <el-card shadow="never"
      ><template #header
        >共性问题 TOP10 · 已入库 {{ stats.total || 0 }} 条</template
      >
      <el-table :data="stats.top || []"
        ><el-table-column
          type="index"
          label="排名"
          width="70"
        /><el-table-column
          prop="question"
          label="标准问题"
          min-width="250"
        /><el-table-column
          prop="frequency"
          label="累计命中"
          width="110"
        /><el-table-column label="标签" min-width="160"
          ><template #default="{ row }"
            ><el-tag v-for="t in row.tags" :key="t" class="tag">{{
              t
            }}</el-tag></template
          ></el-table-column
        ><template #empty>暂无已审核题库数据</template></el-table
      >
    </el-card>
    <el-card shadow="never" style="margin-top: 24px"
      ><template #header>题库标签分布</template
      ><el-tag v-for="t in stats.tags || []" :key="t.tag" class="tag"
        >{{ t.tag }} · {{ t.count }}</el-tag
      ><el-empty
        v-if="!stats.tags?.length"
        description="暂无标签"
        :image-size="60"
      />
      <p class="intro">
        标签数按题目计，命中频次按题库使用记录计；不等同于学生人数或学习效果。
      </p></el-card
    >
  </section>
</template>
<script setup>
import { onMounted, ref } from "vue";
import { detail } from "../api";
import { faqStats } from "../api/faq";
const stats = ref({}),
  loading = ref(false),
  error = ref("");
async function load() {
  loading.value = true;
  error.value = "";
  try {
    stats.value = (await faqStats()).data;
  } catch (e) {
    error.value = detail(e, "共性问题加载失败");
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>
