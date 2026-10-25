<template>
  <section class="view view-notifications notifications">
    <PageHeader
      :title="student ? '站内提醒' : '已发送提醒'"
      :description="
        student
          ? '查看教师与助教的项目提醒；已读状态只影响自己。'
          : '查看指导范围内的组提醒，发送时固定收件人数。'
      "
    />
    <div class="toolbar">
      <el-checkbox v-if="student" v-model="unreadOnly" @change="search"
        >仅看未读</el-checkbox
      ><el-button @click="load">刷新</el-button>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <div v-loading="loading">
      <el-empty
        v-if="!loading && !items.length"
        :description="
          student
            ? unreadOnly
              ? '没有未读提醒，可取消筛选查看历史'
              : '暂无提醒，收到教师或助教通知后会显示在这里'
            : '暂无已发送提醒，可从课题组列表或风险跟进中发送'
        "
      /><el-card v-for="n in items" :key="n.id" shadow="never" class="card"
        ><h3>
          {{ n.title }}
          <el-tag v-if="student" :type="n.read_at ? 'info' : 'warning'">{{
            n.read_at ? "已读" : "未读"
          }}</el-tag>
        </h3>
        <p class="content">{{ n.content }}</p>
        <p>
          {{ n.sender_name }} · {{ formatTime(n.created_at)
          }}<span v-if="!student"> · {{ n.recipients }}位收件人</span>
        </p>
        <el-button
          v-if="student && !n.read_at"
          :disabled="busy"
          @click="read(n)"
          >标记已读</el-button
        ></el-card
      >
    </div>
    <el-pagination
      v-model:current-page="page"
      :total="total"
      :page-size="20"
      layout="prev,pager,next,total"
      @current-change="load"
    />
  </section>
</template>
<script setup>
import { formatTime } from "../utils/time";
import { computed, onMounted, ref } from "vue";
import { http, detail } from "../api";
import { useAuthStore } from "../stores/auth";
const auth = useAuthStore(),
  student = computed(() => auth.user?.role === "student");
const items = ref([]),
  page = ref(1),
  total = ref(0),
  unreadOnly = ref(false),
  loading = ref(false),
  busy = ref(false),
  error = ref("");
async function load() {
  loading.value = true;
  error.value = "";
  try {
    const { data } = await http.get("/notifications", {
      params: { page: page.value, unread_only: unreadOnly.value },
    });
    items.value = data.items;
    total.value = data.total;
  } catch (e) {
    error.value = detail(e, "提醒加载失败");
  } finally {
    loading.value = false;
  }
}
function search() {
  page.value = 1;
  load();
}
async function read(n) {
  busy.value = true;
  try {
    await http.patch("/notifications/" + n.id + "/read");
    window.dispatchEvent(new Event("notifications-changed"));
    await load();
  } catch (e) {
    error.value = detail(e, "更新已读失败");
  } finally {
    busy.value = false;
  }
}
onMounted(load);
</script>
