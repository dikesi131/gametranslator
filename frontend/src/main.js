import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import enLocale from 'element-plus/es/locale/lang/en'
import jaLocale from 'element-plus/es/locale/lang/ja'
import * as Icons from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'
import { i18n, t } from './i18n'

// Element Plus 自带文案（分页「100条/页」、表格空态、日期选择器等）也要跟随界面语言，
// 否则英文界面里仍会出现中文组件文案。setLocale 会整页 reload，故启动时取一次即可。
const EP_LOCALES = { 'zh-CN': zhCn, en: enLocale, ja: jaLocale }

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: () => import('./views/Projects.vue') },
    { path: '/library', component: () => import('./views/Library.vue') },
    { path: '/project/:id', component: () => import('./views/Workbench.vue'), props: true },
    { path: '/glossary', component: () => import('./views/Glossary.vue') },
    { path: '/settings', component: () => import('./views/Settings.vue') },
    { path: '/help', component: () => import('./views/Help.vue') },
  ],
})

const app = createApp(App)
app.config.globalProperties.$t = t
for (const [name, comp] of Object.entries(Icons)) {
  app.component(name, comp)
}
app.use(router).use(ElementPlus, { locale: EP_LOCALES[i18n.locale] || zhCn }).mount('#app')
