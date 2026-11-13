<template>
  <div
    class="workspace-shell"
    :class="{ 'conversation-shell': route.path === '/chat' }"
  >
    <a class="skip-link" href="#workspace-main">跳到主要内容</a>
    <aside class="workspace-sidebar" aria-label="主导航">
      <RouterLink :to="homeFor(role)" class="workspace-brand"
        ><span class="brand-symbol">Z</span
        ><span>智导<small>教学项目工作台</small></span></RouterLink
      >
      <div class="workspace-label">{{ workspace.title }}</div>
      <nav>
        <RouterLink
          v-for="item in navigation"
          :key="item.path"
          :to="item.path"
          class="workspace-nav"
          :class="{ selected: active(item.path) }"
          :aria-current="active(item.path) ? 'page' : undefined"
          ><el-icon><component :is="item.icon" /></el-icon
          ><span>{{ item.label }}</span
          ><span v-if="item.count" class="nav-count">{{
            item.count > 99 ? "99+" : item.count
          }}</span></RouterLink
        >
      </nav>
      <div class="workspace-scope">
        <el-icon><InfoFilled /></el-icon>
        <p>{{ workspace.description }}</p>
      </div>
      <div class="workspace-identity">
        <span class="identity-avatar">{{
          (auth.user?.real_name || auth.user?.username || "智").slice(0, 1)
        }}</span>
        <div>
          <strong>{{ auth.user?.real_name || auth.user?.username }}</strong
          ><small>{{ auth.roleLabel }}{{ leaderLabel }}</small>
        </div>
      </div>
    </aside>
    <div class="workspace-body">
      <header class="workspace-topbar">
        <div class="topbar-location">
          <el-button
            class="mobile-menu"
            aria-label="打开主导航"
            :aria-expanded="menuOpen"
            :icon="Menu"
            @click="menuOpen = true"
          /><span>{{ workspace.title }}</span
          ><span class="topbar-divider">/</span
          ><strong>{{ currentTitle }}</strong>
        </div>
        <div class="topbar-actions">
          <span class="scope-chip">{{
            role === "student" ? team?.team_no || "本组工作区" : auth.roleLabel
          }}</span
          ><el-button text @click="logout">退出登录</el-button>
        </div>
      </header>
      <nav v-if="role === 'student'" class="student-shortcuts" aria-label="快捷导航">
        <RouterLink v-for="item in shortcuts" :key="item.path" :to="item.path"
          :aria-current="route.path === item.path ? 'page' : undefined">
          <el-icon aria-hidden="true"><component :is="icons[item.path]" /></el-icon>
          <span>{{ item.label }}<span v-if="item.path === '/notifications' && unread">（{{ unread }} 未读）</span></span>
        </RouterLink>
      </nav>
      <main id="workspace-main" tabindex="-1" class="workspace-main">
        <slot />
      </main>
    </div>
    <el-drawer
      v-model="menuOpen"
      title="工作台导航"
      direction="ltr"
      size="min(320px,88vw)"
      class="navigation-drawer"
      ><p class="drawer-scope">{{ workspace.description }}</p>
      <nav>
        <RouterLink
          v-for="item in navigation"
          :key="item.path"
          :to="item.path"
          class="workspace-nav"
          :class="{ selected: active(item.path) }"
          :aria-current="active(item.path) ? 'page' : undefined"
          @click="menuOpen = false"
          ><el-icon><component :is="item.icon" /></el-icon
          ><span>{{ item.label }}</span
          ><span v-if="item.count" class="nav-count">{{
            item.count
          }}</span></RouterLink
        >
      </nav>
      <p class="drawer-scope">
        {{ auth.user?.real_name || auth.user?.username }} · {{ auth.roleLabel
        }}{{ leaderLabel }}
      </p></el-drawer
    >
  </div>
