// @ts-check
/**
 * Translator enhancement: 内置增强面板的游戏内界面语言。
 *
 * 上游 js/i18n/I18n.js 以「英文原文」为 key，而增强面板的中文文案是直接写在源码里的，
 * 所以这里用「中文原文为 key」的 zh→en 查表：locale 是 zh* 时 L() 原样返回源码字面量，
 * 保证中文渲染与加 i18n 之前逐字一致；表里没有的 key 也原样返回（漏译不会变 undefined）。
 *
 * 语言不自己存一份，跟随上游 locale —— 外观面板里的语言选择器是唯一开关，
 * getLocale() 绑定 Vue 后是响应式的，渲染期调用 L() 的组件会随切换自动重绘。
 */
import { getLocale } from "../i18n/I18n.js";
import { EN_TABLE } from "./I18n.en.js";

function fill(template, params) {
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, function (match, name) {
    return Object.prototype.hasOwnProperty.call(params, name) ? String(params[name]) : match;
  });
}

/** 当前是否按中文渲染（上游 locale 缺失或为 zh* 都算中文，与加 i18n 前的行为一致）。 */
function isZh() {
  var locale = "";
  try {
    locale = String(getLocale() || "");
  } catch (error) {
    // 上游 i18n 尚未初始化时按中文处理
  }
  return !locale || locale.toLowerCase().indexOf("zh") === 0;
}

/**
 * 按当前语言返回界面文案。
 *
 * @param {string} text 中文原文（同时作为查表 key）
 * @param {Object=} params `{name}` 占位参数
 * @returns {string}
 */
function L(text, params) {
  if (typeof text !== "string") return text;
  var value = isZh() ? null : EN_TABLE[text];
  return fill(typeof value === "string" ? value : text, params);
}

export { L, EN_TABLE, isZh };
