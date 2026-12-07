#!/usr/bin/env node
/*
 * obfuscator.io 字符串表提取器
 *
 * 用法:
 *   node obfuscator_string_table.js <混淆文件> [索引...]
 *   node obfuscator_string_table.js tracker.js 0x245 0x1d3 0x254
 *   node obfuscator_string_table.js tracker.js            # 只扫表找候选 key
 *
 * 原理: 把整份文件丢进 vm 沙箱跑一遍。IIFE 报错没关系(通常是
 *   Cannot read properties of undefined (reading 'getAttribute'))
 * 因为字符串解码函数在 IIFE 之前就已经定义为全局了, 直接调它。
 */
const fs = require('fs');
const vm = require('vm');

const file = process.argv[2];
if (!file) { console.error('usage: node obfuscator_string_table.js <file> [idx...]'); process.exit(1); }
const idxArgs = process.argv.slice(3);
const src = fs.readFileSync(file, 'utf8');

const sandbox = {
  console, Buffer, setTimeout, clearTimeout, setInterval, clearInterval, TextEncoder, TextDecoder, URL, URLSearchParams,
  atob: s => Buffer.from(s, 'base64').toString('binary'),
  btoa: s => Buffer.from(s, 'binary').toString('base64'),
  navigator: { userAgent: 'Mozilla/5.0', language: 'zh-CN', platform: 'Linux', sendBeacon: () => true },
  location: { href: 'https://example.com/', hostname: 'example.com', protocol: 'https:', search: '', hash: '', pathname: '/', replace() {}, reload() {} },
  screen: { width: 1920, height: 1080 },
  performance: { now: () => Date.now(), getEntriesByType: () => [] },
  crypto: require('crypto').webcrypto,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.top = sandbox;
sandbox.parent = sandbox;
sandbox.globalThis = sandbox;
const elStub = () => ({ style: {}, dataset: {}, classList: { add() {}, remove() {}, contains: () => false },
  setAttribute() {}, getAttribute: () => null, appendChild() {}, removeChild() {},
  addEventListener() {}, removeEventListener() {}, getContext: () => null, querySelector: () => null,
  querySelectorAll: () => [], focus() {}, click() {}, insertAdjacentHTML() {} });
sandbox.document = {
  cookie: '', referrer: '', title: 'x', readyState: 'complete', hidden: false, visibilityState: 'visible',
  createElement: elStub, createTextNode: elStub, getElementById: () => null,
  getElementsByTagName: () => [], getElementsByClassName: () => [],
  querySelector: () => null, querySelectorAll: () => [],
  addEventListener() {}, removeEventListener() {},
  head: elStub(), body: elStub(), documentElement: elStub(),
};

const ctx = vm.createContext(sandbox);
try {
  vm.runInContext(src, ctx, { timeout: 30000 });
} catch (e) {
  console.error('[eval err, 通常可忽略] ' + e.message);
}

// 找解码函数: 全局里名字形如 _0x3f41 的函数
const names = Object.keys(sandbox).filter(k => /^_0x[0-9a-f]+$/i.test(k) && typeof sandbox[k] === 'function');
let dec = null, decName = null;
for (const n of names) {
  try { const v = sandbox[n](0); if (typeof v === 'string' && v.length > 1) { dec = sandbox[n]; decName = n; break; } } catch (e) {}
}
if (!dec) {
  console.error('没找到解码函数。可用全局: ' + names.join(', '));
  process.exit(2);
}
console.error('[decoder] ' + decName);

for (const a of idxArgs) {
  const i = Number(a);
  try { console.log(a, '=>', JSON.stringify(dec(i))); } catch (e) { console.log(a, 'ERR', e.message); }
}

// 扫表筛 key 候选
const hits = [];
for (let i = 0; i < 4000; i++) {
  let v;
  try { v = dec(i); } catch (e) { continue; }
  if (typeof v !== 'string') continue;
  if (/^[0-9a-zA-Z]{16}$/.test(v) || /^[0-9a-fA-F]{32}$/.test(v)) hits.push([i, v]);
}
console.log('16/32位候选: ' + JSON.stringify(hits));
