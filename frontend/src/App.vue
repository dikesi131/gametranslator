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
        Game Translator v0.1<br />RMMV / PGMMV / Unity
      </div>
    </el-aside>
    <el-container>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const activeMenu = computed(() =>
  route.path.startsWith('/project') ? '/' : '/' + (route.path.split('/')[1] || '')
)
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
