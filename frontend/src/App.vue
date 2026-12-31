<template>
  <el-container class="app">
    <el-aside width="200px" class="app-aside">
      <div class="app-logo">🎮 {{ $t('app.title') }}</div>
      <el-menu :default-active="activeMenu" router>
        <el-menu-item index="/">
          <el-icon><FolderOpened /></el-icon>{{ $t('nav.projects') }}
        </el-menu-item>
        <el-menu-item index="/library">
          <el-icon><Files /></el-icon>{{ $t('nav.library') }}
        </el-menu-item>
        <el-menu-item index="/glossary">
          <el-icon><Collection /></el-icon>{{ $t('nav.glossary') }}
        </el-menu-item>
        <el-menu-item index="/settings">
          <el-icon><Setting /></el-icon>{{ $t('nav.settings') }}
        </el-menu-item>
        <el-menu-item index="/help">
          <el-icon><QuestionFilled /></el-icon>{{ $t('nav.help') }}
        </el-menu-item>
      </el-menu>
      <div class="aside-foot muted small">
        <div>{{ i18n.locale }} · Game Translator v{{ appVersion }}</div>
        <el-select
          :model-value="i18n.locale"
          size="small"
          style="width: 150px; margin-top: 4px"
          @change="setLocale"
        >
          <el-option v-for="o in localeOptions" :key="o.value" :value="o.value" :label="o.label" />
        </el-select>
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
import { i18n, localeOptions, setLocale } from './i18n'
import { api } from './api'

const route = useRoute()
const onboardingRef = ref(null)
const appVersion = ref('0.2.0')

onMounted(async () => {
  try {
    const h = await api.get('/api/health')
    if (h?.version) appVersion.value = h.version
  } catch { /* ignore */ }
})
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
