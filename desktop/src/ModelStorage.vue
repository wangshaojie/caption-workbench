<script setup lang="ts">
import { computed } from 'vue'
import { FolderOpen, HardDrive, Undo2 } from 'lucide-vue-next'
import { bridge, type StorageChange } from './bridge'
import { w, engines, models, packs, download, modelSize, report, run } from './workbench'

const change=defineModel<StorageChange|null>({required:true})
const location=computed(()=>w.locations)
const modes={development:'开发版',portable:'绿色版',installed:'安装版'}
const items=computed(()=>([...engines,'translation'] as const).flatMap(engine=>Object.entries(w.catalogs[engine])
  .filter(([,item])=>item.ready && item.source!=='builtin')
  .map(([id,item])=>({engine:engine==='translation'?'离线翻译':engine,
    label:packs[id]||models[id].split(' · ')[0],size:item.size,cache:item.source==='cache'}))))
const total=computed(()=>items.value.reduce((sum,item)=>sum+item.size,0))
const hasCache=computed(()=>location.value?.mode==='installed' && location.value.root===location.value.defaultRoot
  && items.value.some(item=>item.cache))
const copying=computed(()=>change.value?.path===location.value?.root && hasCache.value)
function propose(path:string,token:string|null) {
  w.error=''
  change.value=path===location.value?.root && !location.value.warning && !hasCache.value ? null :
    {path,token,migrate:items.value.length>0}
}
async function choose() {
  const folder=await bridge.choose('modelStorage')
  if(folder) propose(folder.path,folder.token)
}
</script>
<template>
  <section v-if="location" class="storage" aria-label="模型存储位置">
    <div class="between">
      <b class="row"><HardDrive/>模型存储位置<span>{{location.fallback?'临时目录':location.custom?'自定义':modes[location.mode]+'默认'}}</span></b>
      <div class="row">
        <button type="button" class="link" :disabled="!!download.id" @click="run(choose)">更改目录</button>
        <button type="button" :title="location.defaultRoot"
          :disabled="!!download.id||(!location.custom&&!location.warning&&!change)"
          @click="propose(location.defaultRoot,null)">恢复默认目录</button>
      </div>
    </div>
    <div class="path">
      <code>{{location.root}}</code>
      <button type="button" title="打开存储目录" aria-label="打开存储目录" @click="bridge.openModelDirectory().catch(report)"><FolderOpen/></button>
    </div>
    <p v-if="location.warning" class="warn">{{location.warning}}</p>
    <p v-if="hasCache&&!change">已找到其他目录中的模型，可直接使用。
      <button type="button" class="link" :disabled="!!download.id" @click="propose(location.root,null)">复制到当前目录</button>
    </p>
    <p v-if="download.id">下载完成或取消后可更改存储位置。</p>
    <template v-if="change">
      <div class="between target">
        <b>{{copying?'复制到当前目录':change.token?'新目录':modes[location.mode]+'默认目录'}}</b>
        <button type="button" class="link" @click="change=null;w.error=''"><Undo2/>撤销更改</button>
      </div>
      <code>{{change.path}}</code>
      <p v-if="copying">点击「保存设置」后复制并校验模型，原文件保留。</p>
      <p v-else>点击「保存设置」后，识别模型和离线翻译包都会使用新目录。</p>
    </template>
  </section>
  <section v-if="change" class="migration">
    <template v-if="items.length">
      <label v-if="!copying" class="row"><input type="checkbox" v-model="change.migrate" aria-label="迁移已有模型">
        <b>迁移已有模型</b><span>{{items.length}} 个 · {{modelSize(total)}}</span>
      </label>
      <template v-if="change.migrate">
        <p>复制并校验下列模型，保留原文件。目标目录中相同的模型会直接复用。</p>
        <div class="between item" v-for="item in items" :key="item.engine+item.label">
          <span>{{item.engine}} · {{item.label}}{{item.cache?'（本地缓存）':''}}</span>
          <span>{{modelSize(item.size)}}</span>
        </div>
      </template>
      <p v-else>只切换目录。原文件会保留，原目录中的模型可能不再出现在列表中。</p>
    </template>
    <p v-else>当前没有需要迁移的模型。</p>
    <p>内置模型随软件保留。切换目录不会下载模型。</p>
  </section>
</template>
<style scoped>
.storage,.migration{border-bottom:1px solid var(--line);padding:.48em 0 .65em;margin:.58em 0 .9em;font-size:.91em}
.storage .row{gap:.6em;margin:0}
.storage button{padding:.3em .4em;font-size:.97em}
.storage b svg{color:var(--muted)}
.storage b span{color:var(--muted);font-size:.9em;font-weight:400}
.path{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.5em;align-items:center}
.path button{color:var(--accent)}
code{display:block;font:.96em/1.42 Consolas,monospace;overflow-wrap:anywhere;user-select:all;color:var(--text)}
.target{margin:.65em 0 .25em;border-top:1px solid var(--line);padding-top:.55em}
.target+code{color:var(--accent)}
.storage p,.migration p{margin:.55em 0;font-size:.96em}
.migration{padding-block:.8em}
.migration label{cursor:pointer}
.migration span:last-child{color:var(--muted);margin-left:auto}
.migration .item{padding:.6em 0;border-top:1px solid var(--line);border-bottom:none}
</style>