</template>
<script setup>
import { computed, onMounted, onUnmounted, provide, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ChatDotRound,
  UserFilled,
  Calendar,
  TrendCharts,
  Bell,
  QuestionFilled,
  DataAnalysis,
  Warning,
  Message,
  Collection,
  Setting,
  User,
  Upload,
  Document,
  Monitor,
  Menu,
  InfoFilled,
} from "@element-plus/icons-vue";
import { useAuthStore } from "../stores/auth";
import { homeFor, workspaces } from "../roleAccess";
import { api, http } from "../api";
import { faqCandidates } from "../api/faq";

const auth = useAuthStore(),
  route = useRoute(),
  router = useRouter();
const role = computed(() => auth.user?.role),
  menuOpen = ref(false),
  team = ref(null),
  unread = ref(0),
  faqPending = ref(null);
const shortcuts = [
  { path: "/home", label: "首页" },
  { path: "/plan", label: "任务" },
  { path: "/chat", label: "问答" },
  { path: "/notifications", label: "提醒" },
];
const studentItems = [
  ["/home", "项目首页"],
  ["/team", "我的课题组"],
  ["/plan", "规划与任务"],
  ["/progress", "提交成果与建议"],
  ["/chat", "智导问答"],
  ["/notifications", "站内提醒"],
  ["/faq", "常见问题"],
];
const workspace = computed(() =>
  role.value === "student"
    ? {
        title: "学生工作台",
        description: "与本组共享任务书、研究规划和源码证据。",
        items: studentItems,
      }
    : workspaces[role.value] || { title: "工作台", items: [] },
);
const icons = {
  "/home": DataAnalysis,
  "/chat": ChatDotRound,
  "/team": UserFilled,
  "/plan": Calendar,
  "/progress": TrendCharts,
  "/notifications": Bell,
  "/faq": QuestionFilled,
  "/admin/dashboard": DataAnalysis,
  "/admin/my-teams": UserFilled,
  "/admin/risks": Warning,
  "/admin/notifications": Message,
  "/admin/faq-stats": DataAnalysis,
  "/admin/manage": Collection,
  "/admin/faq-admin": QuestionFilled,
  "/admin/personas": Setting,
  "/admin/users": User,
  "/admin/users/import": Upload,
  "/admin/logs": Document,
  "/admin/stats": Monitor,
};
const navigation = computed(() =>
  workspace.value.items.map(([path, label]) => ({
    path,
    label,
    icon: icons[path],
    count:
      path === "/notifications"
        ? unread.value
        : path === "/admin/faq-admin"
          ? faqPending.value
          : 0,
  })),
);
const active = (path) =>
  route.path === path ||
  (route.path.startsWith("/admin/teams/") && path === homeFor(role.value));
const currentTitle = computed(() =>
  route.path.startsWith("/admin/teams/")
    ? "课题组详情"
    : navigation.value.find((i) => i.path === route.path)?.label || "工作台",
);
const leaderLabel = computed(() =>
  role.value === "student" && team.value
    ? team.value.is_leader
      ? " · 组长"
      : " · 组员"
    : "",
);
provide("workspaceUnread", unread);
provide("setFaqPendingCount", (value) => {
  faqPending.value = value;
});
async function updateBadges() {
  try {
    if (role.value === "student")
      unread.value = (
        await http.get("/notifications/unread-count")
      ).data.unread_count;
    else if (role.value === "ta" && route.path !== "/admin/faq-admin")
      faqPending.value = (await faqCandidates()).data.length;
  } catch {
    /* Auxiliary counters never block navigation. */
  }
}
watch(
  () => route.path,
  () => {
    menuOpen.value = false;
    updateBadges();
  },
);
let timer;
onMounted(async () => {
  if (role.value === "student") {
    try {
      team.value = (await api.getMyTeam()).data.teams[0];
    } catch {
      /* Page displays actionable errors. */
    }
  }
  updateBadges();
  timer = window.setInterval(() => {
    if (document.visibilityState === "visible") updateBadges();
  }, 30000);
  window.addEventListener("notifications-changed", updateBadges);
  window.addEventListener("focus", updateBadges);
});
onUnmounted(() => {
  window.clearInterval(timer);
  window.removeEventListener("notifications-changed", updateBadges);
  window.removeEventListener("focus", updateBadges);
});
function logout() {
  auth.logout();
  router.push("/login");
}
</script>
