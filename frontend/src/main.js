import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import * as Icons from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'
import Projects from './views/Projects.vue'
import Library from './views/Library.vue'
import Workbench from './views/Workbench.vue'
import Glossary from './views/Glossary.vue'
import SettingsView from './views/Settings.vue'
import Help from './views/Help.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Projects },
    { path: '/library', component: Library },
    { path: '/project/:id', component: Workbench, props: true },
    { path: '/glossary', component: Glossary },
    { path: '/settings', component: SettingsView },
    { path: '/help', component: Help },
  ],
})

const app = createApp(App)
for (const [name, comp] of Object.entries(Icons)) {
  app.component(name, comp)
}
app.use(router).use(ElementPlus, { locale: zhCn }).mount('#app')
