<template>
  <el-container class="app">
    <el-aside width="200px" class="app-aside">
      <div class="app-logo">🎮 汉化工作台</div>
      <el-menu :default-active="activeMenu" router>
        <el-menu-item index="/">
          <el-icon><FolderOpened /></el-icon>游戏项目
        </el-menu-item>
        <el-menu-item index="/library">
          <el-icon><Files /></el-icon>游戏库
        </el-menu-item>
        <el-menu-item index="/glossary">
          <el-icon><Collection /></el-icon>术语表
        </el-menu-item>
        <el-menu-item index="/settings">
          <el-icon><Setting /></el-icon>设置
        </el-menu-item>
        <el-menu-item index="/help">
          <el-icon><QuestionFilled /></el-icon>帮助手册
        </el-menu-item>
      </el-menu>
      <div class="aside-foot muted small">
        Game Translator v0.2<br />RMMV / PGMMV / Unity / Tyrano / Godot
      </div>
    </el-aside>
    <el-container>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
    <TaskCenter />
    <OnboardingWizard ref="onboardingRef" />
  </el-container>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import TaskCenter from './components/TaskCenter.vue'
import OnboardingWizard from './components/OnboardingWizard.vue'

const route = useRoute()
const onboardingRef = ref(null)
const activeMenu = computed(() =>
  route.path.startsWith('/project') ? '/' : '/' + (route.path.split('/')[1] || '')
)

function openOnboarding() {
  onboardingRef.value?.open()
}

onMounted(() => window.addEventListener('gt-open-onboarding', openOnboarding))
onUnmounted(() => window.removeEventListener('gt-open-onboarding', openOnboarding))
</script>

<style scoped>
.app {
  height: 100%;
}
.aside-foot {
  position: absolute;
  bottom: 12px;
  width: 200px;
  text-align: center;
  line-height: 1.6;
}
</style>
